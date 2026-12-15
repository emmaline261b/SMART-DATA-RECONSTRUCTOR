"""Read the ground-truth structure of a DOCX file.

The structure comes from Word semantics, not from appearance:

* ``Title`` style                 -> title (level 0)
* ``Heading N`` style             -> heading level N
* ``w:outlineLvl`` (direct/style) -> heading level (value + 1)
* numbering (``w:numPr``) or ``List …`` styles -> list item (level = ilvl)
* ``Caption`` style               -> caption
* ``w:tbl``                       -> table (``gridSpan`` / ``vMerge`` honoured)
* header / footer parts           -> page furniture (fields become ``#``)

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


def _paragraph_text(p: Any) -> str:
    """Text of a w:p, including field results (fields become '#')."""

    parts: list[str] = []
    for node in p.iter():
        if node.tag == qn("w:t"):
            parent = node.getparent()
            in_field = parent is not None and parent.getparent() is not None and parent.getparent().tag == qn("w:fldSimple")
            parts.append("#" if in_field else (node.text or ""))
        elif node.tag == qn("w:tab"):
            parts.append(" ")
        elif node.tag == qn("w:br") and node.get(qn("w:type")) not in ("page", "column"):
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

    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            text = _paragraph_text(child)
            if not text:
                continue
            kind, level = _classify(doc, child)
            outline.blocks.append(Block(kind, text, level))  # type: ignore[arg-type]
        elif child.tag == qn("w:tbl"):
            outline.blocks.append(_table(child))

    seen: set[tuple[str, str]] = set()
    for section in doc.sections:
        for kind, part in (("page_header", section.header), ("page_footer", section.footer)):
            for paragraph in part.paragraphs:
                text = _paragraph_text(paragraph._p)  # pyright: ignore[reportPrivateUsage]
                if text and (kind, text) not in seen:
                    seen.add((kind, text))
                    outline.furniture.append(Furniture(kind, text))  # type: ignore[arg-type]

    return outline
