from importlib.metadata import version
from pathlib import Path
from collections.abc import Iterator, Generator
from typing import cast, Literal
from math import atan2, degrees

from pdfminer.high_level import extract_pages
from pdfminer.layout import (
    LAParams,
    LTItem,
    LTPage,
    LTContainer,
    LTChar,
    LTLine,
    LTRect,
)
from pdfminer.pdfpage import PDFPage

from src.udm.geometry import (
    CharacterGeometry,
    PageGeometry,
)
from src.udm.physical import (
    PhysicalDocument,
    PhysicalPage,
    TextFragment,
    TextGeometryDetails,
    GraphicElement,
)
from src.udm.styles import (
    Color,
    TextStyle,
    GraphicStyle,
)

from ..base import (
    EngineName,
    EngineCapabilities,
    ExtractionIssue,
    ReconstructionOptions,
    ReconstructionResult,
)
from ..geometry import (
    make_bbox,
    normalize_rotation,
    pdf_bbox_to_udm,
    make_page_geometry,
)


class PDFMinerAdapter:

    @property
    def name(self) -> EngineName:
        return "pdfminer"

    @property
    def version(self) -> str:
        return version("pdfminer.six")

    @property
    def capabilities(self) -> EngineCapabilities:
        return EngineCapabilities(
            text="supported",
            page_geometry="supported",
            text_geometry="supported",
            character_geometry="partial",
            glyph_geometry="unsupported",
            font_name="supported",
            font_size="partial",
            font_weight="partial",
            font_style="partial",
            character_spacing="unsupported",
            word_spacing="unsupported",
            foreground_color="partial",
            background_color="unsupported",
            opacity="unsupported",
            lines="supported",
            rectangles="supported",
            selective_pages="supported",
        )

    def reconstruct(
        self,
        path: Path,
        *,
        options: ReconstructionOptions | None = None,
    ) -> ReconstructionResult:

        options = options or ReconstructionOptions()
        path = path.resolve(strict=True)

        document = PhysicalDocument()
        issues: list[ExtractionIssue] = []

        text_style_ids: dict[TextStyle, str] = {}
        graphic_style_ids: dict[GraphicStyle, str] = {}

        with path.open("rb") as source:

            page_metadata = [
                (
                    tuple(page.mediabox),
                    tuple(page.cropbox),
                    normalize_rotation(page.rotate),
                )
                for page in PDFPage.get_pages(source)
            ]

        page_count = len(page_metadata)

        page_numbers = (
            tuple(range(1, page_count + 1))
            if options.page_numbers is None
            else options.page_numbers
        )

        if any(
            type(number) is not int or number < 1 or number > page_count
            for number in page_numbers
        ):
            raise ValueError("Invalid page selection.")

        selected_pages = sorted(set(page_numbers))

        if not selected_pages:
            return ReconstructionResult(
                engine=self.name,
                engine_version=self.version,
                document=document,
                capabilities=self.capabilities,
                issues=issues,
            )

        layouts = extract_pages(
            str(path),
            page_numbers=[number - 1 for number in selected_pages],
            laparams=LAParams(
                all_texts=True,
                boxes_flow=None,
            ),
        )

        try:
            for page_number, layout in zip(
                selected_pages,
                layouts,
                strict=True,
            ):

                media, crop, raw_rotation = page_metadata[page_number - 1]
                rotation = cast(Literal[0, 90, 180, 270], raw_rotation)

                media_box = make_bbox(*media)
                crop_box = make_bbox(*crop)

                crop_display = pdf_bbox_to_udm(
                    crop_box,
                    media_box,
                    rotation,
                )

                page_geometry = make_page_geometry(
                    crop_box,
                    rotation,
                )

                page_id = f"physical.page_{page_number}"

                physical_page = PhysicalPage(
                    id=page_id,
                    page_number=page_number,
                    geometry=PageGeometry(
                        width=page_geometry.width,
                        height=page_geometry.height,
                        rotation=rotation,
                    ),
                    text_geometry_details=({} if options.deep else None),
                )

                for index, item in enumerate(
                    self._walk(layout),
                    start=1,
                ):

                    if not isinstance(
                        item,
                        (LTChar, LTLine, LTRect),
                    ):
                        continue

                    bbox = make_bbox(
                        item.x0 - crop_display.x0,
                        layout.height - item.y1 - crop_display.y0,
                        item.x1 - crop_display.x0,
                        layout.height - item.y0 - crop_display.y0,
                    )

                    if isinstance(item, LTChar):

                        text = item.get_text()

                        if not text:
                            continue

                        if text.startswith("(cid:"):
                            issues.append(
                                ExtractionIssue(
                                    code="unmapped_character",
                                    message=(
                                        "Character has no resolved "
                                        f"Unicode mapping: {text}"
                                    ),
                                    page_number=page_number,
                                )
                            )

                        style = self._text_style(item)

                        style_id = text_style_ids.get(style)

                        if style_id is None:
                            style_id = f"text_style_" f"{len(text_style_ids) + 1}"

                            text_style_ids[style] = style_id

                            document.styles.text_styles[style_id] = style

                        fragment_id = f"{page_id}.fragment_{index}"

                        rotation_angle = (
                            degrees(
                                atan2(
                                    -item.matrix[1],
                                    item.matrix[0],
                                )
                            )
                            % 360
                        )

                        physical_page.text_fragments.append(
                            TextFragment(
                                id=fragment_id,
                                text=text,
                                bbox=bbox,
                                style_id=style_id,
                                rotation=rotation_angle,
                                bbox_kind="typographic",
                            )
                        )

                        details = physical_page.text_geometry_details

                        if details is not None:

                            characters = (
                                (
                                    CharacterGeometry(
                                        text_offset=0,
                                        bbox=bbox,
                                    ),
                                )
                                if len(text) == 1
                                else None
                            )

                            details[fragment_id] = TextGeometryDetails(
                                fragment_id=fragment_id,
                                characters=characters,
                            )

                    else:

                        graphic_style = GraphicStyle(
                            fill_color=(
                                self._color(item.non_stroking_color)
                                if item.fill
                                else None
                            ),
                            stroke_color=(
                                self._color(item.stroking_color)
                                if item.stroke
                                else None
                            ),
                            stroke_width=(
                                float(item.linewidth) if item.stroke else None
                            ),
                        )

                        graphic_style_id = graphic_style_ids.get(graphic_style)

                        if graphic_style_id is None:

                            graphic_style_id = (
                                f"graphic_style_" f"{len(graphic_style_ids) + 1}"
                            )

                            graphic_style_ids[graphic_style] = graphic_style_id

                            document.styles.graphic_styles[graphic_style_id] = (
                                graphic_style
                            )

                        physical_page.graphic_elements.append(
                            GraphicElement(
                                id=(f"{page_id}.graphic_{index}"),
                                kind=(
                                    "line" if isinstance(item, LTLine) else "rectangle"
                                ),
                                bbox=bbox,
                                style_id=graphic_style_id,
                            )
                        )

                document.pages.append(physical_page)

        finally:
            cast(Generator[LTPage, None, None], layouts).close()

        return ReconstructionResult(
            engine=self.name,
            engine_version=self.version,
            document=document,
            capabilities=self.capabilities,
            issues=issues,
        )

    @classmethod
    def _walk(
        cls,
        item: LTItem,
    ) -> Iterator[LTItem]:

        if isinstance(item, LTContainer):

            for child in iter(cast(LTContainer[LTItem], item)):
                yield from cls._walk(child)

        else:
            yield item

    @classmethod
    def _text_style(
        cls,
        item: LTChar,
    ) -> TextStyle:

        font_name = item.fontname
        normalized_name = font_name.lower()

        bold = (
            True
            if any(
                marker in normalized_name
                for marker in (
                    "bold",
                    "black",
                    "heavy",
                    "demi",
                )
            )
            else None
        )

        italic = (
            True
            if any(
                marker in normalized_name
                for marker in (
                    "italic",
                    "oblique",
                )
            )
            else None
        )

        return TextStyle(
            font_name=font_name,
            font_size=float(item.size),
            bold=bold,
            italic=italic,
            foreground_color=cls._color(item.graphicstate.ncolor),
        )

    @staticmethod
    def _color(
        value: object,
    ) -> Color | None:

        if isinstance(value, (int, float)):

            gray = float(value)

            if 0 <= gray <= 1:
                return Color(gray, gray, gray)

        if isinstance(value, (tuple, list)):
            values = cast(tuple[object, ...] | list[object], value)

            if not all(isinstance(component, (int, float)) for component in values):
                return None

            components = tuple(
                float(component)
                for component in values
                if isinstance(component, (int, float))
            )

            if not all(0 <= component <= 1 for component in components):
                return None

            if len(components) == 1:

                gray = components[0]

                return Color(gray, gray, gray)

        return None
