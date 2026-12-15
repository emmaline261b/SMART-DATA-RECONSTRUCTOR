from __future__ import annotations

import argparse
import json

from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from platform import python_version, system
from time import perf_counter

from src.udm.serialization import to_json
from .scenarios.composite import build_composite_scenarios
from .scenarios.complex import build_complex_scenarios

from .font_registry import (
    FontRegistry,
    build_font_registry,
)

from .reference import ReferenceGenerator
from .renderer import PDFRenderer
from .scenarios.atomic import build_atomic_scenarios
from .specification import DocumentSpec, TextSpec

BENCHMARK_DIRECTORY = Path(__file__).resolve().parents[1]

DATASET_DIRECTORY = BENCHMARK_DIRECTORY / "datasets"

GROUND_TRUTH_DIRECTORY = BENCHMARK_DIRECTORY / "ground_truth"

REPORT_DIRECTORY = BENCHMARK_DIRECTORY / "reports"


def file_checksum(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def used_font_ids(spec: DocumentSpec) -> tuple[str, ...]:

    return tuple(
        sorted(
            {
                element.font.face_id
                for page in spec.pages
                for element in page.elements
                if isinstance(element, TextSpec)
            }
        )
    )


def font_manifest(
    spec: DocumentSpec,
    registry: FontRegistry,
) -> list[dict[str, object]]:

    result: list[dict[str, object]] = []

    for face_id in used_font_ids(spec):

        face = registry.get(face_id)

        result.append(
            {
                "face_id": face.face_id,
                "family": face.family,
                "style": face.style,
                "postscript_name": face.postscript_name,
                "weight": face.weight,
                "width": face.width,
                "italic": face.italic,
                "sha256": face.sha256,
                "subfont_index": face.subfont_index,
                "license": face.license,
                "embedding_flags": face.embedding_flags,
            }
        )

    return result


def generate_scenario(
    spec: DocumentSpec,
    registry: FontRegistry,
    renderer: PDFRenderer,
    reference_generator: ReferenceGenerator,
) -> dict[str, object]:

    pdf_path = DATASET_DIRECTORY / f"{spec.id}.pdf"

    reference_path = GROUND_TRUTH_DIRECTORY / f"{spec.id}.json"

    temporary_pdf = pdf_path.with_suffix(".pending.pdf")

    temporary_reference = reference_path.with_suffix(".pending.json")

    started = perf_counter()

    try:
        reference = reference_generator.generate(spec)

        reference_seconds = perf_counter() - started

        render_started = perf_counter()

        renderer.render(spec, temporary_pdf)

        render_seconds = perf_counter() - render_started

        temporary_reference.write_text(
            to_json(reference, indent=2),
            encoding="utf-8",
        )

        result: dict[str, object] = {
            "id": spec.id,
            "title": spec.title,
            "level": spec.level,
            "status": "generated",
            "seed": spec.seed,
            "page_count": len(spec.pages),
            "tags": list(spec.tags),
            "pdf": str(pdf_path.relative_to(BENCHMARK_DIRECTORY)),
            "ground_truth": str(reference_path.relative_to(BENCHMARK_DIRECTORY)),
            "pdf_sha256": file_checksum(temporary_pdf),
            "ground_truth_sha256": file_checksum(temporary_reference),
            "pdf_bytes": temporary_pdf.stat().st_size,
            "ground_truth_bytes": (temporary_reference.stat().st_size),
            "render_seconds": render_seconds,
            "reference_seconds": reference_seconds,
            "fonts": font_manifest(spec, registry),
        }

        temporary_pdf.replace(pdf_path)
        temporary_reference.replace(reference_path)

        return result

    finally:
        temporary_pdf.unlink(missing_ok=True)
        temporary_reference.unlink(missing_ok=True)


def print_fonts(registry: FontRegistry) -> None:

    print("========== FONT REGISTRY ==========")

    for face in registry.faces:

        compatible = face.renderer_compatible and face.embedding_technically_supported

        status = "COMPATIBLE" if compatible else "UNSUPPORTED"

        print(f"{status} | " f"{face.face_id} | " f"{face.family} | " f"{face.style}")

    print(f"Discovered faces: {len(registry.faces)}")

    print(f"Compatible faces: " f"{len(registry.compatible_faces())}")

    for issue in registry.issues:
        print(f"WARNING | {issue.file_path} | {issue.message}")

    print("========== END ==========")


def main() -> int:

    parser = argparse.ArgumentParser(description="SDR synthetic benchmark generator")

    selection = parser.add_mutually_exclusive_group(required=True)

    selection.add_argument(
        "--all",
        action="store_true",
        help="Generate all available scenarios",
    )

    selection.add_argument(
        "--scenario",
        nargs="+",
        help="Generate selected scenario IDs",
    )

    selection.add_argument(
        "--list",
        action="store_true",
        help="List available scenarios",
    )

    selection.add_argument(
        "--fonts",
        action="store_true",
        help="Display discovered font faces",
    )

    args = parser.parse_args()

    registry = build_font_registry()

    if args.fonts:
        print_fonts(registry)
        return 0

    scenarios = (
        *build_atomic_scenarios(registry),
        *build_composite_scenarios(registry),
        *build_complex_scenarios(registry),
    )

    if args.list:

        print("========== AVAILABLE SCENARIOS ==========")

        for spec in scenarios:
            print(f"{spec.id} | {spec.title}")

        print("========== END ==========")

        return 0

    if args.scenario:

        requested = {value.upper() for value in args.scenario}

        available = {spec.id for spec in scenarios}

        unknown = requested - available

        if unknown:
            parser.error("Unknown scenarios: " + ", ".join(sorted(unknown)))

        scenarios = tuple(spec for spec in scenarios if spec.id in requested)

    for directory in (
        DATASET_DIRECTORY,
        GROUND_TRUTH_DIRECTORY,
        REPORT_DIRECTORY,
    ):
        directory.mkdir(
            parents=True,
            exist_ok=True,
        )

    renderer = PDFRenderer(registry)

    reference_generator = ReferenceGenerator(registry)

    results: list[dict[str, object]] = []

    failures = 0

    print("========== BENCHMARK GENERATION ==========")

    for spec in scenarios:

        try:
            result = generate_scenario(
                spec,
                registry,
                renderer,
                reference_generator,
            )

            results.append(result)

            print(f"OK | {spec.id} | " f"{len(spec.pages)} pages")

        except Exception as error:

            failures += 1

            results.append(
                {
                    "id": spec.id,
                    "status": "failed",
                    "error_type": type(error).__name__,
                    "error": str(error),
                }
            )

            print(f"FAILED | {spec.id} | " f"{type(error).__name__}: {error}")

    manifest = {
        "generator_version": "0.1.0",
        "platform": system(),
        "python_version": python_version(),
        "dependencies": {
            "reportlab": version("reportlab"),
            "fonttools": version("fonttools"),
            "pikepdf": version("pikepdf"),
        },
        "generated": len(results) - failures,
        "failed": failures,
        "scenarios": results,
    }

    manifest_path = REPORT_DIRECTORY / "generation_manifest.json"

    manifest_path.write_text(
        json.dumps(
            manifest,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print("------------------------------------------")
    print(f"Generated: {len(results) - failures}")
    print(f"Failed: {failures}")
    print(f"Manifest: {manifest_path}")
    print("========== END ==========")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
