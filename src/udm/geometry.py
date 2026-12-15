from dataclasses import dataclass
from typing import Literal

type PageRotation = Literal[0, 90, 180, 270]


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """Rectangle in PDF points, origin at the top-left corner of the page.

    ``y`` grows downwards (``y0`` is the top edge, ``y1`` the bottom edge).
    """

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

    @property
    def center_x(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def center_y(self) -> float:
        return (self.y0 + self.y1) / 2

    def contains_point(self, x: float, y: float, tolerance: float = 0.0) -> bool:
        return (
            self.x0 - tolerance <= x <= self.x1 + tolerance
            and self.y0 - tolerance <= y <= self.y1 + tolerance
        )


@dataclass(frozen=True, slots=True)
class PageGeometry:
    """Displayed page dimensions and source rotation."""

    width: float
    height: float
    rotation: PageRotation


@dataclass(frozen=True, slots=True)
class Point:
    """Position expressed in PDF points."""

    x: float
    y: float
