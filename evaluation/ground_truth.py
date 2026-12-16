"""Read the ground-truth structure of a DOCX file.

The structure comes from Word semantics, not from appearance:

* ``Title`` style                 -> title (level 0)
* ``Heading N`` style             -> heading level N
* ``w:outlineLvl`` (direct/style) -> heading level (value + 1)
* numbering (``w:numPr``) or ``List …`` styles -> list item (level = ilvl)
* ``Caption`` style               -> caption
* ``w:tbl``                       -> table (``gridSpan`` / ``vMerge`` honoured)
* header / footer parts           -> page furniture (page-number fields become ``#``)
* table of contents (``TOC n`` styles, also inside ``w:sdt`` content
  controls)                       -> toc_entry

This works for any DOCX, so you can drop your own files into the corpus.
"""

import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.document import Document as DocxDocument
from docx.oxml.ns import qn
from docx.styles.style import BaseStyle

from .outline import Block, Cell, Furniture, Outline

_HEADING_STYLE = re.compile(r"^heading (\d)$", re.I)
_TOC_STYLE = re.compile(r"^(?:toc|contents) ?\d$", re.I)
_PAGE_FIELDS = ("PAGE", "NUMPAGES", "SECTIONPAGES")
_LIST_STYLE = re.compile(r"^list (bullet|number|paragraph)(?: (\d))?$", re.I)


def _style_chain(style: BaseStyle | None) -> list[BaseStyle]:
    chain: list[BaseStyle] = []
    while style is not None and style not in chain:
        chain.append(style)
        style = style.base_style
    return chain


def _ppr_value(element: Any, tag: str) -> Any:
    p_pr = element.find(qn("w:pPr"))
    if p_pr is None:
        return None
    return p_pr.find(qn(tag))


def _is_page_field(instruction: str) -> bool:
    words = instruction.strip().split()
    return bool(words) and words[0].upper() in _PAGE_FIELDS


def _paragraph_text(p: Any) -> str:
    """Text of a w:p as it is printed.

    Page-number fields (PAGE, NUMPAGES) become ``#`` whether they are simple
    fields (``w:fldSimple``) or complex ones (``w:fldChar`` begin /
    separate / end), and with or without a cached result. Other fields
    (e.g. TOC, hyperlinks) keep their cached result text.
    """

    parts: list[str] = []
    # Stack of complex fields: [instruction, in_result, is_page_field]
    fields: list[list[Any]] = []

    for node in p.iter():
        tag = node.tag
        if tag == qn("w:fldSimple"):
            if _is_page_field(node.get(qn("w:instr")) or ""):
                parts.append("#")
            continue
        if tag == qn("w:fldChar"):
            kind = node.get(qn("w:fldCharType"))
            if kind == "begin":
                fields.append(["", False, False])
            elif kind == "separate" and fields:
                fields[-1][1] = True
                fields[-1][2] = _is_page_field(fields[-1][0])
                if fields[-1][2]:
                    parts.append("#")
            elif kind == "end" and fields:
                field = fields.pop()
                if not field[1] and _is_page_field(field[0]):
                    parts.append("#")  # field without a result section
            continue
        if tag == qn("w:instrText"):
            if fields:
                fields[-1][0] += node.text or ""
            continue
        if tag == qn("w:t"):
            parent = node.getparent()
            grandparent = parent.getparent() if parent is not None else None
            if grandparent is not None and grandparent.tag == qn("w:fldSimple"):
                if _is_page_field(grandparent.get(qn("w:instr")) or ""):
                    continue  # already emitted as '#'
            if any(f[2] for f in fields):
                continue  # cached page number of a complex field
            parts.append(node.text or "")
        elif tag == qn("w:tab"):
            parts.append(" ")
        elif tag == qn("w:br") and node.get(qn("w:type")) not in ("page", "column"):
            parts.append(" ")
    return " ".join("".join(parts).split())


def _classify(doc: DocxDocument, p: Any) -> tuple[str, int | None]:
    style_id = None
    p_pr = p.find(qn("w:pPr"))
    if p_pr is not None and p_pr.find(qn("w:pStyle")) is not None:
        style_id = p_pr.find(qn("w:pStyle")).get(qn("w:val"))

    style = None
    if style_id:
        try:
            style = next(s for s in doc.styles if s.style_id == style_id)
        except StopIteration:
            style = None

    chain = _style_chain(style)
    names = [s.name or "" for s in chain]

    for name in names:
        if _TOC_STYLE.match(name):
            return "toc_entry", None

    for name in names:
        if name.lower() == "title":
            return "title", 0
        match = _HEADING_STYLE.match(name)
        if match:
            return "heading", int(match.group(1))

    outline = _ppr_value(p, "w:outlineLvl")
    if outline is None:
        for s in chain:
            outline = _ppr_value(s.element, "w:outlineLvl")
            if outline is not None:
                break
    if outline is not None and int(outline.get(qn("w:val"))) < 9:
        return "heading", int(outline.get(qn("w:val"))) + 1

    if any(name.lower() == "caption" for name in names):
        return "caption", None

    num_pr = _ppr_value(p, "w:numPr")
    if num_pr is not None:
        ilvl = num_pr.find(qn("w:ilvl"))
        return "list_item", int(ilvl.get(qn("w:val"))) if ilvl is not None else 0

    for name in names:
        match = _LIST_STYLE.match(name)
        if match and match.group(1).lower() != "paragraph":
            return "list_item", int(match.group(2)) - 1 if match.group(2) else 0

    return "paragraph", None


def _table(tbl: Any) -> Block:
    cells: list[Cell] = []
    open_vertical: dict[int, Cell] = {}  # column -> cell being vertically merged
    header_rows = 0
    rows = tbl.findall(qn("w:tr"))

    for row_index, tr in enumerate(rows):
        tr_pr = tr.find(qn("w:trPr"))
        if tr_pr is not None and tr_pr.find(qn("w:tblHeader")) is not None and header_rows == row_index:
            header_rows += 1

        column = 0
        for tc in tr.findall(qn("w:tc")):
            tc_pr = tc.find(qn("w:tcPr"))
            span = 1
            v_merge = None
            if tc_pr is not None:
                grid_span = tc_pr.find(qn("w:gridSpan"))
                if grid_span is not None:
                    span = int(grid_span.get(qn("w:val")))
                v_merge = tc_pr.find(qn("w:vMerge"))

            text = " ".join(_paragraph_text(p) for p in tc.findall(qn("w:p"))).strip()

            if v_merge is not None and v_merge.get(qn("w:val")) != "restart" and column in open_vertical:
                open_vertical[column].row_span += 1
            else:
                cell = Cell(row_index, column, text, 1, span)
                cells.append(cell)
                if v_merge is not None:
                    open_vertical[column] = cell
                else:
                    open_vertical.pop(column, None)
            column += span

    columns = max((c.column + c.column_span for c in cells), default=0)
    return Block("table", cells=cells, rows=len(rows), columns=columns, header_rows=header_rows)


def outline_from_docx(path: Path) -> Outline:
    doc = Document(str(path))
    outline = Outline(path.stem)

    def visit(container: Any, in_toc: bool) -> None:
        for child in container.iterchildren():
            if child.tag == qn("w:p"):
                text = _paragraph_text(child)
                if not text:
                    continue
                kind, level = _classify(doc, child)
                if in_toc and kind == "paragraph":
                    kind = "toc_entry"  # e.g. Google Docs TOC without TOC styles
                outline.blocks.append(Block(kind, text, level))  # type: ignore[arg-type]
            elif child.tag == qn("w:tbl"):
                outline.blocks.append(_table(child))
            elif child.tag == qn("w:sdt"):
                gallery = child.find(f"{qn('w:sdtPr')}/{qn('w:docPartObj')}/{qn('w:docPartGallery')}")
                is_toc = gallery is not None and "contents" in (gallery.get(qn("w:val")) or "").lower()
                content = child.find(qn("w:sdtContent"))
                if content is not None:
                    visit(content, in_toc or is_toc)

    visit(doc.element.body, False)

    seen: set[tuple[str, str]] = set()
    for section in doc.sections:
        for kind, part in (("page_header", section.header), ("page_footer", section.footer)):
            for paragraph in part.paragraphs:
                text = _paragraph_text(paragraph._p)  # pyright: ignore[reportPrivateUsage]
                if text and (kind, text) not in seen:
                    seen.add((kind, text))
                    outline.furniture.append(Furniture(kind, text))  # type: ignore[arg-type]

    return outline
