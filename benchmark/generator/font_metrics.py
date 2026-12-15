from __future__ import annotations

from dataclasses import dataclass
from math import cos, radians, sin
from typing import Protocol, cast
from collections.abc import Mapping

from fontTools.pens.boundsPen import BoundsPen  # pyright: ignore[reportMissingTypeStubs]
from fontTools.ttLib import TTFont  # pyright: ignore[reportMissingTypeStubs]

from src.udm.geometry import BoundingBox, Point

from .font_registry import FontFace, FontRegistry
from .specification import TextSpec


class _HeadTable(Protocol):
    unitsPerEm: int


class _HorizontalHeader(Protocol):
    ascent: int
    descent: int
    lineGap: int


class _HorizontalMetrics(Protocol):
    metrics: Mapping[str, tuple[int, int]]


class _Glyph(Protocol):
    def draw(self, pen: BoundsPen) -> None: ...


class _BoundsResult(Protocol):
    bounds: tuple[float, float, float, float] | None


class _MetricsFont(Protocol):
    def getBestCmap(self) -> dict[int, str] | None: ...

    def getGlyphSet(self) -> Mapping[str, _Glyph]: ...

    def getGlyphID(self, glyphName: str) -> int: ...

    def __getitem__(self, tag: str) -> object: ...

    def close(self) -> None: ...


@dataclass(frozen=True, slots=True)
class FontMetrics:
    units_per_em: int
    ascender: float
    descender: float
    line_gap: float


@dataclass(frozen=True, slots=True)
class GlyphMetrics:
    glyph_id: int
    glyph_name: str
    advance_width: float
    ink_bounds: BoundingBox | None


@dataclass(frozen=True, slots=True)
class CharacterMetrics:
    text_offset: int
    character: str
    glyph_id: int
    origin: Point
    advance_width: float
    typographic_bbox: BoundingBox
    ink_bbox: BoundingBox | None


@dataclass(frozen=True, slots=True)
class TextMetrics:
    advance_width: float
    typographic_bbox: BoundingBox
    ink_bbox: BoundingBox | None
    characters: tuple[CharacterMetrics, ...]


def open_font(face: FontFace) -> TTFont:
    if face.subfont_index is None:
        return TTFont(face.file_path)

    return TTFont(
        face.file_path,
        fontNumber=face.subfont_index,
    )


def union_boxes(
    boxes: tuple[BoundingBox, ...],
) -> BoundingBox:

    if not boxes:
        raise ValueError("No bounding boxes supplied")

    return BoundingBox(
        x0=min(box.x0 for box in boxes),
        y0=min(box.y0 for box in boxes),
        x1=max(box.x1 for box in boxes),
        y1=max(box.y1 for box in boxes),
    )


def transform_point(
    x: float,
    y: float,
    origin: Point,
    rotation: float,
) -> Point:

    angle = radians(rotation)

    return Point(
        x=origin.x + x * cos(angle) - y * sin(angle),
        y=origin.y + x * sin(angle) + y * cos(angle),
    )


def transform_bbox(
    bbox: BoundingBox,
    origin: Point,
    rotation: float,
) -> BoundingBox:

    corners = (
        (bbox.x0, bbox.y0),
        (bbox.x0, bbox.y1),
        (bbox.x1, bbox.y0),
        (bbox.x1, bbox.y1),
    )

    points = tuple(transform_point(x, y, origin, rotation) for x, y in corners)

    return BoundingBox(
        x0=min(point.x for point in points),
        y0=min(point.y for point in points),
        x1=max(point.x for point in points),
        y1=max(point.y for point in points),
    )


class FontMetricsReader:

    def __init__(self, face: FontFace) -> None:
        self.face = face

        if face.variable:
            raise ValueError(f"Static font required: {face.face_id}")

        self._font = cast(_MetricsFont, open_font(face))
        self._cmap = self._font.getBestCmap() or {}
        self._glyph_set = self._font.getGlyphSet()
        self._horizontal_metrics = cast(
            _HorizontalMetrics,
            self._font["hmtx"],
        ).metrics

        head = cast(_HeadTable, self._font["head"])
        hhea = cast(_HorizontalHeader, self._font["hhea"])

        self.metrics = FontMetrics(
            units_per_em=int(head.unitsPerEm),
            ascender=float(hhea.ascent),
            descender=float(hhea.descent),
            line_gap=float(hhea.lineGap),
        )

        self._glyph_cache: dict[str, GlyphMetrics] = {}

    def close(self) -> None:
        self._font.close()

    def glyph_metrics(
        self,
        character: str,
    ) -> GlyphMetrics:

        if len(character) != 1:
            raise ValueError("Exactly one Unicode character required")

        glyph_name = self._cmap.get(ord(character))

        if glyph_name is None:
            raise ValueError(
                f"Missing glyph in {self.face.face_id}: " f"U+{ord(character):04X}"
            )

        cached = self._glyph_cache.get(glyph_name)

        if cached is not None:
            return cached

        advance_width, _ = self._horizontal_metrics[glyph_name]

        pen = BoundsPen(self._glyph_set)
        self._glyph_set[glyph_name].draw(pen)

        ink_bounds = None

        bounds = cast(_BoundsResult, pen).bounds

        if bounds is not None:
            x0, y0, x1, y1 = bounds

            ink_bounds = BoundingBox(
                x0=float(x0),
                y0=float(y0),
                x1=float(x1),
                y1=float(y1),
            )

        metrics = GlyphMetrics(
            glyph_id=self._font.getGlyphID(glyph_name),
            glyph_name=glyph_name,
            advance_width=float(advance_width),
            ink_bounds=ink_bounds,
        )

        self._glyph_cache[glyph_name] = metrics

        return metrics


class TextMetricsCalculator:

    def __init__(self, registry: FontRegistry) -> None:
        self._registry = registry
        self._readers: dict[str, FontMetricsReader] = {}

    def close(self) -> None:
        for reader in self._readers.values():
            reader.close()

        self._readers.clear()

    def _get_reader(
        self,
        face_id: str,
    ) -> FontMetricsReader:

        reader = self._readers.get(face_id)

        if reader is None:
            face = self._registry.get(face_id)
            reader = FontMetricsReader(face)
            self._readers[face_id] = reader

        return reader

    def measure(self, spec: TextSpec) -> TextMetrics:

        if not spec.text:
            raise ValueError("Text cannot be empty")

        if spec.font.size <= 0:
            raise ValueError("Font size must be positive")

        if "\n" in spec.text or "\r" in spec.text:
            raise ValueError("Single-line text required")

        reader = self._get_reader(spec.font.face_id)
        font_metrics = reader.metrics

        scale = spec.font.size / font_metrics.units_per_em

        ascender = font_metrics.ascender * scale
        descender = font_metrics.descender * scale

        cursor = 0.0
        baseline = -spec.baseline_shift

        characters: list[CharacterMetrics] = []
        ink_boxes: list[BoundingBox] = []
        typographic_boxes: list[BoundingBox] = []

        for offset, character in enumerate(spec.text):

            glyph = reader.glyph_metrics(character)

            advance = glyph.advance_width * scale

            spacing = spec.character_spacing

            if character == " ":
                spacing += spec.word_spacing

            local_typographic_bbox = BoundingBox(
                x0=cursor,
                y0=baseline - ascender,
                x1=cursor + advance,
                y1=baseline - descender,
            )

            typographic_bbox = transform_bbox(
                local_typographic_bbox,
                spec.origin,
                spec.rotation,
            )

            ink_bbox = None

            if glyph.ink_bounds is not None:

                bounds = glyph.ink_bounds

                local_ink_bbox = BoundingBox(
                    x0=cursor + bounds.x0 * scale,
                    y0=baseline - bounds.y1 * scale,
                    x1=cursor + bounds.x1 * scale,
                    y1=baseline - bounds.y0 * scale,
                )

                ink_bbox = transform_bbox(
                    local_ink_bbox,
                    spec.origin,
                    spec.rotation,
                )

                ink_boxes.append(ink_bbox)

            character_origin = transform_point(
                cursor,
                baseline,
                spec.origin,
                spec.rotation,
            )

            characters.append(
                CharacterMetrics(
                    text_offset=offset,
                    character=character,
                    glyph_id=glyph.glyph_id,
                    origin=character_origin,
                    advance_width=advance,
                    typographic_bbox=typographic_bbox,
                    ink_bbox=ink_bbox,
                )
            )

            typographic_boxes.append(typographic_bbox)

            cursor += advance + spacing

        return TextMetrics(
            advance_width=cursor,
            typographic_bbox=union_boxes(tuple(typographic_boxes)),
            ink_bbox=(union_boxes(tuple(ink_boxes)) if ink_boxes else None),
            characters=tuple(characters),
        )
