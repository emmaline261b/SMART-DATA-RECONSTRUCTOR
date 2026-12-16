from dataclasses import dataclass, field
from typing import Literal

from .geometry import BoundingBox, PageGeometry
from .styles import StyleRegistry


@dataclass(frozen=True, slots=True)
class TextFragment:
    """A run of text on one line that shares a single style.

    ``bbox`` is ``None`` when the engine cannot locate the text
    (for example when it is read from a tagged structure tree).
    """

    id: str
    text: str
    bbox: BoundingBox | None

    style_id: str | None = None

    # Text direction in degrees, counter-clockwise (0 = normal text).
    # Diagonal text is typical for watermarks.
    rotation: float = 0.0


@dataclass(frozen=True, slots=True)
class GraphicElement:
    """Vector graphic that may carry structure (table rules, boxes)."""

    id: str

    kind: Literal["line", "rectangle", "image"]

    bbox: BoundingBox

    filled: bool | None = None
    stroked: bool | None = None


type PlacementKind = Literal[
    "title",
    "section_header",
    "page_header",
    "page_footer",
    "table",
    "text",
    "list_item",
    "footnote",
    "caption",
    "picture",
    "formula",
    "code",
    "document_index",
    "key_value_region",
    "form",
    "checkbox",
    "other",
]


@dataclass(frozen=True, slots=True)
class LayoutPlacement:
    """Where a layout model located an element on the page.

    A placement says *what kind* of element occupies an area of the page
    (a table, a page header, a section header ...). Its text still comes
    from the text fragments inside ``bbox``.
    """

    id: str

    kind: PlacementKind

    bbox: BoundingBox

    confidence: float

    source: str  # model that produced it, e.g. "docling-layout-heron"

    source_label: str | None = None  # label as reported by the model


@dataclass(slots=True)
class PhysicalPage:
    id: str
    page_number: int
    geometry: PageGeometry

    text_fragments: list[TextFragment] = field(default_factory=list[TextFragment])

    graphic_elements: list[GraphicElement] = field(default_factory=list[GraphicElement])

    layout_placements: list[LayoutPlacement] = field(default_factory=list[LayoutPlacement])


@dataclass(slots=True)
class PhysicalDocument:
    """Physical layer of the Unified Document Model."""

    pages: list[PhysicalPage] = field(default_factory=list[PhysicalPage])

    styles: StyleRegistry = field(default_factory=StyleRegistry)

    def fragment_index(self) -> dict[str, TextFragment]:
        return {
            fragment.id: fragment
            for page in self.pages
            for fragment in page.text_fragments
        }
