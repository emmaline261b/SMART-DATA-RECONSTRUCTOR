"""Tagged-PDF reader based on pikepdf.

pikepdf is a low-level PDF library: it has no text layout engine, so it
cannot deliver positioned text for the heuristic builder. What it *can* do
is read the PDF structure tree (``/StructTreeRoot``) that authoring tools
such as Word or LibreOffice write into tagged PDFs. This adapter turns that
tree directly into the logical UDM layer, giving a "declared structure"
baseline to compare the heuristic engines against.

Text is resolved per marked-content id (MCID) by decoding text operators
with the fonts' ``/ToUnicode`` maps. Fragments have no bounding boxes.
"""

import re
from collections import defaultdict
from importlib.metadata import version
from pathlib import Path
from typing import Any

import pikepdf

from src.udm.geometry import PageGeometry
from src.udm.logical import (
    DocumentList,
    ListItem,
    LogicalDocument,
    Note,
    PageDecoration,
    Paragraph,
    Table,
    TableCell,
)
from src.udm.physical import PhysicalDocument, PhysicalPage, TextFragment

from ..base import (
    EngineCapabilities,
    EngineName,
    ExtractionIssue,
    ReconstructionOptions,
    ReconstructionResult,
    select_pages,
)
from ..geometry import normalize_rotation

_HEADING = re.compile(r"^H([1-9])$")
_CONTAINERS = {
    "Document", "DocumentFragment", "Part", "Sect", "Div", "Art", "NonStruct",
    "Private", "BlockQuote", "TOC", "Index", "Aside", "Form", "Annot",
}
_PARAGRAPH_LIKE = {"P", "Quote", "Code", "TOCI", "Reference", "BibEntry", "Span", "Link", "Sub", "Em", "Strong"}


# ============================================================
# TEXT DECODING
# ============================================================


class _FontDecoder:
    def __init__(self, font: Any) -> None:
        self.map: dict[bytes, str] = {}
        self.code_lengths: set[int] = set()
        self.two_byte = str(font.get("/Subtype", "")) == "/Type0"

        to_unicode = font.get("/ToUnicode")
        if to_unicode is not None:
            try:
                self._parse(to_unicode.read_bytes().decode("latin-1"))
            except Exception:  # malformed CMap: fall back to byte decoding
                self.map.clear()

        if not self.code_lengths:
            self.code_lengths = {2 if self.two_byte else 1}

    @staticmethod
    def _utf16(hex_value: str) -> str:
        return bytes.fromhex(hex_value).decode("utf-16-be", errors="replace")

    def _parse(self, cmap: str) -> None:
        for block in re.findall(r"beginbfchar(.*?)endbfchar", cmap, re.S):
            for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", block):
                self.map[bytes.fromhex(src)] = self._utf16(dst)
                self.code_lengths.add(len(src) // 2)

        for block in re.findall(r"beginbfrange(.*?)endbfrange", cmap, re.S):
            for lo, hi, rest in re.findall(
                r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(<[0-9A-Fa-f]*>|\[[^\]]*\])", block
            ):
                width = len(lo) // 2
                self.code_lengths.add(width)
                start, end = int(lo, 16), int(hi, 16)
                if rest.startswith("["):
                    targets = re.findall(r"<([0-9A-Fa-f]*)>", rest)
                    for offset, target in enumerate(targets):
                        self.map[(start + offset).to_bytes(width, "big")] = self._utf16(target)
                else:
                    base = bytes.fromhex(rest[1:-1])
                    base_value = int.from_bytes(base, "big")
                    for offset in range(end - start + 1):
                        value = (base_value + offset).to_bytes(len(base), "big")
                        self.map[(start + offset).to_bytes(width, "big")] = value.decode("utf-16-be", errors="replace")

    def decode(self, data: bytes) -> str:
        if not self.map:
            return data.decode("latin-1") if not self.two_byte else ""

        out: list[str] = []
        index = 0
        lengths = sorted(self.code_lengths)
        while index < len(data):
            for length in lengths:
                code = data[index : index + length]
                if code in self.map:
                    out.append(self.map[code])
                    index += length
                    break
            else:
                index += lengths[0]
        return "".join(out)


_FURNITURE_KEY = -1  # pseudo-MCID buckets for pagination artifacts
_HEADER_KEY = -2
_FOOTER_KEY = -3


def _page_mcid_text(page: pikepdf.Page) -> dict[int, str]:
    """Return text per MCID for one page.

    Text inside ``/Artifact`` marked content of type ``/Pagination`` (page
    headers/footers written by Word or LibreOffice) is returned under the
    negative pseudo keys ``_HEADER_KEY`` / ``_FOOTER_KEY`` / ``_FURNITURE_KEY``.
    """

    resources = page.obj.get("/Resources", pikepdf.Dictionary())
    fonts = resources.get("/Fonts") or resources.get("/Font") or pikepdf.Dictionary()
    properties = resources.get("/Properties", pikepdf.Dictionary())
    decoders: dict[str, _FontDecoder] = {}

    texts: dict[int, list[str]] = defaultdict(list)
    stack: list[int | None] = []
    decoder: _FontDecoder | None = None

    def emit(value: str) -> None:
        mcid = next((m for m in reversed(stack) if m is not None), None)
        if mcid is not None:
            texts[mcid].append(value)

    for operands, operator in pikepdf.parse_content_stream(page):
        op = str(operator)

        if op in ("BDC", "BMC"):
            mcid: int | None = None
            if op == "BDC" and len(operands) == 2:
                props = operands[1]
                if isinstance(props, pikepdf.Name):
                    props = properties.get(str(props))
                if isinstance(props, pikepdf.Dictionary) and "/MCID" in props:
                    mcid = int(props["/MCID"])
                elif (
                    str(operands[0]) == "/Artifact"
                    and isinstance(props, pikepdf.Dictionary)
                    and str(props.get("/Type", "")) == "/Pagination"
                ):
                    subtype = str(props.get("/Subtype", ""))
                    mcid = {"/Header": _HEADER_KEY, "/Footer": _FOOTER_KEY}.get(subtype, _FURNITURE_KEY)
            stack.append(mcid)

        elif op == "EMC":
            if stack:
                stack.pop()

        elif op == "Tf":
            name = str(operands[0])
            if name not in decoders:
                font = fonts.get(name)
                decoders[name] = _FontDecoder(font if font is not None else pikepdf.Dictionary())
            decoder = decoders[name]

        elif op in ("Tj", "'", '"') and decoder is not None:
            if op != "Tj":
                emit(" ")
            emit(decoder.decode(bytes(operands[-1])))

        elif op == "TJ" and decoder is not None:
            for item in operands[0]:
                if isinstance(item, pikepdf.String):
                    emit(decoder.decode(bytes(item)))
                elif float(item) < -200:
                    emit(" ")

        elif op in ("T*", "TD") or (op == "Td" and float(operands[1]) != 0):
            emit(" ")

        elif op == "Tm":
            emit(" ")

    return {mcid: "".join(parts) for mcid, parts in texts.items()}


# ============================================================
# ADAPTER
# ============================================================


class PikePDFAdapter:

    @property
    def name(self) -> EngineName:
        return "pikepdf"

    @property
    def version(self) -> str:
        return version("pikepdf")

    @property
    def capabilities(self) -> EngineCapabilities:
        return EngineCapabilities(
            text="partial",  # only tagged content and pagination artifacts
            text_geometry="unsupported",
            vector_graphics="unsupported",
            tagged_structure="supported",
            selective_pages="partial",
        )

    def reconstruct(
        self,
        path: Path,
        *,
        options: ReconstructionOptions | None = None,
    ) -> ReconstructionResult:

        options = options or ReconstructionOptions()
        issues: list[ExtractionIssue] = []
        document = PhysicalDocument()

        with pikepdf.open(str(path.resolve(strict=True))) as pdf:
            selected = set(select_pages(len(pdf.pages), options))
            page_index = {page.obj.objgen: number for number, page in enumerate(pdf.pages, start=1)}

            pages: dict[int, PhysicalPage] = {}
            for number, page in enumerate(pdf.pages, start=1):
                box = [float(v) for v in page.cropbox]
                pages[number] = PhysicalPage(
                    id=f"physical.page_{number}",
                    page_number=number,
                    geometry=PageGeometry(abs(box[2] - box[0]), abs(box[3] - box[1]),
                                          normalize_rotation(int(page.obj.get("/Rotate", 0)))),
                )

            root = pdf.Root.get("/StructTreeRoot")
            if root is None:
                issues.append(ExtractionIssue("untagged_pdf", "The PDF has no structure tree.", severity="error"))
                document.pages = [pages[n] for n in sorted(selected)]
                return ReconstructionResult(self.name, self.version, document, self.capabilities, issues, LogicalDocument())

            mcid_text = {
                number: _page_mcid_text(page)
                for number, page in enumerate(pdf.pages, start=1)
                if number in selected
            }

            reader = _StructureReader(root, page_index, mcid_text, pages, selected)
            logical = reader.read()

            for number in sorted(selected):
                for key, kind in ((_HEADER_KEY, "page_header"), (_FOOTER_KEY, "page_footer"), (_FURNITURE_KEY, "page_footer")):
                    text = " ".join(mcid_text[number].get(key, "").split())
                    refs = reader.fragment(text, number)
                    if refs:
                        decoration = PageDecoration(reader.next_id("decoration"), kind, refs, number)  # type: ignore[arg-type]
                        logical.page_decoration_ids.append(logical.add(decoration))

            document.pages = [pages[n] for n in sorted(selected)]

        return ReconstructionResult(
            engine=self.name,
            engine_version=self.version,
            document=document,
            capabilities=self.capabilities,
            issues=issues,
            logical=logical,
        )


class _StructureReader:
    def __init__(
        self,
        root: Any,
        page_index: dict[tuple[int, int], int],
        mcid_text: dict[int, dict[int, str]],
        pages: dict[int, PhysicalPage],
        selected: set[int],
    ) -> None:
        self.root = root
        self.page_index = page_index
        self.mcid_text = mcid_text
        self.pages = pages
        self.selected = selected
        self.role_map: dict[str, str] = {}
        role_map = root.get("/RoleMap")
        if role_map is not None:
            self.role_map = {str(k).lstrip("/"): str(v).lstrip("/") for k, v in role_map.items()}

        self.logical = LogicalDocument()
        self.blocks: list[str] = []
        self.counter = 0

    # ---------------------------------------------------------

    def read(self) -> LogicalDocument:
        from src.reconstruction.logical.hierarchy import nest_sections

        self._walk(self.root.get("/K"), None)
        nest_sections(self.logical, self.blocks)
        return self.logical

    def next_id(self, prefix: str) -> str:
        self.counter += 1
        return f"logical.{prefix}_{self.counter}"

    def _role(self, element: Any) -> str:
        role = str(element.get("/S", "")).lstrip("/")
        if role == "Title" or _HEADING.match(role):
            # PDF 2.0 standard types; some writers (LibreOffice) role-map
            # their own "Title" style to P, which would lose the title.
            return role
        seen: set[str] = set()
        while role in self.role_map and role not in seen:
            seen.add(role)
            role = self.role_map[role]
        return role

    @staticmethod
    def _kids(value: Any) -> list[Any]:
        if value is None:
            return []
        if isinstance(value, pikepdf.Array):
            return list(value)
        return [value]

    def _page_of(self, element: Any, inherited: int | None) -> int | None:
        page = element.get("/Pg") if isinstance(element, pikepdf.Dictionary) else None
        if page is not None:
            return self.page_index.get(page.objgen, inherited)
        return inherited

    def _text(self, element: Any, page: int | None, skip: set[str] | None = None) -> tuple[str, int | None]:
        """Collect the text below ``element``; returns (text, first page)."""

        parts: list[str] = []
        first_page: int | None = None

        def visit(node: Any, current_page: int | None) -> None:
            nonlocal first_page
            if isinstance(node, pikepdf.Array):
                for kid in node:
                    visit(kid, current_page)
                return

            if not isinstance(node, pikepdf.Dictionary):
                try:
                    mcid = int(node)  # marked-content id
                except (TypeError, ValueError):
                    return
                if current_page is not None and current_page in self.mcid_text:
                    parts.append(self.mcid_text[current_page].get(mcid, ""))
                    first_page = first_page or current_page
                return

            node_type = str(node.get("/Type", ""))
            current_page = self._page_of(node, current_page)
            if node_type == "/MCR":
                mcid = node.get("/MCID")
                if mcid is not None:  # a malformed /MCR without /MCID is skipped
                    visit(int(mcid), current_page)
                return
            if node_type == "/OBJR":
                return
            if skip and self._role(node) in skip:
                return
            for kid in self._kids(node.get("/K")):
                visit(kid, current_page)

        visit(element, page)
        return " ".join("".join(parts).split()), first_page

    def fragment(self, text: str, page_number: int | None) -> list[str]:
        if not text or page_number is None or page_number not in self.selected:
            return []
        page = self.pages[page_number]
        fragment_id = f"{page.id}.tag_{len(page.text_fragments) + 1}"
        page.text_fragments.append(TextFragment(id=fragment_id, text=text, bbox=None))
        return [fragment_id]

    # ---------------------------------------------------------

    def _walk(self, node: Any, page: int | None) -> None:
        for element in self._kids(node):
            if not isinstance(element, pikepdf.Dictionary):
                continue
            current_page = self._page_of(element, page)
            role = self._role(element)

            heading = _HEADING.match(role)
            if heading or role in ("H", "Title"):
                level = int(heading.group(1)) if heading else (0 if role == "Title" else 1)
                text, first = self._text(element, current_page)
                refs = self.fragment(text, first)
                if refs:
                    pid = self.logical.add(Paragraph(self.next_id("heading"), "title" if level == 0 else "heading",
                                                     refs, heading_level=level, page_number=first))
                    self.blocks.append(pid)

            elif role in ("Caption",):
                self._paragraph(element, current_page, "caption")

            elif role == "L":
                lst = DocumentList(self.next_id("list"), "unordered")
                self._list(element, current_page, lst, 0)
                if lst.items:
                    if any(item.marker and item.marker.strip().rstrip(".)").isalnum() for item in lst.items):
                        lst.kind = "ordered"
                    self.blocks.append(self.logical.add(lst))

            elif role == "Table":
                table = self._table(element, current_page)
                if table.cells:
                    self.blocks.append(self.logical.add(table))

            elif role in ("Note", "FENote"):
                text, first = self._text(element, current_page)
                refs = self.fragment(text, first)
                if refs:
                    self.logical.note_ids.append(self.logical.add(Note(self.next_id("note"), "footnote", refs)))

            elif role in _CONTAINERS:
                self._walk(element.get("/K"), current_page)

            elif role in ("Figure", "Formula", "Artifact"):
                continue

            else:  # P and anything paragraph-like or unknown
                self._paragraph(element, current_page, "paragraph")

    def _paragraph(self, element: Any, page: int | None, kind: str) -> None:
        text, first = self._text(element, page, skip={"Note", "FENote"})
        refs = self.fragment(text, first)
        if refs:
            pid = self.logical.add(Paragraph(self.next_id("paragraph"), kind, refs, page_number=first))  # type: ignore[arg-type]
            self.blocks.append(pid)

    def _list(self, element: Any, page: int | None, lst: DocumentList, level: int) -> None:
        for kid in self._kids(element.get("/K")):
            if not isinstance(kid, pikepdf.Dictionary):
                continue
            kid_page = self._page_of(kid, page)
            role = self._role(kid)
            if role == "LI":
                marker = ""
                body_text = ""
                first: int | None = None
                nested: list[Any] = []
                for part in self._kids(kid.get("/K")):
                    if not isinstance(part, pikepdf.Dictionary):
                        continue
                    part_role = self._role(part)
                    if part_role == "Lbl":
                        marker, _ = self._text(part, kid_page)
                    elif part_role == "L":
                        nested.append(part)
                    else:
                        text, page_found = self._text(part, kid_page, skip={"L"})
                        body_text = f"{body_text} {text}".strip()
                        first = first or page_found
                        for inner in self._kids(part.get("/K")):
                            if isinstance(inner, pikepdf.Dictionary) and self._role(inner) == "L":
                                nested.append(inner)
                refs = self.fragment(body_text, first)
                if refs:
                    lst.items.append(ListItem(self.next_id("item"), refs, marker=marker or None, level=level))
                for inner in nested:
                    self._list(inner, kid_page, lst, level + 1)
            elif role == "L":
                self._list(kid, kid_page, lst, level + 1)

    def _table(self, element: Any, page: int | None) -> Table:
        table = Table(self.next_id("table"))
        rows: list[tuple[Any, int | None]] = []

        def collect_rows(node: Any, node_page: int | None) -> None:
            for kid in self._kids(node.get("/K")):
                if isinstance(kid, pikepdf.Dictionary):
                    kid_page = self._page_of(kid, node_page)
                    role = self._role(kid)
                    if role == "TR":
                        rows.append((kid, kid_page))
                    elif role in ("THead", "TBody", "TFoot"):
                        collect_rows(kid, kid_page)

        collect_rows(element, page)

        occupied: set[tuple[int, int]] = set()
        pages: set[int] = set()
        for row_index, (row, row_page) in enumerate(rows):
            column = 0
            header = True
            for cell in self._kids(row.get("/K")):
                if not isinstance(cell, pikepdf.Dictionary) or self._role(cell) not in ("TD", "TH"):
                    continue
                header = header and self._role(cell) == "TH"
                while (row_index, column) in occupied:
                    column += 1
                row_span, col_span = 1, 1
                for attributes in self._kids(cell.get("/A")):
                    if isinstance(attributes, pikepdf.Dictionary):
                        row_span = int(attributes.get("/RowSpan", row_span))
                        col_span = int(attributes.get("/ColSpan", col_span))
                text, first = self._text(cell, self._page_of(cell, row_page))
                if first:
                    pages.add(first)
                table.cells.append(TableCell(self.next_id("cell"), row_index, column, row_span, col_span,
                                             self.fragment(text, first or row_page)))
                for r in range(row_index, row_index + row_span):
                    for c in range(column, column + col_span):
                        occupied.add((r, c))
                column += col_span
            if header and row_index == len(table.header_rows):
                table.header_rows.append(row_index)

        table.row_count = len(rows)
        table.column_count = max((c for _, c in occupied), default=-1) + 1
        table.page_numbers = sorted(pages)
        return table
