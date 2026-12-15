from dataclasses import dataclass, field
from typing import Literal

from .geometry import (
    BoundingBox,
    BoundingBoxKind,
    PageGeometry,
    CharacterGeometry,
    GlyphGeometry,
)
from .styles import StyleRegistry

# ============================================================
# PHYSICAL TEXT
# ============================================================


@dataclass(frozen=True, slots=True)
class TextFragment:
    """Text fragment located on a source page."""

    id: str
    text: str
    bbox: BoundingBox | None

    style_id: str | None = None
    rotation: float | None = None
    bbox_kind: BoundingBoxKind | None = None

    def __post_init__(self) -> None:

        if self.bbox is None:

            if self.bbox_kind is not None:

                raise ValueError("Missing bounding box cannot have a kind")

        elif self.bbox_kind is None:

            object.__setattr__(
                self,
                "bbox_kind",
                "unknown",
            )


@dataclass(frozen=True, slots=True)
class TextGeometryDetails:
    """Detailed geometry of a selected text fragment."""

    fragment_id: str

    characters: tuple[CharacterGeometry, ...] | None = None
    glyphs: tuple[GlyphGeometry, ...] | None = None


# ============================================================
# PHYSICAL GRAPHICS
# ============================================================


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

    text_fragments: list[TextFragment] = field(default_factory=list[TextFragment])

    graphic_elements: list[GraphicElement] = field(default_factory=list[GraphicElement])

    text_geometry_details: dict[str, TextGeometryDetails] | None = None


# ============================================================
# DOCUMENT RESOURCES
# ============================================================


@dataclass(frozen=True, slots=True)
class DocumentResource:
    """Reference to a session-scoped document resource."""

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

    pages: list[PhysicalPage] = field(default_factory=list[PhysicalPage])

    styles: StyleRegistry = field(default_factory=StyleRegistry)

    resources: dict[str, DocumentResource] = field(
        default_factory=dict[str, DocumentResource]
    )
