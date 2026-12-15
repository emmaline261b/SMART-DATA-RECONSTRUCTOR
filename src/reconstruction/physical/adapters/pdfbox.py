from pathlib import Path
from base64 import b64decode
from math import isfinite
import os
import subprocess

from src.udm.geometry import CharacterGeometry, PageGeometry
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
    normalize_rotation,
)

PROJECT_ROOT = Path(__file__).resolve().parents[4]

PDFBOX_DIRECTORY = PROJECT_ROOT / "tools" / "pdfbox"

PDFBOX_JAR = PDFBOX_DIRECTORY / "pdfbox-app-3.0.8.jar"


class PDFBoxAdapter:

    @property
    def name(self) -> EngineName:
        return "pdfbox"

    @property
    def version(self) -> str:
        return "3.0.8"

    @property
    def capabilities(self) -> EngineCapabilities:

        return EngineCapabilities(
            text="supported",
            page_geometry="supported",
            text_geometry="partial",
            character_geometry="partial",
            glyph_geometry="unsupported",
            font_name="supported",
            font_size="partial",
            font_weight="partial",
            font_style="partial",
            character_spacing="partial",
            word_spacing="partial",
            foreground_color="partial",
            background_color="unsupported",
            opacity="partial",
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

        if options.page_numbers == ():

            return ReconstructionResult(
                engine=self.name,
                engine_version=self.version,
                document=document,
                capabilities=self.capabilities,
                issues=issues,
            )

        if options.page_numbers is not None:

            if any(
                type(number) is not int or number < 1 for number in options.page_numbers
            ):
                raise ValueError("Invalid page selection.")

        classpath = os.pathsep.join(
            (
                str(PDFBOX_JAR),
                str(PDFBOX_DIRECTORY),
            )
        )

        command = [
            "java",
            "-cp",
            classpath,
            "PhysicalDocumentReader",
            str(path),
        ]

        if options.page_numbers is not None:

            command.extend(str(number) for number in sorted(set(options.page_numbers)))

        current_page: PhysicalPage | None = None

        user_unit = 1.0

        expected_pages: int | None = None

        document_finished = False

        with subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        ) as process:

            if process.stdout is None:
                raise RuntimeError("PDFBox output is unavailable.")

            try:

                for line in process.stdout:

                    fields = line.rstrip("\r\n").split("\t")

                    record_type = fields[0]

                    if record_type == "DOCUMENT":

                        expected_pages = int(fields[1])

                    elif record_type == "PAGE":

                        if current_page is not None:
                            raise RuntimeError("Unexpected PAGE record.")

                        page_number = int(fields[1])

                        user_unit = float(fields[5])

                        if not isfinite(user_unit) or user_unit <= 0:
                            raise ValueError("Invalid PDF UserUnit.")

                        current_page = PhysicalPage(
                            id=f"physical.page_{page_number}",
                            page_number=page_number,
                            geometry=PageGeometry(
                                width=(float(fields[2]) * user_unit),
                                height=(float(fields[3]) * user_unit),
                                rotation=normalize_rotation(int(fields[4])),
                            ),
                            text_geometry_details=({} if options.deep else None),
                        )

                    elif record_type == "TEXT":

                        if current_page is None:
                            raise RuntimeError("TEXT record outside a page.")

                        self._append_text(
                            fields=fields,
                            page=current_page,
                            document=document,
                            style_ids=style_ids,
                            issues=issues,
                            user_unit=user_unit,
                        )

                    elif record_type == "END_PAGE":

                        if current_page is None:
                            raise RuntimeError("Unexpected END_PAGE record.")

                        document.pages.append(current_page)

                        current_page = None

                    elif record_type == "END_DOCUMENT":

                        document_finished = True

                    else:

                        raise RuntimeError(f"Unknown PDFBox record: " f"{record_type}")

                return_code = process.wait()

                if return_code != 0:
                    raise RuntimeError(f"PDFBox exited with code " f"{return_code}.")

            finally:

                if process.poll() is None:

                    process.kill()
                    process.wait()

        if (
            not document_finished
            or current_page is not None
            or expected_pages != len(document.pages)
        ):
            raise RuntimeError("Incomplete PDFBox output.")

        return ReconstructionResult(
            engine=self.name,
            engine_version=self.version,
            document=document,
            capabilities=self.capabilities,
            issues=issues,
        )

    @classmethod
    def _append_text(
        cls,
        *,
        fields: list[str],
        page: PhysicalPage,
        document: PhysicalDocument,
        style_ids: dict[TextStyle, str],
        issues: list[ExtractionIssue],
        user_unit: float,
    ) -> None:

        if len(fields) != 16:
            raise RuntimeError("Invalid PDFBox TEXT record.")

        index = int(fields[1])

        text = cls._decode(fields[2])

        if not text:
            return

        x = float(fields[3]) * user_unit
        y = float(fields[4]) * user_unit

        width = float(fields[5]) * user_unit
        height = float(fields[6]) * user_unit

        direction = float(fields[7])

        font_size = float(fields[8]) * user_unit

        font_name = cls._decode(fields[9]) or None

        bold = cls._boolean(fields[10])
        italic = cls._boolean(fields[11])

        rgb = int(fields[12])
        opacity = float(fields[13])

        character_spacing = float(fields[14])
        word_spacing = float(fields[15])

        fragment_id = f"{page.id}.fragment_{index}"

        if direction % 360 != 0 or page.geometry.rotation != 0:

            issues.append(
                ExtractionIssue(
                    code="unsupported_text_orientation",
                    message=(
                        "Reliable bounding box is not "
                        "implemented for this orientation."
                    ),
                    page_number=page.page_number,
                    element_id=fragment_id,
                    property_name="bbox",
                )
            )

            return

        bbox = make_bbox(
            x,
            y - height,
            x + width,
            y,
        )

        foreground_color: Color | None = None

        if 0 <= rgb <= 0xFFFFFF and isfinite(opacity) and 0 <= opacity <= 1:

            foreground_color = Color(
                red=((rgb >> 16) & 255) / 255,
                green=((rgb >> 8) & 255) / 255,
                blue=(rgb & 255) / 255,
                opacity=opacity,
            )

        style = TextStyle(
            font_name=font_name,
            font_size=(font_size if isfinite(font_size) and font_size > 0 else None),
            bold=bold,
            italic=italic,
            foreground_color=foreground_color,
            character_spacing=(
                character_spacing * user_unit if isfinite(character_spacing) else None
            ),
            word_spacing=(word_spacing * user_unit if isfinite(word_spacing) else None),
        )

        style_id = style_ids.get(style)

        if style_id is None:

            style_id = f"text_style_{len(style_ids) + 1}"

            style_ids[style] = style_id

            document.styles.text_styles[style_id] = style

        page.text_fragments.append(
            TextFragment(
                id=fragment_id,
                text=text,
                bbox=bbox,
                style_id=style_id,
                rotation=0.0,
                bbox_kind="estimated",
            )
        )

        details = page.text_geometry_details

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

    @staticmethod
    def _decode(value: str) -> str:

        return b64decode(
            value,
            validate=True,
        ).decode("utf-8")

    @staticmethod
    def _boolean(value: str) -> bool | None:

        if value == "true":
            return True

        if value == "false":
            return False

        return None
