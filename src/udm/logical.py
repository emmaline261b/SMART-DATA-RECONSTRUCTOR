from dataclasses import dataclass, field
from typing import Literal

from .styles import LogicalStyleRegistry

# ============================================================
# LOGICAL TEXT
# ============================================================


@dataclass(slots=True)
class Paragraph:
    id: str

    kind: Literal[
        "title",
        "heading",
        "paragraph",
        "caption",
    ]

    source_references: list[str] = field(default_factory=list[str])

    style_id: str | None = None
    heading_level: int | None = None


# ============================================================
# LOGICAL TABLES
# ============================================================


@dataclass(slots=True)
class TableRow:
    id: str
    index: int

    height: float | None = None

    source_references: list[str] = field(default_factory=list[str])


@dataclass(slots=True)
class TableColumn:
    id: str
    index: int

    width: float | None = None

    source_references: list[str] = field(default_factory=list[str])


@dataclass(slots=True)
class TableCell:
    id: str

    row_index: int
    column_index: int

    row_span: int = 1
    column_span: int = 1

    source_references: list[str] = field(default_factory=list[str])

    content_ids: list[str] = field(default_factory=list[str])

    header_references: list[str] = field(default_factory=list[str])

    style_id: str | None = None


@dataclass(slots=True)
class Table:
    id: str

    rows: list[TableRow] = field(default_factory=list[TableRow])

    columns: list[TableColumn] = field(default_factory=list[TableColumn])

    cells: list[TableCell] = field(default_factory=list[TableCell])

    header_rows: list[int] = field(default_factory=list[int])

    header_columns: list[int] = field(default_factory=list[int])

    source_references: list[str] = field(default_factory=list[str])

    repeated_header_references: list[str] = field(default_factory=list[str])

    caption_id: str | None = None
    style_id: str | None = None

    @property
    def row_count(self) -> int:
        return len(self.rows)

    @property
    def column_count(self) -> int:
        return len(self.columns)


# ============================================================
# LOGICAL LISTS
# ============================================================


@dataclass(slots=True)
class ListItem:
    id: str

    content_ids: list[str] = field(default_factory=list[str])

    source_references: list[str] = field(default_factory=list[str])

    marker: str | None = None
    level: int = 0


@dataclass(slots=True)
class DocumentList:
    id: str

    kind: Literal["ordered", "unordered"]

    items: list[ListItem] = field(default_factory=list[ListItem])


# ============================================================
# LOGICAL GRAPHICS
# ============================================================


@dataclass(slots=True)
class LogicalGraphic:
    id: str

    kind: Literal[
        "image",
        "logo",
        "chart",
        "line",
        "shape",
        "decorative",
        "unknown",
    ]

    source_references: list[str] = field(default_factory=list[str])

    caption_id: str | None = None


# ============================================================
# PAGE HEADERS AND FOOTERS
# ============================================================


@dataclass(slots=True)
class PageDecoration:
    id: str

    kind: Literal[
        "page_header",
        "page_footer",
        "page_number",
    ]

    content_ids: list[str] = field(default_factory=list[str])

    source_page_ids: list[str] = field(default_factory=list[str])


# ============================================================
# REFERENCES AND NOTES
# ============================================================


@dataclass(slots=True)
class DocumentReference:
    id: str

    kind: Literal[
        "footnote",
        "endnote",
        "cross_reference",
        "hyperlink",
    ]

    source_references: list[str] = field(default_factory=list[str])

    content_ids: list[str] = field(default_factory=list[str])

    target_id: str | None = None
    target_url: str | None = None


# ============================================================
# TABLE OF CONTENTS
# ============================================================


@dataclass(slots=True)
class TableOfContentsEntry:
    id: str

    level: int

    title_references: list[str] = field(default_factory=list[str])

    page_label_references: list[str] = field(default_factory=list[str])

    target_id: str | None = None
    target_page_id: str | None = None


@dataclass(slots=True)
class TableOfContents:
    id: str

    entries: list[TableOfContentsEntry] = field(default_factory=list[TableOfContentsEntry])

    heading_id: str | None = None


# ============================================================
# DOCUMENT STRUCTURE
# ============================================================


@dataclass(slots=True)
class Section:
    id: str

    heading_id: str | None = None

    content_ids: list[str] = field(default_factory=list[str])

    layout_id: str | None = None


@dataclass(frozen=True, slots=True)
class LayoutBreak:
    id: str

    kind: Literal[
        "page_break",
        "section_break",
        "column_break",
    ]


# ============================================================
# LOGICAL DOCUMENT
# ============================================================

type LogicalElement = (
    Paragraph
    | Table
    | DocumentList
    | LogicalGraphic
    | PageDecoration
    | DocumentReference
    | TableOfContents
    | Section
    | LayoutBreak
)


@dataclass(slots=True)
class LogicalDocument:
    elements: dict[str, LogicalElement] = field(default_factory=dict[str, LogicalElement])

    content_ids: list[str] = field(default_factory=list[str])

    page_decoration_ids: list[str] = field(default_factory=list[str])

    styles: LogicalStyleRegistry = field(default_factory=LogicalStyleRegistry)
