from dataclasses import dataclass, field
from typing import Literal

# ============================================================
# GEOMETRY
# ============================================================


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """Rectangular area expressed in PDF points."""

    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0


@dataclass(frozen=True, slots=True)
class PageGeometry:
    """Physical dimensions and rotation of a PDF page."""

    width: float
    height: float
    rotation: Literal[0, 90, 180, 270]


# ============================================================
# COLORS AND STYLES
# ============================================================


@dataclass(frozen=True, slots=True)
class Color:
    """Color represented in the RGB color space."""

    red: float
    green: float
    blue: float
    opacity: float = 1.0


@dataclass(frozen=True, slots=True)
class TextStyle:
    """Visual properties of a text fragment."""

    font_name: str | None = None
    font_size: float | None = None

    bold: bool | None = None
    italic: bool | None = None
    underline: bool | None = None
    strikethrough: bool | None = None

    foreground_color: Color | None = None
    background_color: Color | None = None

    baseline_shift: float | None = None
    character_spacing: float | None = None
    word_spacing: float | None = None


@dataclass(frozen=True, slots=True)
class GraphicStyle:
    """Visual properties of a graphical element."""

    fill_color: Color | None = None
    stroke_color: Color | None = None
    stroke_width: float | None = None
    dash_pattern: tuple[float, ...] | None = None


@dataclass(slots=True)
class StyleRegistry:
    """Shared registry of document styles."""

    text_styles: dict[str, TextStyle] = field(default_factory=dict)

    graphic_styles: dict[str, GraphicStyle] = field(default_factory=dict)


# ============================================================
# PHYSICAL ELEMENTS
# ============================================================


@dataclass(frozen=True, slots=True)
class TextFragment:
    """Text fragment located on a source page."""

    id: str
    text: str
    bbox: BoundingBox

    style_id: str | None = None
    rotation: float = 0.0


@dataclass(frozen=True, slots=True)
class GraphicElement:
    """Graphical element located on a source page."""

    id: str

    kind: Literal[
        "image",
        "line",
        "rectangle",
        "path",
        "unknown",
    ]

    bbox: BoundingBox

    style_id: str | None = None
    resource_id: str | None = None


# ============================================================
# PHYSICAL PAGE
# ============================================================


@dataclass(slots=True)
class PhysicalPage:
    """Physical representation of a source PDF page."""

    id: str
    page_number: int
    geometry: PageGeometry

    text_fragments: list[TextFragment] = field(default_factory=list)

    graphic_elements: list[GraphicElement] = field(default_factory=list)


# ============================================================
# DOCUMENT RESOURCES
# ============================================================


@dataclass(frozen=True, slots=True)
class DocumentResource:
    """Reference to a resource stored outside the UDM."""

    id: str

    kind: Literal[
        "image",
        "font",
        "vector_graphic",
        "unknown",
    ]

    location: str
    media_type: str | None = None


# ============================================================
# PHYSICAL DOCUMENT
# ============================================================


@dataclass(slots=True)
class PhysicalDocument:
    """Physical layer of the Unified Document Model."""

    pages: list[PhysicalPage] = field(default_factory=list)

    styles: StyleRegistry = field(default_factory=StyleRegistry)

    resources: dict[str, DocumentResource] = field(default_factory=dict)


# ============================================================
# LOGICAL STYLES
# ============================================================


@dataclass(frozen=True, slots=True)
class ParagraphStyle:
    alignment: Literal["left", "center", "right", "justify"] | None = None

    line_spacing: float | None = None

    indent_left: float | None = None
    indent_right: float | None = None
    first_line_indent: float | None = None

    space_before: float | None = None
    space_after: float | None = None


@dataclass(frozen=True, slots=True)
class BorderStyle:
    width: float | None = None
    color: Color | None = None

    kind: Literal["solid", "dashed", "dotted", "double", "none"] | None = None


@dataclass(frozen=True, slots=True)
class BoxEdges:
    top: float | None = None
    right: float | None = None
    bottom: float | None = None
    left: float | None = None


@dataclass(frozen=True, slots=True)
class CellStyle:
    background_color: Color | None = None

    vertical_alignment: Literal["top", "center", "bottom"] | None = None

    padding: BoxEdges | None = None

    border_top: BorderStyle | None = None
    border_right: BorderStyle | None = None
    border_bottom: BorderStyle | None = None
    border_left: BorderStyle | None = None


@dataclass(frozen=True, slots=True)
class PageLayout:
    margins: BoxEdges | None = None
    column_count: int | None = None
    column_spacing: float | None = None


@dataclass(slots=True)
class LogicalStyleRegistry:
    paragraph_styles: dict[str, ParagraphStyle] = field(default_factory=dict)

    cell_styles: dict[str, CellStyle] = field(default_factory=dict)

    page_layouts: dict[str, PageLayout] = field(default_factory=dict)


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

    source_references: list[str] = field(default_factory=list)

    style_id: str | None = None
    heading_level: int | None = None


# ============================================================
# LOGICAL TABLES
# ============================================================


@dataclass(slots=True)
class TableCell:
    id: str

    row_index: int
    column_index: int

    row_span: int = 1
    column_span: int = 1

    source_references: list[str] = field(default_factory=list)

    header_references: list[str] = field(default_factory=list)

    style_id: str | None = None


@dataclass(slots=True)
class Table:
    id: str

    row_count: int
    column_count: int

    cells: list[TableCell] = field(default_factory=list)

    header_rows: list[int] = field(default_factory=list)

    header_columns: list[int] = field(default_factory=list)

    source_references: list[str] = field(default_factory=list)

    caption_id: str | None = None


# ============================================================
# LOGICAL LISTS
# ============================================================


@dataclass(slots=True)
class ListItem:
    id: str

    content_ids: list[str] = field(default_factory=list)

    marker: str | None = None
    level: int = 0


@dataclass(slots=True)
class DocumentList:
    id: str

    kind: Literal["ordered", "unordered"]

    items: list[ListItem] = field(default_factory=list)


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
        "shape",
        "decorative",
        "unknown",
    ]

    source_references: list[str] = field(default_factory=list)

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

    content_ids: list[str] = field(default_factory=list)

    source_page_ids: list[str] = field(default_factory=list)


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

    source_references: list[str] = field(default_factory=list)

    content_ids: list[str] = field(default_factory=list)

    target_id: str | None = None
    target_url: str | None = None


@dataclass(slots=True)
class TableOfContents:
    id: str

    entry_ids: list[str] = field(default_factory=list)


# ============================================================
# DOCUMENT STRUCTURE
# ============================================================


@dataclass(slots=True)
class Section:
    id: str

    heading_id: str | None = None

    content_ids: list[str] = field(default_factory=list)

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
    elements: dict[str, LogicalElement] = field(default_factory=dict)

    content_ids: list[str] = field(default_factory=list)

    page_decoration_ids: list[str] = field(default_factory=list)

    styles: LogicalStyleRegistry = field(default_factory=LogicalStyleRegistry)


# ============================================================
# RECONSTRUCTION METADATA
# ============================================================


@dataclass(frozen=True, slots=True)
class PropertyMetadata:
    """Provenance and verification of a reconstructed property."""

    status: Literal[
        "known",
        "unknown",
        "not_applicable",
    ]

    source: (
        Literal[
            "pdf",
            "deterministic",
            "ai",
            "ocr",
        ]
        | None
    ) = None

    confidence: float | None = None

    verification_status: Literal[
        "not_verified",
        "agreement",
        "disagreement",
        "unresolved",
    ] = "not_verified"

    source_references: tuple[str, ...] = ()


@dataclass(slots=True)
class ReconstructionMetadata:
    """Metadata indexed by element ID and property name."""

    properties: dict[str, dict[str, PropertyMetadata]] = field(default_factory=dict)


# ============================================================
# RECONSTRUCTION SCOPE
# ============================================================


@dataclass(frozen=True, slots=True)
class PageRegion:
    page_number: int
    bbox: BoundingBox


@dataclass(frozen=True, slots=True)
class ReconstructionScope:
    kind: Literal[
        "document",
        "pages",
        "regions",
    ] = "document"

    page_numbers: tuple[int, ...] = ()
    regions: tuple[PageRegion, ...] = ()


# ============================================================
# UNIFIED DOCUMENT MODEL
# ============================================================


@dataclass(slots=True)
class UnifiedDocument:
    """Unified representation of a reconstructed document."""

    schema_version: Literal["1.0"] = "1.0"

    physical: PhysicalDocument = field(default_factory=PhysicalDocument)

    logical: LogicalDocument = field(default_factory=LogicalDocument)

    metadata: ReconstructionMetadata = field(default_factory=ReconstructionMetadata)

    scope: ReconstructionScope = field(default_factory=ReconstructionScope)
