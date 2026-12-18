"""Logical layer: document structure and hierarchy.

Logical elements never copy text. They point at physical text fragments
through ``source_references`` (fragment ids). Use ``src.udm.text`` to
resolve the text of an element.
"""

from dataclasses import dataclass, field
from typing import Literal

# ============================================================
# TEXT BLOCKS
# ============================================================

type ParagraphKind = Literal["title", "heading", "paragraph", "caption"]


@dataclass(slots=True)
class Paragraph:
    id: str

    kind: ParagraphKind

    source_references: list[str] = field(default_factory=list[str])

    heading_level: int | None = None  # 1..n for headings, 0 for the title

    page_number: int | None = None

    placement_id: str | None = None  # layout placement it was built from


# ============================================================
# LISTS
# ============================================================


@dataclass(slots=True)
class ListItem:
    id: str

    source_references: list[str] = field(default_factory=list[str])

    marker: str | None = None
    level: int = 0

    placement_id: str | None = None


@dataclass(slots=True)
class DocumentList:
    id: str

    kind: Literal["ordered", "unordered"]

    items: list[ListItem] = field(default_factory=list[ListItem])


# ============================================================
# TABLES
# ============================================================


@dataclass(slots=True)
class TableCell:
    id: str

    row_index: int
    column_index: int

    row_span: int = 1
    column_span: int = 1

    source_references: list[str] = field(default_factory=list[str])


@dataclass(slots=True)
class TableContextEntry:
    """One piece of text that says what a table is about.

    Entries of a table go from general to specific, e.g. fund name from the
    page header, section headings, the class heading, the table title.
    ``text`` is cleaned ("continued" removed); ``element_id`` and
    ``source_references`` point to where it was read.
    """

    kind: Literal["page_header", "section", "lead_in", "caption", "row_group", "row_section"]
    text: str
    element_id: str | None = None
    source_references: list[str] = field(default_factory=list[str])


@dataclass(slots=True)
class Table:
    id: str

    row_count: int = 0
    column_count: int = 0

    cells: list[TableCell] = field(default_factory=list[TableCell])

    header_rows: list[int] = field(default_factory=list[int])

    page_numbers: list[int] = field(default_factory=list[int])

    caption_id: str | None = None

    placement_id: str | None = None

    # How rows/columns were found: "rules" (drawn lines) or "alignment"
    # (positions of text). Lets consumers judge how far to trust cells.
    structure_source: Literal["rules", "alignment", "tatr"] | None = None

    # What the table is about, general to specific (see TableContextEntry).
    context: list[TableContextEntry] = field(default_factory=list[TableContextEntry])

    # For every row: the label-only rows above it that it belongs to, e.g. a
    # share class ("GBP Acc", kind row_group) and a section ("Performance",
    # kind row_section). element_id is the label cell.
    row_context: list[list[TableContextEntry]] = field(default_factory=list[list[TableContextEntry]])

    def cell_at(self, row: int, column: int) -> TableCell | None:
        """Return the cell covering (row, column), honouring spans."""

        for cell in self.cells:
            if (
                cell.row_index <= row < cell.row_index + cell.row_span
                and cell.column_index <= column < cell.column_index + cell.column_span
            ):
                return cell

        return None


# ============================================================
# PAGE FURNITURE AND NOTES
# ============================================================


@dataclass(slots=True)
class PageDecoration:
    id: str

    kind: Literal["page_header", "page_footer", "page_number"]

    source_references: list[str] = field(default_factory=list[str])

    page_number: int | None = None

    placement_id: str | None = None


@dataclass(slots=True)
class Note:
    id: str

    kind: Literal["footnote", "endnote"]

    source_references: list[str] = field(default_factory=list[str])

    marker: str | None = None

    placement_id: str | None = None


# ============================================================
# TABLE OF CONTENTS
# ============================================================


@dataclass(slots=True)
class TableOfContentsEntry:
    id: str

    source_references: list[str] = field(default_factory=list[str])

    target_page: str | None = None  # page label as printed, e.g. "17"


@dataclass(slots=True)
class TableOfContents:
    id: str

    entries: list[TableOfContentsEntry] = field(default_factory=list[TableOfContentsEntry])

    page_number: int | None = None

    placement_id: str | None = None


# ============================================================
# HIERARCHY
# ============================================================


@dataclass(slots=True)
class Section:
    """A heading together with everything that belongs to it.

    ``content_ids`` may contain nested sections, which is how the
    document hierarchy is represented.
    """

    id: str

    level: int

    heading_id: str | None = None

    content_ids: list[str] = field(default_factory=list[str])


type LogicalElement = (
    Paragraph | DocumentList | Table | PageDecoration | Note | TableOfContents | Section
)


@dataclass(slots=True)
class LogicalDocument:
    elements: dict[str, LogicalElement] = field(
        default_factory=dict[str, LogicalElement]
    )

    # Top-level content in reading order (usually sections).
    content_ids: list[str] = field(default_factory=list[str])

    page_decoration_ids: list[str] = field(default_factory=list[str])

    note_ids: list[str] = field(default_factory=list[str])

    def add(self, element: LogicalElement) -> str:
        if element.id in self.elements:
            raise ValueError(f"Duplicate logical element id: {element.id}")

        self.elements[element.id] = element
        return element.id
