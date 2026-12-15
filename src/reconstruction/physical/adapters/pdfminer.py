from collections.abc import Iterator
from importlib.metadata import version
from pathlib import Path
from typing import cast

from pdfminer.high_level import extract_pages
from pdfminer.layout import (
    LAParams,
    LTChar,
    LTComponent,
    LTContainer,
    LTCurve,

    LTImage,
    LTItem,
    LTLine,
    LTPage,
    LTRect,
)
from pdfminer.pdfpage import PDFPage

from src.udm.geometry import PageGeometry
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
from ..geometry import normalize_rotation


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
            text_geometry="supported",
            font_size="supported",
            font_weight="partial",
            font_style="partial",
            text_color="partial",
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
        path = path.resolve(strict=True)
        document = PhysicalDocument()
        issues: list[ExtractionIssue] = []

        with path.open("rb") as source:
            rotations = [normalize_rotation(page.rotate) for page in PDFPage.get_pages(source)]

        selected = select_pages(len(rotations), options)

        layouts = extract_pages(
            str(path),
            page_numbers=[number - 1 for number in selected],
            laparams=LAParams(all_texts=True, boxes_flow=None),
        )

        for page_number, layout in zip(selected, layouts, strict=True):
            layout = cast(LTPage, layout)
            left, top = layout.x0, layout.y1

            assembler = PageAssembler(
                page_number,
                PageGeometry(layout.width, layout.height, rotations[page_number - 1]),
                document.styles,
            )

            for item in self._walk(layout):
                if not isinstance(item, LTComponent):
                    continue  # LTAnno: virtual spaces/newlines without geometry

                x0, y0 = item.x0 - left, top - item.y1  # type: ignore[attr-defined]
                x1, y1 = item.x1 - left, top - item.y0  # type: ignore[attr-defined]

                if isinstance(item, LTChar):
                    text = item.get_text()
                    if text.startswith("(cid:"):
                        issues.append(ExtractionIssue("unmapped_character", text, page_number=page_number))

                    assembler.add_char(
                        RawChar(
                            text=text,
                            x0=x0, y0=y0, x1=x1, y1=y1,
                            style=style_from_font(
                                item.fontname,
                                float(item.size),
                                color=color_from_components(item.graphicstate.ncolor),
                            ),
                        )
                    )

                elif isinstance(item, LTImage):
                    assembler.add_graphic(RawGraphic(x0, y0, x1, y1, kind="image"))

                elif isinstance(item, (LTLine, LTRect, LTCurve)):
                    assembler.add_graphic(
                        RawGraphic(
                            x0, y0, x1, y1,
                            kind="line" if isinstance(item, LTLine) else "rectangle",
                            filled=bool(item.fill),
                            stroked=bool(item.stroke),
                        )
                    )

            document.pages.append(assembler.build())

        return ReconstructionResult(
            engine=self.name,
            engine_version=self.version,
            document=document,
            capabilities=self.capabilities,
            issues=issues,
        )

    @classmethod
    def _walk(cls, item: LTItem) -> Iterator[LTItem]:
        if isinstance(item, LTContainer):  # pages, figures, text boxes, lines
            for child in cast(LTContainer[LTItem], item):
                yield from cls._walk(child)
            return

        yield item
