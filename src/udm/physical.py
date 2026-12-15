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


@dataclass(frozen=True, slots=True)
class GraphicElement:
    """Vector graphic that may carry structure (table rules, boxes)."""

    id: str

    kind: Literal["line", "rectangle", "image"]

    bbox: BoundingBox

    filled: bool | None = None
    stroked: bool | None = None


@dataclass(slots=True)
class PhysicalPage:
    id: str
    page_number: int
    geometry: PageGeometry

    text_fragments: list[TextFragment] = field(default_factory=list[TextFragment])

    graphic_elements: list[GraphicElement] = field(default_factory=list[GraphicElement])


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
