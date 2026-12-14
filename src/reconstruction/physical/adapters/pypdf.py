from importlib.metadata import version
from pathlib import Path
from typing import cast, Literal
from math import hypot, atan2, degrees

from pypdf import PdfReader
from pypdf.generic import DictionaryObject

from src.udm.physical import (
    PhysicalDocument,
    PhysicalPage,
    TextFragment,
)
from src.udm.styles import TextStyle

from ..base import (
    EngineName,
    EngineCapabilities,
    ExtractionIssue,
    ReconstructionOptions,
    ReconstructionResult,
)
from ..geometry import (
    make_bbox,
    make_page_geometry,
    normalize_rotation,
    pdf_point_to_udm,
)


class PyPDFAdapter:

    @property
    def name(self) -> EngineName:
        return "pypdf"

    @property
    def version(self) -> str:
        return version("pypdf")

    @property
    def capabilities(self) -> EngineCapabilities:

        return EngineCapabilities(
            text="supported",
            page_geometry="supported",
            text_geometry="partial",
            character_geometry="unsupported",
            glyph_geometry="unsupported",
            font_name="partial",
            font_size="partial",
            font_weight="partial",
            font_style="partial",
            character_spacing="unsupported",
            word_spacing="unsupported",
            foreground_color="unsupported",
            background_color="unsupported",
            opacity="unsupported",
            lines="unsupported",
            rectangles="unsupported",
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

        style_ids: dict[TextStyle, str] = {}

        with path.open("rb") as source:

            reader = PdfReader(source)

            page_count = len(reader.pages)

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

                page = reader.pages[page_number - 1]

                rotation: Literal[0, 90, 180, 270] = normalize_rotation(page.rotation)

                user_unit = float(page.user_unit)

                crop_box = make_bbox(
                    float(page.cropbox.left),
                    float(page.cropbox.bottom),
                    float(page.cropbox.right),
                    float(page.cropbox.top),
                )

                scaled_crop_box = make_bbox(
                    crop_box.x0 * user_unit,
                    crop_box.y0 * user_unit,
                    crop_box.x1 * user_unit,
                    crop_box.y1 * user_unit,
                )

                page_id = f"physical.page_{page_number}"

                physical_page = PhysicalPage(
                    id=page_id,
                    page_number=page_number,
                    geometry=make_page_geometry(
                        scaled_crop_box,
                        rotation,
                    ),
                )

                fragment_index = 0

                def visitor_text(
                    text: str,
                    cm: list[float],
                    tm: list[float],
                    font_dict: DictionaryObject | None,
                    font_size: float,
                ) -> None:

                    nonlocal fragment_index

                    if not text:
                        return

                    fragment_index += 1

                    fragment_id = f"{page_id}.fragment_{fragment_index}"

                    matrix = self._multiply_matrices(
                        tm,
                        cm,
                    )

                    origin = pdf_point_to_udm(
                        matrix[4] * user_unit,
                        matrix[5] * user_unit,
                        scaled_crop_box,
                        rotation,
                    )

                    effective_font_size = (
                        abs(font_size) * hypot(matrix[2], matrix[3]) * user_unit
                    )

                    style = self._text_style(
                        font_dict,
                        effective_font_size,
                    )

                    style_id = style_ids.get(style)

                    if style_id is None:

                        style_id = f"text_style_{len(style_ids) + 1}"

                        style_ids[style] = style_id

                        document.styles.text_styles[style_id] = style

                    text_rotation = (
                        rotation
                        - degrees(
                            atan2(
                                matrix[1],
                                matrix[0],
                            )
                        )
                    ) % 360

                    # Only the reported text origin is known.
                    # This is not a measured text bounding box.

                    bbox = make_bbox(
                        origin.x,
                        origin.y,
                        origin.x,
                        origin.y,
                    )

                    physical_page.text_fragments.append(
                        TextFragment(
                            id=fragment_id,
                            text=text,
                            bbox=bbox,
                            style_id=style_id,
                            rotation=text_rotation,
                        )
                    )

                    issues.append(
                        ExtractionIssue(
                            code="text_bbox_unavailable",
                            message=(
                                "Only the reported text origin "
                                "is available. The bounding box "
                                "has zero width and height."
                            ),
                            page_number=page_number,
                            element_id=fragment_id,
                            property_name="bbox",
                        )
                    )

                page.extract_text(
                    extraction_mode="plain",
                    visitor_text=visitor_text,
                )

                document.pages.append(physical_page)

        return ReconstructionResult(
            engine=self.name,
            engine_version=self.version,
            document=document,
            capabilities=self.capabilities,
            issues=issues,
        )

    @staticmethod
    def _multiply_matrices(
        left: list[float],
        right: list[float],
    ) -> tuple[
        float,
        float,
        float,
        float,
        float,
        float,
    ]:

        a, b, c, d, e, f = left

        g, h, i, j, k, l = right

        return (
            a * g + b * i,
            a * h + b * j,
            c * g + d * i,
            c * h + d * j,
            e * g + f * i + k,
            e * h + f * j + l,
        )

    @staticmethod
    def _text_style(
        font_dict: DictionaryObject | None,
        font_size: float,
    ) -> TextStyle:

        font_name: str | None = None

        if font_dict is not None:

            raw_name = cast(
                object,
                font_dict.get("/BaseFont"),
            )

            if isinstance(raw_name, str):

                font_name = raw_name.removeprefix("/")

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
            font_size=(font_size if font_size > 0 else None),
            bold=bold,
            italic=italic,
        )
