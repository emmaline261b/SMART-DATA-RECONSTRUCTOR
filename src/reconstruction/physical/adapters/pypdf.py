from importlib.metadata import version
from math import hypot
from pathlib import Path
from typing import Any, cast

from pypdf import PdfReader
from pypdf.generic import DictionaryObject

from src.udm.physical import PhysicalDocument

from ..assembly import PageAssembler, RawChar, RawGraphic, style_from_font
from ..base import (
    EngineCapabilities,
    EngineName,
    ExtractionIssue,
    ReconstructionOptions,
    ReconstructionResult,
    select_pages,
)
from ..geometry import PageRotation, make_bbox, make_page_geometry, normalize_rotation, pdf_point_to_udm

type Matrix = tuple[float, float, float, float, float, float]

# pypdf does not expose glyph widths through its text visitor, so the
# width of a text chunk is estimated from an average glyph advance.
_AVERAGE_ADVANCE = 0.5


def _multiply(left: list[float] | Matrix, right: list[float] | Matrix) -> Matrix:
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
            text_geometry="partial",  # origin only, width estimated
            font_size="supported",
            font_weight="partial",
            font_style="partial",
            text_color="unsupported",
            vector_graphics="partial",  # 're' and 'm'/'l' operators only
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

        reader = PdfReader(str(path.resolve(strict=True)))

        for page_number in select_pages(len(reader.pages), options):
            page = reader.pages[page_number - 1]
            rotation: PageRotation = normalize_rotation(page.rotation)
            crop = make_bbox(
                float(page.cropbox.left),
                float(page.cropbox.bottom),
                float(page.cropbox.right),
                float(page.cropbox.top),
            )
            assembler = PageAssembler(page_number, make_page_geometry(crop, rotation), document.styles)

            def to_page(x: float, y: float) -> tuple[float, float]:
                point = pdf_point_to_udm(x, y, crop, rotation)
                return point.x, point.y

            def visitor_text(
                text: str,
                cm: list[float],
                tm: list[float],
                font_dict: DictionaryObject | None,
                font_size: float,
            ) -> None:
                if not text.strip():
                    return

                matrix = _multiply(tm, cm)
                size = abs(font_size) * hypot(matrix[2], matrix[3])
                if size <= 0:
                    return

                font_name = None
                if font_dict is not None:
                    base_font = cast(object, font_dict.get("/BaseFont"))
                    if isinstance(base_font, str):
                        font_name = base_font.removeprefix("/")

                style = style_from_font(font_name, size)

                for line_index, line in enumerate(text.split("\n")):
                    if not line.strip():
                        continue
                    x, baseline = to_page(matrix[4], matrix[5])
                    baseline += line_index * size * 1.2
                    assembler.add_char(
                        RawChar(
                            text=line,
                            x0=x,
                            y0=baseline - size * 0.8,
                            x1=x + len(line) * size * _AVERAGE_ADVANCE,
                            y1=baseline + size * 0.2,
                            style=style,
                        )
                    )

            current: list[float] = []

            def visitor_operand_before(operator: Any, operands: Any, cm: list[float], tm: list[float]) -> None:
                nonlocal current
                op = operator.decode() if isinstance(operator, bytes) else str(operator)

                try:
                    values = [float(v) for v in operands]
                except (TypeError, ValueError):
                    return

                if op == "re" and len(values) == 4:
                    x, y, w, h = values
                    corners = [to_page(*_multiply([1, 0, 0, 1, px, py], cm)[4:]) for px, py in ((x, y), (x + w, y + h))]
                    (ax, ay), (bx, by) = corners
                    assembler.add_graphic(RawGraphic(ax, ay, bx, by))

                elif op == "m" and len(values) == 2:
                    current = values

                elif op == "l" and len(values) == 2 and current:
                    start = to_page(*_multiply([1, 0, 0, 1, current[0], current[1]], cm)[4:])
                    end = to_page(*_multiply([1, 0, 0, 1, values[0], values[1]], cm)[4:])
                    assembler.add_graphic(RawGraphic(start[0], start[1], end[0], end[1], kind="line"))
                    current = values

            page.extract_text(
                extraction_mode="plain",
                visitor_text=visitor_text,
                visitor_operand_before=visitor_operand_before,
            )

            document.pages.append(assembler.build())

        issues.append(
            ExtractionIssue(
                "estimated_text_width",
                "pypdf exposes only the text origin; run widths are estimated.",
                severity="info",
            )
        )

        return ReconstructionResult(
            engine=self.name,
            engine_version=self.version,
            document=document,
            capabilities=self.capabilities,
            issues=issues,
        )
