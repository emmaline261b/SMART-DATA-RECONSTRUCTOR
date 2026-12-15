from __future__ import annotations

from pathlib import Path
from collections.abc import Callable
from typing import cast

import pikepdf

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from src.udm.geometry import BoundingBox
from src.udm.styles import Color

from .font_registry import FontRegistry
from .specification import (
    DocumentSpec,
    LineSpec,
    PageSpec,
    RectangleSpec,
    TextSpec,
)


def get_media_box(page: PageSpec) -> BoundingBox:
    return page.media_box or BoundingBox(
        0.0,
        0.0,
        page.width,
        page.height,
    )


class PDFRenderer:

    def __init__(self, registry: FontRegistry) -> None:
        self._registry = registry
        self._registered_fonts: dict[str, str] = {}

    def _register_font(self, face_id: str) -> str:
        registered = self._registered_fonts.get(face_id)

        if registered is not None:
            return registered

        face = self._registry.get(face_id)

        if not face.renderer_compatible:
            raise ValueError(f"Incompatible font: {face_id}")

        if not face.embedding_technically_supported:
            raise ValueError(f"Font embedding restricted: {face_id}")

        font_name = (
            f"SDR_{face.postscript_name}_"
            f"{face.sha256[:16]}_"
            f"{face.subfont_index or 0}"
        )

        font = TTFont(
            font_name,
            str(face.file_path),
            subfontIndex=face.subfont_index or 0,
        )

        register_font = cast(
            Callable[[TTFont], None],
            pdfmetrics.registerFont,  # pyright: ignore[reportUnknownMemberType]
        )

        register_font(font)

        self._registered_fonts[face_id] = font_name

        return font_name

    @staticmethod
    def _set_fill_color(
        canvas: Canvas,
        color: Color,
    ) -> None:
        canvas.setFillColorRGB(
            color.red,
            color.green,
            color.blue,
        )
        canvas.setFillAlpha(color.opacity)

    @staticmethod
    def _set_stroke_color(
        canvas: Canvas,
        color: Color,
    ) -> None:
        canvas.setStrokeColorRGB(
            color.red,
            color.green,
            color.blue,
        )
        canvas.setStrokeAlpha(color.opacity)

    def _draw_text(
        self,
        canvas: Canvas,
        spec: TextSpec,
        page_height: float,
    ) -> None:

        if not spec.text:
            raise ValueError("Text cannot be empty")

        if "\n" in spec.text or "\r" in spec.text:
            raise ValueError("Single-line text required")

        if spec.font.size <= 0:
            raise ValueError("Invalid font size")

        font_name = self._register_font(spec.font.face_id)

        canvas.saveState()

        try:
            self._set_fill_color(canvas, spec.color)

            canvas.translate(
                spec.origin.x,
                page_height - spec.origin.y,
            )

            canvas.rotate(-spec.rotation)

            text = canvas.beginText()

            text.setTextOrigin(
                0.0,
                spec.baseline_shift,
            )

            text.setFont(
                font_name,
                spec.font.size,
            )

            text.setCharSpace(spec.character_spacing)

            # Explicit word positioning avoids dependence
            # on the encoded PDF character used for space.
            text.setWordSpace(0.0)

            if spec.word_spacing == 0.0:
                text.textOut(spec.text)

            else:
                cursor = 0.0

                for character in spec.text:
                    text.setTextOrigin(
                        cursor,
                        spec.baseline_shift,
                    )

                    text.textOut(character)

                    cursor += pdfmetrics.stringWidth(
                        character,
                        font_name,
                        spec.font.size,
                    )

                    cursor += spec.character_spacing

                    if character == " ":
                        cursor += spec.word_spacing

            canvas.drawText(text)

        finally:
            canvas.restoreState()

    def _draw_line(
        self,
        canvas: Canvas,
        spec: LineSpec,
        page_height: float,
    ) -> None:

        canvas.saveState()

        try:
            self._set_stroke_color(
                canvas,
                spec.color,
            )

            canvas.setLineWidth(spec.width)
            canvas.setDash(list(spec.dash_pattern))

            canvas.line(
                spec.start.x,
                page_height - spec.start.y,
                spec.end.x,
                page_height - spec.end.y,
            )

        finally:
            canvas.restoreState()

    def _draw_rectangle(
        self,
        canvas: Canvas,
        spec: RectangleSpec,
        page_height: float,
    ) -> None:

        canvas.saveState()

        try:
            if spec.fill_color is not None:
                self._set_fill_color(
                    canvas,
                    spec.fill_color,
                )

            if spec.stroke_color is not None:
                self._set_stroke_color(
                    canvas,
                    spec.stroke_color,
                )

                canvas.setLineWidth(spec.stroke_width)

                canvas.setDash(list(spec.dash_pattern))

            canvas.rect(
                spec.bbox.x0,
                page_height - spec.bbox.y1,
                spec.bbox.width,
                spec.bbox.height,
                stroke=int(spec.stroke_color is not None),
                fill=int(spec.fill_color is not None),
            )

        finally:
            canvas.restoreState()

    def _draw_page(
        self,
        canvas: Canvas,
        page: PageSpec,
    ) -> None:

        media_box = get_media_box(page)

        canvas.setPageSize((media_box.width, media_box.height))

        for element in page.elements:

            match element:

                case TextSpec():
                    self._draw_text(
                        canvas,
                        element,
                        media_box.height,
                    )

                case LineSpec():
                    self._draw_line(
                        canvas,
                        element,
                        media_box.height,
                    )

                case RectangleSpec():
                    self._draw_rectangle(
                        canvas,
                        element,
                        media_box.height,
                    )

        canvas.showPage()

    @staticmethod
    def _apply_page_geometry(
        source: Path,
        destination: Path,
        spec: DocumentSpec,
    ) -> None:

        with pikepdf.open(source) as pdf:

            for pdf_page, page_spec in zip(
                pdf.pages,
                spec.pages,
                strict=True,
            ):

                media = get_media_box(page_spec)
                crop = page_spec.crop_box or media

                if media.x0 != 0 or media.y0 != 0:
                    pdf_page.contents_add(
                        (f"q 1 0 0 1 " f"{media.x0} {media.y0} cm\n").encode("ascii"),
                        prepend=True,
                    )

                    pdf_page.contents_add(b"\nQ\n")

                pdf_page.obj["/MediaBox"] = pikepdf.Array(
                    [media.x0, media.y0, media.x1, media.y1]
                )

                pdf_page.obj["/CropBox"] = pikepdf.Array(
                    [crop.x0, crop.y0, crop.x1, crop.y1]
                )

                pdf_page.obj["/Rotate"] = page_spec.rotation
                pdf_page.obj["/UserUnit"] = page_spec.user_unit

            pdf.save(
                destination,
                deterministic_id=True,
                min_version="1.6",
            )

    def render(
        self,
        spec: DocumentSpec,
        destination: Path,
    ) -> Path:

        if not spec.pages:
            raise ValueError("Document has no pages")

        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        temporary = destination.with_suffix(".rendering.pdf")

        try:
            canvas = Canvas(
                str(temporary),
                invariant=1,
                pageCompression=1,
            )

            canvas.setTitle(spec.title)
            canvas.setAuthor("SDR Benchmark Generator")
            canvas.setSubject(spec.description)

            for page in spec.pages:
                self._draw_page(canvas, page)

            canvas.save()

            self._apply_page_geometry(
                temporary,
                destination,
                spec,
            )

        finally:
            temporary.unlink(missing_ok=True)

        return destination
