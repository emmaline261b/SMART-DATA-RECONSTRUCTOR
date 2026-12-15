from importlib.metadata import version
from pathlib import Path
from math import atan2, degrees
from typing import cast, Literal

import pdfplumber

from src.udm.geometry import CharacterGeometry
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
    make_page_geometry,
)


class PDFPlumberAdapter:

    @property
    def name(self) -> EngineName:
        return "pdfplumber"

    @property
    def version(self) -> str:
        return version("pdfplumber")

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

        with pdfplumber.open(str(path)) as pdf:

            page_count = len(pdf.pages)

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

            for page_number in sorted(set(page_numbers)):

                page = pdf.pages[page_number - 1]

                try:
                    rotation = normalize_rotation(page.rotation)

                    crop_box = make_bbox(*page.cropbox)

                    # pdfplumber already applies page rotation.
                    # Its CropBox uses displayed coordinates.
                    page_geometry = make_page_geometry(
                        crop_box,
                        0,
                    )

                    page_id = f"physical.page_{page_number}"

                    physical_page = PhysicalPage(
                        id=page_id,
                        page_number=page_number,
                        geometry=type(page_geometry)(
                            width=page_geometry.width,
                            height=page_geometry.height,
                            rotation=rotation,
                        ),
                        text_geometry_details=({} if options.deep else None),
                    )

                    for index, raw_char in enumerate(
                        page.chars,
                        start=1,
                    ):

                        char = cast(
                            dict[str, object],
                            raw_char,
                        )

                        text = char.get("text")

                        if not isinstance(text, str) or not text:
                            continue

                        if text.startswith("(cid:"):
                            issues.append(
                                ExtractionIssue(
                                    code="unmapped_character",
                                    message=(f"Unresolved Unicode: {text}"),
                                    page_number=page_number,
                                )
                            )

                        bbox = make_bbox(
                            self._number(char["x0"]) - crop_box.x0,
                            self._number(char["top"]) - crop_box.y0,
                            self._number(char["x1"]) - crop_box.x0,
                            self._number(char["bottom"]) - crop_box.y0,
                        )

                        style = self._text_style(char)

                        style_id = text_style_ids.get(style)

                        if style_id is None:

                            style_id = f"text_style_" f"{len(text_style_ids) + 1}"

                            text_style_ids[style] = style_id

                            document.styles.text_styles[style_id] = style

                        fragment_id = f"{page_id}.fragment_{index}"

                        physical_page.text_fragments.append(
                            TextFragment(
                                id=fragment_id,
                                text=text,
                                bbox=bbox,
                                style_id=style_id,
                                rotation=self._rotation(char.get("matrix")),
                                bbox_kind="typographic",
                            )
                        )

                        details = physical_page.text_geometry_details

                        if details is not None:

                            details[fragment_id] = TextGeometryDetails(
                                fragment_id=fragment_id,
                                characters=(
                                    (
                                        CharacterGeometry(
                                            text_offset=0,
                                            bbox=bbox,
                                        ),
                                    )
                                    if len(text) == 1
                                    else None
                                ),
                            )

                    graphic_groups: tuple[
                        tuple[
                            Literal["line", "rectangle"],
                            list[dict[str, object]],
                        ],
                        ...,
                    ] = (
                        (
                            "line",
                            cast(
                                list[dict[str, object]],
                                page.lines,
                            ),
                        ),
                        (
                            "rectangle",
                            cast(
                                list[dict[str, object]],
                                page.rects,
                            ),
                        ),
                    )

                    graphic_index = 0

                    for kind, objects in graphic_groups:

                        for obj in objects:

                            graphic_index += 1

                            bbox = make_bbox(
                                self._number(obj["x0"]) - crop_box.x0,
                                self._number(obj["top"]) - crop_box.y0,
                                self._number(obj["x1"]) - crop_box.x0,
                                self._number(obj["bottom"]) - crop_box.y0,
                            )

                            style = GraphicStyle(
                                fill_color=(
                                    self._color(obj.get("non_stroking_color"))
                                    if obj.get("fill") is True
                                    else None
                                ),
                                stroke_color=(
                                    self._color(obj.get("stroking_color"))
                                    if obj.get("stroke") is True
                                    else None
                                ),
                                stroke_width=(
                                    self._optional_number(obj.get("linewidth"))
                                    if obj.get("stroke") is True
                                    else None
                                ),
                            )

                            style_id = graphic_style_ids.get(style)

                            if style_id is None:

                                style_id = (
                                    f"graphic_style_" f"{len(graphic_style_ids) + 1}"
                                )

                                graphic_style_ids[style] = style_id

                                document.styles.graphic_styles[style_id] = style

                            physical_page.graphic_elements.append(
                                GraphicElement(
                                    id=(f"{page_id}.graphic_" f"{graphic_index}"),
                                    kind=kind,
                                    bbox=bbox,
                                    style_id=style_id,
                                )
                            )

                    document.pages.append(physical_page)

                finally:
                    page.close()

        return ReconstructionResult(
            engine=self.name,
            engine_version=self.version,
            document=document,
            capabilities=self.capabilities,
            issues=issues,
        )

    @classmethod
    def _text_style(
        cls,
        char: dict[str, object],
    ) -> TextStyle:

        raw_name = char.get("fontname")

        font_name = raw_name if isinstance(raw_name, str) else None

        normalized_name = font_name.lower() if font_name is not None else ""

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
            font_size=cls._optional_number(char.get("size")),
            bold=bold,
            italic=italic,
            foreground_color=cls._color(
                char.get("non_stroking_color"),
                char.get("ncs"),
            ),
        )

    @classmethod
    def _rotation(
        cls,
        value: object,
    ) -> float | None:

        if not isinstance(value, (tuple, list)):
            return None

        components = cast(
            tuple[object, ...] | list[object],
            value,
        )

        if len(components) != 6:
            return None

        a = cls._optional_number(components[0])
        b = cls._optional_number(components[1])

        if a is None or b is None:
            return None

        if a == 0 and b == 0:
            return None

        return degrees(atan2(-b, a)) % 360

    @staticmethod
    def _number(value: object) -> float:

        if isinstance(value, (int, float)):
            return float(value)

        raise TypeError(f"Expected numeric value, got {type(value).__name__}.")

    @staticmethod
    def _optional_number(
        value: object,
    ) -> float | None:

        if isinstance(value, (int, float)):
            return float(value)

        return None

    @classmethod
    def _color(
        cls,
        value: object,
        color_space: object = None,
    ) -> Color | None:

        if isinstance(value, (int, float)):
            components = (float(value),)

        elif isinstance(value, (tuple, list)):

            values = cast(
                tuple[object, ...] | list[object],
                value,
            )

            if not all(isinstance(component, (int, float)) for component in values):
                return None

            components = tuple(cls._number(component) for component in values)

        else:
            return None

        if not all(0 <= component <= 1 for component in components):
            return None

        if len(components) == 1:

            gray = components[0]

            return Color(gray, gray, gray)

        if len(components) == 3 and color_space == "DeviceRGB":
            return Color(
                components[0],
                components[1],
                components[2],
            )

        return None
