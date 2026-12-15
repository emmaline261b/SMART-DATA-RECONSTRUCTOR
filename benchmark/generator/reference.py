from __future__ import annotations

from typing import Literal

from src.udm.geometry import (
    BoundingBox,
    CharacterGeometry,
    GlyphGeometry,
    PageGeometry,
    Point,
)

from src.udm.models import UnifiedDocument

from src.udm.physical import (
    GraphicElement,
    PhysicalPage,
    TextFragment,
    TextGeometryDetails,
)

from src.udm.styles import GraphicStyle, TextStyle

from .font_metrics import TextMetricsCalculator
from .font_registry import FontRegistry

from .specification import (
    DocumentSpec,
    LineSpec,
    PageSpec,
    RectangleSpec,
    TextSpec,
)


class PageTransform:

    def __init__(self, page: PageSpec) -> None:
        self.media = page.media_box or BoundingBox(
            0.0,
            0.0,
            page.width,
            page.height,
        )

        self.crop = page.crop_box or self.media

        self.rotation: Literal[0, 90, 180, 270] = page.rotation
        self.scale = page.user_unit

        if self.scale <= 0:
            raise ValueError("Invalid UserUnit")

        if self.crop.width <= 0 or self.crop.height <= 0:
            raise ValueError("Invalid CropBox")

    @property
    def geometry(self) -> PageGeometry:

        width = self.crop.width * self.scale
        height = self.crop.height * self.scale

        if self.rotation in (90, 270):
            width, height = height, width

        return PageGeometry(
            width=width,
            height=height,
            rotation=self.rotation,
        )

    def point(self, point: Point) -> Point:

        x = point.x + self.media.x0 - self.crop.x0

        y = point.y - self.media.y1 + self.crop.y1

        width = self.crop.width
        height = self.crop.height

        match self.rotation:

            case 0:
                rx, ry = x, y

            case 90:
                rx, ry = height - y, x

            case 180:
                rx, ry = width - x, height - y

            case 270:
                rx, ry = y, width - x

        return Point(
            rx * self.scale,
            ry * self.scale,
        )

    def bbox(self, bbox: BoundingBox) -> BoundingBox:

        points = (
            self.point(Point(bbox.x0, bbox.y0)),
            self.point(Point(bbox.x0, bbox.y1)),
            self.point(Point(bbox.x1, bbox.y0)),
            self.point(Point(bbox.x1, bbox.y1)),
        )

        return BoundingBox(
            x0=min(point.x for point in points),
            y0=min(point.y for point in points),
            x1=max(point.x for point in points),
            y1=max(point.y for point in points),
        )


class ReferenceGenerator:

    def __init__(self, registry: FontRegistry) -> None:
        self._registry = registry

    def generate(
        self,
        spec: DocumentSpec,
    ) -> UnifiedDocument:

        document = UnifiedDocument()

        calculator = TextMetricsCalculator(self._registry)

        text_style_ids: dict[TextStyle, str] = {}
        graphic_style_ids: dict[GraphicStyle, str] = {}

        def register_text_style(style: TextStyle) -> str:

            existing = text_style_ids.get(style)

            if existing is not None:
                return existing

            style_id = f"style.text_{len(text_style_ids) + 1}"

            text_style_ids[style] = style_id

            document.physical.styles.text_styles[style_id] = style

            return style_id

        def register_graphic_style(
            style: GraphicStyle,
        ) -> str:

            existing = graphic_style_ids.get(style)

            if existing is not None:
                return existing

            style_id = f"style.graphic_{len(graphic_style_ids) + 1}"

            graphic_style_ids[style] = style_id

            document.physical.styles.graphic_styles[style_id] = style

            return style_id

        try:
            for page_number, page_spec in enumerate(
                spec.pages,
                start=1,
            ):

                transform = PageTransform(page_spec)

                page_id = f"physical.page_{page_number}"

                page = PhysicalPage(
                    id=page_id,
                    page_number=page_number,
                    geometry=transform.geometry,
                    text_geometry_details={},
                )

                for element in page_spec.elements:

                    element_id = f"{page_id}.{element.id}"

                    match element:

                        case TextSpec():

                            face = self._registry.get(element.font.face_id)

                            metrics = calculator.measure(element)

                            scale = transform.scale

                            style = TextStyle(
                                font_name=face.postscript_name,
                                font_size=element.font.size * scale,
                                bold=face.weight >= 700,
                                italic=face.italic,
                                foreground_color=element.color,
                                character_spacing=(element.character_spacing * scale),
                                word_spacing=(element.word_spacing * scale),
                                baseline_shift=(element.baseline_shift * scale),
                            )

                            style_id = register_text_style(style)

                            fragment = TextFragment(
                                id=element_id,
                                text=element.text,
                                bbox=transform.bbox(metrics.typographic_bbox),
                                style_id=style_id,
                                rotation=(element.rotation + page_spec.rotation) % 360,
                                bbox_kind="typographic",
                            )

                            page.text_fragments.append(fragment)

                            characters = tuple(
                                CharacterGeometry(
                                    text_offset=character.text_offset,
                                    bbox=transform.bbox(character.typographic_bbox),
                                    origin=transform.point(character.origin),
                                    bbox_kind="typographic",
                                )
                                for character in metrics.characters
                            )

                            glyphs = tuple(
                                GlyphGeometry(
                                    bbox=(
                                        transform.bbox(character.ink_bbox)
                                        if character.ink_bbox is not None
                                        else None
                                    ),
                                    glyph_id=None,
                                    origin=transform.point(character.origin),
                                    text_start=character.text_offset,
                                    text_end=character.text_offset + 1,
                                    bbox_kind=(
                                        "ink"
                                        if character.ink_bbox is not None
                                        else None
                                    ),
                                )
                                for character in metrics.characters
                            )

                            details = page.text_geometry_details

                            if details is None:
                                raise RuntimeError("Missing geometry registry")

                            details[element_id] = TextGeometryDetails(
                                fragment_id=element_id,
                                characters=characters,
                                glyphs=glyphs,
                            )

                        case LineSpec():

                            bbox = BoundingBox(
                                x0=min(
                                    element.start.x,
                                    element.end.x,
                                ),
                                y0=min(
                                    element.start.y,
                                    element.end.y,
                                ),
                                x1=max(
                                    element.start.x,
                                    element.end.x,
                                ),
                                y1=max(
                                    element.start.y,
                                    element.end.y,
                                ),
                            )

                            style_id = register_graphic_style(
                                GraphicStyle(
                                    stroke_color=element.color,
                                    stroke_width=(element.width * transform.scale),
                                    dash_pattern=tuple(
                                        value * transform.scale
                                        for value in element.dash_pattern
                                    ),
                                )
                            )

                            page.graphic_elements.append(
                                GraphicElement(
                                    id=element_id,
                                    kind="line",
                                    bbox=transform.bbox(bbox),
                                    style_id=style_id,
                                )
                            )

                        case RectangleSpec():

                            style_id = register_graphic_style(
                                GraphicStyle(
                                    fill_color=element.fill_color,
                                    stroke_color=element.stroke_color,
                                    stroke_width=(
                                        element.stroke_width * transform.scale
                                        if element.stroke_color is not None
                                        else None
                                    ),
                                    dash_pattern=tuple(
                                        value * transform.scale
                                        for value in element.dash_pattern
                                    ),
                                )
                            )

                            page.graphic_elements.append(
                                GraphicElement(
                                    id=element_id,
                                    kind="rectangle",
                                    bbox=transform.bbox(element.bbox),
                                    style_id=style_id,
                                )
                            )

                document.physical.pages.append(page)

        finally:
            calculator.close()

        return document
