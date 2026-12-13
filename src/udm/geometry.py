from dataclasses import dataclass
from typing import Literal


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


@dataclass(frozen=True, slots=True)
class Point:
    """Position expressed in PDF points."""

    x: float
    y: float


@dataclass(frozen=True, slots=True)
class CharacterGeometry:
    """Geometry of a character within a text fragment."""

    text_offset: int
    bbox: BoundingBox

    origin: Point | None = None


@dataclass(frozen=True, slots=True)
class GlyphGeometry:
    """Geometry of a rendered glyph."""

    bbox: BoundingBox

    glyph_id: int | None = None
    origin: Point | None = None

    text_start: int | None = None
    text_end: int | None = None
