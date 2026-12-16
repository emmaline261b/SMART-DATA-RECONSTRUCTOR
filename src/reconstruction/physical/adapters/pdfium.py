import ctypes
from collections.abc import Callable, Iterator
from importlib.metadata import version
from pathlib import Path
from typing import Any, cast

import pypdfium2 as pdfium  # pyright: ignore[reportMissingTypeStubs]
import pypdfium2.raw as raw  # pyright: ignore[reportMissingTypeStubs]

from src.udm.physical import PhysicalDocument
from src.udm.styles import TextStyle

from ..assembly import PageAssembler, RawChar, RawGraphic, rgb_to_hex, style_from_font
from ..base import (
    EngineCapabilities,
    EngineName,
    ExtractionIssue,
    ReconstructionOptions,
    ReconstructionResult,
    select_pages,
)
from ..geometry import make_bbox, make_page_geometry, normalize_rotation, pdf_bbox_to_udm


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
            text_geometry="supported",  # loose (typographic) boxes
            font_size="supported",
            font_weight="supported",  # FPDFText_GetFontWeight
            font_style="supported",
            text_color="supported",
            vector_graphics="supported",
            tagged_structure="unsupported",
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

        pdf = pdfium.PdfDocument(str(path.resolve(strict=True)))

        try:
            for page_number in select_pages(len(pdf), options):
                page = pdf[page_number - 1]

                try:
                    crop = make_bbox(*cast(tuple[float, float, float, float], page.get_bbox()))
                    rotation = normalize_rotation(page.get_rotation())
                    assembler = PageAssembler(
                        page_number,
                        make_page_geometry(crop, rotation),
                        document.styles,
                    )

                    text_page = page.get_textpage()
                    try:
                        for index in range(text_page.count_chars()):
                            codepoint = raw.FPDFText_GetUnicode(text_page.raw, index)

                            if raw.FPDFText_IsGenerated(text_page.raw, index) == 1:
                                continue

                            if not (0 < codepoint <= 0x10FFFF) or 0xD800 <= codepoint <= 0xDFFF:
                                issues.append(ExtractionIssue("invalid_unicode", f"char {index}", page_number=page_number))
                                continue

                            rect = raw.FS_RECTF()
                            if raw.FPDFText_GetLooseCharBox(text_page.raw, index, ctypes.byref(rect)):
                                native = make_bbox(rect.left, rect.bottom, rect.right, rect.top)
                            else:
                                get_charbox = cast(
                                    Callable[[int], tuple[float, float, float, float]],
                                    text_page.get_charbox,  # pyright: ignore[reportUnknownMemberType]
                                )
                                native = make_bbox(*get_charbox(index))
                            box = pdf_bbox_to_udm(native, crop, rotation)

                            assembler.add_char(
                                RawChar(
                                    text=chr(codepoint),
                                    x0=box.x0, y0=box.y0, x1=box.x1, y1=box.y1,
                                    style=self._style(text_page, index),
                                )
                            )
                    finally:
                        text_page.close()

                    # pypdfium2 ships no type stubs: page objects are handled as Any.
                    get_objects = cast(
                        Callable[..., Iterator[Any]],
                        page.get_objects,  # pyright: ignore[reportUnknownMemberType]
                    )
                    for obj in get_objects(filter=[raw.FPDF_PAGEOBJ_PATH, raw.FPDF_PAGEOBJ_IMAGE]):
                        bounds = cast(tuple[float, float, float, float], obj.get_bounds())
                        box = pdf_bbox_to_udm(make_bbox(*bounds), crop, rotation)

                        if obj.type == raw.FPDF_PAGEOBJ_IMAGE:
                            assembler.add_graphic(RawGraphic(box.x0, box.y0, box.x1, box.y1, kind="image"))
                            continue

                        fill_mode = ctypes.c_int()
                        stroke = ctypes.c_int()
                        raw.FPDFPath_GetDrawMode(obj.raw, ctypes.byref(fill_mode), ctypes.byref(stroke))

                        assembler.add_graphic(
                            RawGraphic(
                                box.x0, box.y0, box.x1, box.y1,
                                filled=fill_mode.value != 0,
                                stroked=bool(stroke.value),
                            )
                        )

                    document.pages.append(assembler.build())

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
    def _style(text_page: pdfium.PdfTextPage, index: int) -> TextStyle:
        font_size = raw.FPDFText_GetFontSize(text_page.raw, index)

        flags = ctypes.c_int()
        font_name: str | None = None
        italic: bool | None = None

        size = raw.FPDFText_GetFontInfo(text_page.raw, index, None, 0, ctypes.byref(flags))
        if size > 0:
            buffer = ctypes.create_string_buffer(size)
            if raw.FPDFText_GetFontInfo(text_page.raw, index, buffer, size, ctypes.byref(flags)) > 0:
                font_name = buffer.value.decode("utf-8", errors="replace")
                italic = bool(flags.value & 64) or None

        weight = raw.FPDFText_GetFontWeight(text_page.raw, index)
        bold = True if weight >= 600 else None  # else: infer from name

        r, g, b, a = (ctypes.c_uint() for _ in range(4))
        color = None
        if raw.FPDFText_GetFillColor(text_page.raw, index, ctypes.byref(r), ctypes.byref(g), ctypes.byref(b), ctypes.byref(a)):
            color = rgb_to_hex(r.value / 255, g.value / 255, b.value / 255)

        return style_from_font(font_name, float(font_size), bold=bold, italic=italic, color=color)
