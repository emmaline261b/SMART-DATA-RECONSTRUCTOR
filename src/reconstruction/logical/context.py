"""What each table is about: fund, section, class, title.

Reports repeat the same table layout many times (one comparative table per
fund and share class). A value is only useful if we know whose it is, so
every table gets a *context*: the texts that describe it, general to
specific, each pointing to the element it was read from.

Table context (``Table.context``), in order:

1. **page_header** – running page headers of the table's page (umbrella
   reports often print the fund name there only). Pure dates are skipped.
2. **section** – headings of the sections that contain the table.
   "continued" / "cont." is removed, so a section that goes on over several
   pages reads the same everywhere.
3. **lead_in** – up to two short paragraphs right before the table in the
   same section and on the same page ("Statement of Total Return for the
   year ended …"), and the table caption.

Two heading patterns are handled specially:

* a heading followed by a sibling heading that starts in lower case is one
  heading wrapped over two lines ("Statement of Total Return" /
  "for the year ended …");
* an *empty* heading followed by same-level sibling headings on the same
  page groups them ("R-Class Distribution Units" above "Change in Net Asset
  Value per Unit", "Performance", "Prices" …), because classes and table
  titles are often printed in the same style.

Row context (``Table.row_context[r]``): label-only rows (text in the first
column, nothing else) split a table into groups. In a run of consecutive
labels the last one names the sub-section (row_section: "Performance") and
the ones before it name a group (row_group: "GBP Acc") that lasts until the
next run of two or more. A label cell whose lines change style ("GBP Inc" in
regular type above "Change in Net Assets Per Share" in bold) counts as
several labels. The first column of the header rows ("GBP Acc" printed next
to the column dates) is the first group. Labels made only of footnote
markers ("2", "*") are ignored.
"""

import re
from dataclasses import dataclass, field

from src.udm.logical import (
    LogicalDocument,
    PageDecoration,
    Paragraph,
    Section,
    Table,
    TableCell,
    TableContextEntry,
)
from src.udm.physical import TextFragment
from src.udm.text import join_fragments

_CONTINUED = re.compile(r"[\s,.:;–-]*\(?\s*(?:continued|cont\.?|contd\.?)\s*\)?\s*$", re.IGNORECASE)
_DATE_ONLY = re.compile(
    r"^\s*(?:\d{1,2}\s+)?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}\s*$"
    r"|^\s*\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\s*$|^\s*\d{4}\s*$",
    re.IGNORECASE,
)
_MARKER_ONLY = re.compile(r"^[\s\d*†‡§¹²³⁴⁵⁶⁷⁸⁹⁰,.()]*$")
MAX_LEAD_IN_WORDS = 20
MAX_LEAD_INS = 2

type Fragments = dict[str, TextFragment]


def clean(text: str) -> str:
    """Heading text without a trailing "continued"."""

    return _CONTINUED.sub("", " ".join(text.split())).strip()


def _text(references: list[str], fragments: Fragments) -> str:
    return join_fragments(fragments[r] for r in references if r in fragments)


@dataclass(slots=True)
class _Heading:
    text: str
    element_id: str
    references: list[str]
    level: int
    page: int | None


@dataclass(slots=True)
class _Walk:
    logical: LogicalDocument
    fragments: Fragments
    headers: dict[int, list[TableContextEntry]] = field(default_factory=dict[int, list[TableContextEntry]])


def attach_table_context(logical: LogicalDocument, fragments: Fragments) -> None:
    """Fill ``context`` and ``row_context`` of every table in ``logical``."""

    walk = _Walk(logical, fragments)
    for decoration_id in logical.page_decoration_ids:
        decoration = logical.elements[decoration_id]
        if not isinstance(decoration, PageDecoration) or decoration.kind != "page_header":
            continue
        text = clean(_text(decoration.source_references, fragments))
        if text and not _DATE_ONLY.match(text) and decoration.page_number is not None:
            walk.headers.setdefault(decoration.page_number, []).append(
                TableContextEntry("page_header", text, decoration.id, list(decoration.source_references))
            )
    _container(walk, logical.content_ids, [])

    for element in logical.elements.values():
        if isinstance(element, Table):
            element.row_context = row_context(element, fragments)


# ------------------------------------------------------------------ table context


def _heading_of(walk: _Walk, section: Section) -> _Heading | None:
    if section.heading_id is None:
        return None
    element = walk.logical.elements[section.heading_id]
    if not isinstance(element, Paragraph):
        return None
    return _Heading(_text(element.source_references, walk.fragments), element.id,
                    list(element.source_references), section.level, element.page_number)


def _starts_lower(text: str) -> bool:
    stripped = text.lstrip(" \"'‘“(")
    return bool(stripped) and stripped[0].islower()


def _container(walk: _Walk, ids: list[str], path: list[_Heading]) -> None:
    group: list[_Heading] = []  # empty same-level headings that group the following siblings
    pending: _Heading | None = None  # empty heading that may be wrapped into the next one

    for index, element_id in enumerate(ids):
        element = walk.logical.elements[element_id]

        if isinstance(element, Section):
            heading = _heading_of(walk, element)
            if heading is None:
                _container(walk, element.content_ids, path + group)
                continue

            if pending is not None and pending.level == heading.level and _starts_lower(heading.text):
                # One heading wrapped over two lines.
                heading = _Heading(f"{pending.text} {heading.text}", pending.element_id,
                                   pending.references + heading.references, heading.level, pending.page)
                if group and group[-1] is pending:
                    group.pop()
            pending = None

            if group and (group[0].level != heading.level or group[0].page != heading.page):
                group = []

            if not element.content_ids:
                group.append(heading)
                pending = heading
                continue

            _container(walk, element.content_ids, path + group + [heading])
            continue

        pending = None
        if isinstance(element, Table):
            _attach(walk, element, path, ids, index)


def _attach(walk: _Walk, table: Table, path: list[_Heading], ids: list[str], index: int) -> None:
    page = table.page_numbers[0] if table.page_numbers else None
    context: list[TableContextEntry] = [
        TableContextEntry(e.kind, e.text, e.element_id, list(e.source_references))
        for e in walk.headers.get(page if page is not None else -1, [])
    ]
    context += [TableContextEntry("section", clean(h.text), h.element_id, list(h.references))
                for h in path if clean(h.text)]

    lead_ins: list[TableContextEntry] = []
    for previous_id in reversed(ids[max(0, index - MAX_LEAD_INS):index]):
        previous = walk.logical.elements[previous_id]
        if not isinstance(previous, Paragraph) or previous.kind not in ("paragraph", "caption"):
            break
        if previous.page_number != page:
            break
        text = clean(_text(previous.source_references, walk.fragments))
        if not text or len(text.split()) > MAX_LEAD_IN_WORDS:
            break
        lead_ins.insert(0, TableContextEntry("lead_in", text, previous.id, list(previous.source_references)))
    context += lead_ins

    if table.caption_id is not None:
        caption = walk.logical.elements.get(table.caption_id)
        if isinstance(caption, Paragraph):
            context.append(TableContextEntry("caption", clean(_text(caption.source_references, walk.fragments)),
                                             caption.id, list(caption.source_references)))

    seen: set[str] = set()
    table.context = []
    for entry in context:
        key = entry.text.casefold()
        if key and key not in seen:
            seen.add(key)
            table.context.append(entry)


# ------------------------------------------------------------------ row context


def _label_parts(cell: TableCell, fragments: Fragments) -> list[tuple[str, list[str]]]:
    """Lines of a label cell, split where the style changes (a wrapped label
    in one style stays one part)."""

    placed = [fragments[r] for r in cell.source_references if r in fragments]
    if not placed:
        return []
    parts: list[list[TextFragment]] = []
    last_bottom: float | None = None
    last_style: str | None = None
    for fragment in placed:
        box = fragment.bbox
        new_line = box is not None and last_bottom is not None and box.y0 >= last_bottom - 1
        if parts and new_line and fragment.style_id != last_style:
            parts.append([fragment])
        elif parts:
            parts[-1].append(fragment)
        else:
            parts.append([fragment])
        if box is not None:
            last_bottom = box.y1 if new_line or last_bottom is None else max(last_bottom, box.y1)
        last_style = fragment.style_id
    return [(join_fragments(p), [f.id for f in p]) for p in parts if join_fragments(p).strip()]


def row_context(table: Table, fragments: Fragments) -> list[list[TableContextEntry]]:
    by_row: dict[int, list[TableCell]] = {}
    for cell in table.cells:
        by_row.setdefault(cell.row_index, []).append(cell)

    def label_cell(row: int) -> TableCell | None:
        return next((c for c in by_row.get(row, []) if c.column_index == 0), None)

    def has_values(row: int) -> bool:
        return any(c.column_index > 0 and _text(c.source_references, fragments).strip() for c in by_row.get(row, []))

    group: list[TableContextEntry] = []
    for row in table.header_rows:
        cell = label_cell(row)
        if cell is not None:
            group += [TableContextEntry("row_group", clean(text), cell.id, refs)
                      for text, refs in _label_parts(cell, fragments) if not _MARKER_ONLY.match(text)]
    section: list[TableContextEntry] = []
    run: list[TableContextEntry] = []  # labels of the current run of label-only rows

    result: list[list[TableContextEntry]] = [[] for _ in range(table.row_count)]
    for row in range(table.row_count):
        if row in table.header_rows:
            continue
        cell = label_cell(row)
        labels = [] if cell is None else [
            TableContextEntry("row_section", clean(text), cell.id, refs)
            for text, refs in _label_parts(cell, fragments) if not _MARKER_ONLY.match(text)
        ]
        if labels and not has_values(row):
            result[row] = list(group + section)
            run += labels
            if len(run) >= 2:
                group = [TableContextEntry("row_group", e.text, e.element_id, e.source_references) for e in run[:-1]]
            section = run[-1:]
            continue
        run = []
        result[row] = list(group + section)
    return result
