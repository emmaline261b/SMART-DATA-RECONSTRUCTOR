from importlib.metadata import version
from math import atan2, degrees
from pathlib import Path
from typing import cast

import pdfplumber

from src.udm.physical import PhysicalDocument

from ..assembly import PageAssembler, RawChar, RawGraphic, color_from_components, style_from_font
from ..base import (
    EngineCapabilities,
    EngineName,
    ExtractionIssue,
    ReconstructionOptions,
    ReconstructionResult,
    select_pages,
)
from ..geometry import make_bbox, make_page_geometry, normalize_rotation


def _num(value: object, default: float = 0.0) -> float:
    return float(value) if isinstance(value, (int, float)) else default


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
            text_geometry="supported",
            font_size="supported",
            font_weight="partial",  # inferred from font name
            font_style="partial",
            text_color="supported",
            vector_graphics="supported",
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

        with pdfplumber.open(str(path.resolve(strict=True))) as pdf:

            for page_number in select_pages(len(pdf.pages), options):
                page = pdf.pages[page_number - 1]

                try:
                    crop = make_bbox(*page.cropbox)
                    geometry = make_page_geometry(crop, 0)  # already rotated
                    assembler = PageAssembler(
                        page_number,
                        type(geometry)(geometry.width, geometry.height, normalize_rotation(page.rotation)),
                        document.styles,
                    )

                    for raw in page.chars:
                        char = cast(dict[str, object], raw)
                        text = char.get("text")
                        if not isinstance(text, str):
                            continue

                        if text.startswith("(cid:"):
                            issues.append(ExtractionIssue("unmapped_character", text, page_number=page_number))

                        # Text matrix (a, b, c, d, e, f) in displayed orientation;
                        # the direction of the baseline is atan2(b, a).
                        matrix = cast(tuple[float, ...] | None, char.get("matrix"))
                        rotation = 0.0
                        if matrix is not None and len(matrix) >= 2:
                            rotation = degrees(atan2(float(matrix[1]), float(matrix[0])))

                        assembler.add_char(
                            RawChar(
                                text=text,
                                x0=_num(char["x0"]) - crop.x0,
                                y0=_num(char["top"]) - crop.y0,
                                x1=_num(char["x1"]) - crop.x0,
                                y1=_num(char["bottom"]) - crop.y0,
                                style=style_from_font(
                                    cast(str | None, char.get("fontname")),
                                    _num(char.get("size"), -1),
                                    color=color_from_components(char.get("non_stroking_color")),
                                ),
                                rotation=rotation,
                            )
                        )

                    for kind, objects in (("line", page.lines), ("rectangle", page.rects)):
                        for raw in objects:
                            obj = cast(dict[str, object], raw)
                            assembler.add_graphic(
                                RawGraphic(
                                    x0=_num(obj["x0"]) - crop.x0,
                                    y0=_num(obj["top"]) - crop.y0,
                                    x1=_num(obj["x1"]) - crop.x0,
                                    y1=_num(obj["bottom"]) - crop.y0,
                                    kind="line" if kind == "line" else "rectangle",
                                    filled=obj.get("fill") is True,
                                    stroked=obj.get("stroke") is True,
                                )
                            )

                    document.pages.append(assembler.build())

                finally:
                    page.close()

        return ReconstructionResult(
            engine=self.name,
            engine_version=self.version,
            document=document,
            capabilities=self.capabilities,
            issues=issues,
        )
