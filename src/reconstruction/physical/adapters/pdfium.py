from importlib.metadata import version
from pathlib import Path
import ctypes
from typing import cast, Callable

import pypdfium2 as pdfium  # pyright: ignore[reportMissingTypeStubs]
import pypdfium2.raw as raw  # pyright: ignore[reportMissingTypeStubs]

from src.udm.geometry import CharacterGeometry
from src.udm.physical import (
    PhysicalDocument,
    PhysicalPage,
    TextFragment,
    TextGeometryDetails,
)
from src.udm.styles import Color, TextStyle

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
    pdf_bbox_to_udm,
)


class PDFiumAdapter:

    @property
    def name(self) -> EngineName:
        return "pypdfium2"

    @property
    def version(self) -> str:
        return version("pypdfium2")

    @property
    def capabilities(self) -> EngineCapabilities:
        return EngineCapabilities(
            text="supported",
            page_geometry="supported",
            text_geometry="supported",
            character_geometry="supported",
            glyph_geometry="unsupported",
            font_name="supported",
            font_size="supported",
            font_weight="partial",
            font_style="partial",
            character_spacing="unsupported",
            word_spacing="unsupported",
            foreground_color="supported",
            background_color="unsupported",
            opacity="supported",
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

        document = PhysicalDocument()
        issues: list[ExtractionIssue] = []

        style_ids: dict[TextStyle, str] = {}

        pdf = pdfium.PdfDocument(str(path.resolve(strict=True)))

        try:
            page_numbers = (
                tuple(range(1, len(pdf) + 1))
                if options.page_numbers is None
                else options.page_numbers
            )

            if any(
                type(number) is not int or number < 1 or number > len(pdf)
                for number in page_numbers
            ):
                raise ValueError("Invalid page selection.")

            for page_number in sorted(set(page_numbers)):

                page = pdf[page_number - 1]

                try:
                    crop_box = make_bbox(*cast(tuple[float, float, float, float], page.get_bbox()))

                    rotation = normalize_rotation(page.get_rotation())

                    page_id = f"physical.page_{page_number}"

                    physical_page = PhysicalPage(
                        id=page_id,
                        page_number=page_number,
                        geometry=make_page_geometry(
                            crop_box,
                            rotation,
                        ),
                        text_geometry_details=({} if options.deep else None),
                    )

                    text_page = page.get_textpage()

                    try:
                        for index in range(text_page.count_chars()):

                            codepoint = raw.FPDFText_GetUnicode(
                                text_page.raw,
                                index,
                            )

                            if not (0 < codepoint <= 0x10FFFF) or (
                                0xD800 <= codepoint <= 0xDFFF
                            ):
                                issues.append(
                                    ExtractionIssue(
                                        code="invalid_unicode",
                                        message=(
                                            f"Invalid Unicode at " f"character {index}."
                                        ),
                                        page_number=page_number,
                                    )
                                )
                                continue

                            text = chr(codepoint)

                            if (
                                raw.FPDFText_IsGenerated(
                                    text_page.raw,
                                    index,
                                )
                                == 1
                            ):
                                continue

                            if text in ("\r", "\n"):
                                continue

                            try:
                                bbox = pdf_bbox_to_udm(
                                    make_bbox(*cast(Callable[[int], tuple[float, float, float, float]], text_page.get_charbox)(index)),
                                    crop_box,
                                    rotation,
                                )

                            except Exception as exc:
                                issues.append(
                                    ExtractionIssue(
                                        code="character_geometry_error",
                                        message=str(exc),
                                        page_number=page_number,
                                    )
                                )
                                continue

                            style = self._extract_style(
                                text_page,
                                index,
                            )

                            style_id = style_ids.get(style)

                            if style_id is None:
                                style_id = f"text_style_{len(style_ids) + 1}"

                                style_ids[style] = style_id

                                document.styles.text_styles[style_id] = style

                            fragment_id = f"{page_id}.fragment_{index + 1}"

                            fragment = TextFragment(
                                id=fragment_id,
                                text=text,
                                bbox=bbox,
                                style_id=style_id,
                            )

                            physical_page.text_fragments.append(fragment)

                            details = physical_page.text_geometry_details

                            if details is not None:
                                details[fragment_id] = TextGeometryDetails(
                                    fragment_id=fragment_id,
                                    characters=(
                                        CharacterGeometry(
                                            text_offset=0,
                                            bbox=bbox,
                                        ),
                                    ),
                                )

                    finally:
                        text_page.close()

                    document.pages.append(physical_page)

                finally:
                    page.close()

        finally:
            pdf.close()

        return ReconstructionResult(
            engine=self.name,
            engine_version=self.version,
            document=document,
            capabilities=self.capabilities,
            issues=issues,
        )

    @staticmethod
    def _extract_style(
        text_page: pdfium.PdfTextPage,
        index: int,
    ) -> TextStyle:

        font_size = raw.FPDFText_GetFontSize(
            text_page.raw,
            index,
        )

        flags = ctypes.c_int()

        buffer_size = raw.FPDFText_GetFontInfo(
            text_page.raw,
            index,
            None,
            0,
            ctypes.byref(flags),
        )

        font_name: str | None = None
        italic: bool | None = None

        if buffer_size > 0:

            buffer = ctypes.create_string_buffer(buffer_size)

            result = raw.FPDFText_GetFontInfo(
                text_page.raw,
                index,
                buffer,
                buffer_size,
                ctypes.byref(flags),
            )

            if result > 0:
                font_name = buffer.value.decode(
                    "utf-8",
                    errors="replace",
                )

                italic = bool(flags.value & 64)

        weight = raw.FPDFText_GetFontWeight(
            text_page.raw,
            index,
        )

        bold = weight >= 700 if weight > 0 else None

        red = ctypes.c_uint()
        green = ctypes.c_uint()
        blue = ctypes.c_uint()
        alpha = ctypes.c_uint()

        color_result = raw.FPDFText_GetFillColor(
            text_page.raw,
            index,
            ctypes.byref(red),
            ctypes.byref(green),
            ctypes.byref(blue),
            ctypes.byref(alpha),
        )

        foreground_color = (
            Color(
                red=red.value / 255,
                green=green.value / 255,
                blue=blue.value / 255,
                opacity=alpha.value / 255,
            )
            if color_result
            else None
        )

        return TextStyle(
            font_name=font_name,
            font_size=(float(font_size) if font_size > 0 else None),
            bold=bold,
            italic=italic,
            foreground_color=foreground_color,
        )
