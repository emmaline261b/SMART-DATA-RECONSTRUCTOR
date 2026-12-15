import os
import subprocess
from base64 import b64decode
from math import isfinite
from pathlib import Path

from src.udm.geometry import PageGeometry
from src.udm.physical import PhysicalDocument

from ..assembly import PageAssembler, RawChar, RawGraphic, style_from_font
from ..base import (
    EngineCapabilities,
    EngineName,
    ExtractionIssue,
    ReconstructionOptions,
    ReconstructionResult,
)
from ..geometry import make_bbox, normalize_rotation, pdf_bbox_to_udm

PROJECT_ROOT = Path(__file__).resolve().parents[4]
PDFBOX_DIRECTORY = PROJECT_ROOT / "tools" / "pdfbox"
PDFBOX_JAR = PDFBOX_DIRECTORY / "pdfbox-app-3.0.8.jar"


def _decode(value: str) -> str:
    return b64decode(value, validate=True).decode("utf-8")


def _boolean(value: str) -> bool | None:
    return {"true": True, "false": False}.get(value)


class PDFBoxAdapter:
    """Runs ``tools/pdfbox/PhysicalDocumentReader`` (Java) and parses its
    line-based output. Compile with::

        javac -cp tools/pdfbox/pdfbox-app-3.0.8.jar -d tools/pdfbox \\
            tools/pdfbox/PhysicalDocumentReader.java tools/pdfbox/GraphicsReader.java
    """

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
            text_geometry="supported",
            font_size="supported",
            font_weight="supported",  # font descriptor weight + name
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

        command = [
            "java",
            "-cp",
            os.pathsep.join((str(PDFBOX_JAR), str(PDFBOX_DIRECTORY))),
            "PhysicalDocumentReader",
            str(path.resolve(strict=True)),
        ]
        if options.page_numbers is not None:
            command.extend(str(n) for n in sorted(set(options.page_numbers)))

        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(f"PDFBox failed: {completed.stderr.strip()[-500:]}")

        assembler: PageAssembler | None = None
        crop = make_bbox(0, 0, 1, 1)
        rotation = normalize_rotation(0)
        user_unit = 1.0
        finished = False

        for line in completed.stdout.splitlines():
            fields = line.split("\t")
            record = fields[0]

            if record == "PAGE":
                user_unit = float(fields[5])
                rotation = normalize_rotation(int(fields[4]))
                crop = make_bbox(*(float(v) for v in fields[6:10]))
                assembler = PageAssembler(
                    int(fields[1]),
                    PageGeometry(float(fields[2]) * user_unit, float(fields[3]) * user_unit, rotation),
                    document.styles,
                )

            elif record == "TEXT" and assembler is not None:
                text = _decode(fields[2])
                size = float(fields[8])
                rgb = int(fields[12])
                color = f"#{rgb:06x}" if 0 <= rgb <= 0xFFFFFF else None

                if (float(fields[7]) - rotation) % 360 != 0:
                    continue  # text that is not upright on the displayed page

                # Direction-adjusted values are upright coordinates on the
                # displayed page, which is what the UDM uses (y = baseline).
                x, y = float(fields[16]), float(fields[17])
                width, height = float(fields[18]), float(fields[19])

                assembler.add_char(
                    RawChar(
                        text=text,
                        x0=x * user_unit,
                        y0=(y - height) * user_unit,
                        x1=(x + width) * user_unit,
                        y1=y * user_unit,
                        style=style_from_font(
                            _decode(fields[9]) or None,
                            size * user_unit if isfinite(size) else None,
                            bold=_boolean(fields[10]) or None,
                            italic=_boolean(fields[11]) or None,
                            color=color,
                        ),
                    )
                )

            elif record == "GRAPHIC" and assembler is not None:
                kind = fields[1]
                box = pdf_bbox_to_udm(make_bbox(*(float(v) for v in fields[2:6])), crop, rotation)
                assembler.add_graphic(
                    RawGraphic(
                        box.x0 * user_unit,
                        box.y0 * user_unit,
                        box.x1 * user_unit,
                        box.y1 * user_unit,
                        kind="image" if kind == "image" else ("line" if kind == "line" else "rectangle"),
                        filled=_boolean(fields[6]),
                        stroked=_boolean(fields[7]),
                    )
                )

            elif record == "END_PAGE" and assembler is not None:
                document.pages.append(assembler.build())
                assembler = None

            elif record == "END_DOCUMENT":
                finished = True

        if not finished:
            raise RuntimeError("Incomplete PDFBox output.")

        return ReconstructionResult(
            engine=self.name,
            engine_version=self.version,
            document=document,
            capabilities=self.capabilities,
            issues=issues,
        )
