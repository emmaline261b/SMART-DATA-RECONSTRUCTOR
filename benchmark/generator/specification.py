from __future__ import annotations

from dataclasses import dataclass

from typing import Literal

from src.udm.geometry import BoundingBox, Point
from src.udm.styles import Color

type PageRotation = Literal[0, 90, 180, 270]

type ScenarioLevel = Literal[
    "atomic",
    "composite",
    "complex",
]


@dataclass(frozen=True, slots=True)
class FontSpec:
    face_id: str = "ArialMT"
    size: float = 10.0


@dataclass(frozen=True, slots=True)
class TextSpec:
    id: str
    text: str
    origin: Point

    font: FontSpec = FontSpec()
    color: Color = Color(0.0, 0.0, 0.0)

    rotation: float = 0.0
    character_spacing: float = 0.0
    word_spacing: float = 0.0
    baseline_shift: float = 0.0


@dataclass(frozen=True, slots=True)
class LineSpec:
    id: str
    start: Point
    end: Point

    color: Color = Color(0.0, 0.0, 0.0)
    width: float = 1.0
    dash_pattern: tuple[float, ...] = ()


@dataclass(frozen=True, slots=True)
class RectangleSpec:
    id: str
    bbox: BoundingBox

    fill_color: Color | None = None
    stroke_color: Color | None = None
    stroke_width: float = 1.0
    dash_pattern: tuple[float, ...] = ()


type PhysicalElementSpec = (TextSpec | LineSpec | RectangleSpec)


@dataclass(frozen=True, slots=True)
class PageSpec:
    width: float = 595.2756
    height: float = 841.8898

    rotation: PageRotation = 0
    user_unit: float = 1.0

    media_box: BoundingBox | None = None
    crop_box: BoundingBox | None = None

    elements: tuple[PhysicalElementSpec, ...] = ()


@dataclass(frozen=True, slots=True)
class DocumentSpec:
    id: str
    title: str
    description: str
    level: ScenarioLevel

    pages: tuple[PageSpec, ...]

    seed: int = 42
    tags: tuple[str, ...] = ()
