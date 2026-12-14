from importlib.metadata import version
from pathlib import Path
from math import isfinite

import pikepdf

from src.udm.physical import (
    PhysicalDocument,
    PhysicalPage,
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
    make_page_geometry,
    normalize_rotation,
)


class PikePDFAdapter:

    @property
    def name(self) -> EngineName:
        return "pikepdf"

    @property
    def version(self) -> str:
        return version("pikepdf")

    @property
    def capabilities(self) -> EngineCapabilities:

        return EngineCapabilities(
            text="unsupported",
            page_geometry="supported",
            text_geometry="unsupported",
            character_geometry="unsupported",
            glyph_geometry="unsupported",
            font_name="unsupported",
            font_size="unsupported",
            font_weight="unsupported",
            font_style="unsupported",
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

        with pikepdf.open(str(path)) as pdf:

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

                rotation = normalize_rotation(int(page.obj.get("/Rotate", 0)))

                user_unit = float(page.obj.get("/UserUnit", 1))

                if not isfinite(user_unit) or user_unit <= 0:
                    raise ValueError("Invalid PDF UserUnit.")

                crop = page.cropbox

                crop_box = make_bbox(
                    float(crop[0]) * user_unit,
                    float(crop[1]) * user_unit,
                    float(crop[2]) * user_unit,
                    float(crop[3]) * user_unit,
                )

                physical_page = PhysicalPage(
                    id=f"physical.page_{page_number}",
                    page_number=page_number,
                    geometry=make_page_geometry(
                        crop_box,
                        rotation,
                    ),
                )

                text_operator_count = 0

                form_operator_count = 0

                for instruction in pikepdf.parse_content_stream(page):

                    operator = str(instruction.operator)

                    if operator in ("Tj", "TJ", "'", '"'):

                        text_operator_count += 1

                    elif operator == "Do":

                        form_operator_count += 1

                issues.append(
                    ExtractionIssue(
                        code="text_extraction_not_implemented",
                        message=(
                            "Unicode text reconstruction is "
                            "not implemented. "
                            f"Direct text-showing operators: "
                            f"{text_operator_count}."
                        ),
                        page_number=page_number,
                        property_name="text",
                    )
                )

                if form_operator_count > 0:

                    issues.append(
                        ExtractionIssue(
                            code="xobjects_not_processed",
                            message=(
                                f"Found {form_operator_count} "
                                "XObject invocation operators. "
                                "Nested content was not analyzed."
                            ),
                            page_number=page_number,
                        )
                    )

                document.pages.append(physical_page)

        return ReconstructionResult(
            engine=self.name,
            engine_version=self.version,
            document=document,
            capabilities=self.capabilities,
            issues=issues,
        )
