"""Run the table-structure model on the table placements of PDFs (needs torch).

Usage::

    python -m src.reconstruction.tables.detect data/reports/*.pdf
    python -m src.reconstruction.tables.detect data/reports/VG.pdf --pages 11 12 24

Table placements are read from ``<pdf stem>.placements.heron.json`` (run
``python -m src.reconstruction.layout.detect`` first). Writes
``<pdf stem>.tables.tatr.json`` next to each PDF (or into ``--out``).
Objects down to ``--threshold`` (default 0.3) are stored; the grid builder
decides later which confidence to use.
"""

import argparse
import time
from pathlib import Path

from src.reconstruction.layout import PlacementFile, placements_path, sha256_of
from src.udm.geometry import BoundingBox

from .structure import StructureFile, structures_path
from .tatr import DEFAULT_MODEL, TatrDetector


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdfs", nargs="+", type=Path)
    parser.add_argument("--pages", nargs="*", type=int, help="1-based page numbers (default: all with tables)")
    parser.add_argument("--placements-dir", type=Path, help="folder of the placement files (default: next to each PDF)")
    parser.add_argument("--out", type=Path, help="output folder (default: next to each PDF)")
    parser.add_argument("--threshold", type=float, default=0.3)
    parser.add_argument("--min-placement-confidence", type=float, default=0.5)
    parser.add_argument("--padding", type=float, default=10.0, help="pt of page around each table placement")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--revision", help="pin a model revision (commit hash) for reproducibility")
    parser.add_argument("--force", action="store_true", help="overwrite existing files")
    args = parser.parse_args()

    todo: list[tuple[Path, Path, Path]] = []
    for pdf in (p for p in args.pdfs if p.suffix.lower() == ".pdf"):
        source = placements_path(pdf, "heron", args.placements_dir)
        target = structures_path(pdf, "tatr", args.out)
        if not source.exists():
            print(f"{pdf.name}: no placement file {source}, skipped")
        elif args.force or not target.exists():
            todo.append((pdf, source, target))
    if not todo:
        print("Nothing to do (use --force to overwrite existing files).")
        return

    detector = TatrDetector(model_id=args.model, revision=args.revision, threshold=args.threshold,
                            padding=args.padding)
    print(f"{detector.model_id} loaded in {detector.load_seconds:.1f}s on {detector.device}")
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)

    for pdf, source, target in todo:
        placements = PlacementFile.load(source)
        areas: dict[int, list[BoundingBox]] = {}
        for p in placements.placements:
            if p.kind == "table" and p.confidence >= args.min_placement_confidence:
                if not args.pages or p.page_number in args.pages:
                    areas.setdefault(p.page_number, []).append(p.bbox)
        started = time.perf_counter()
        tables = detector.detect(pdf, areas)
        seconds = time.perf_counter() - started
        StructureFile(
            pdf=pdf.name,
            pdf_sha256=sha256_of(pdf),
            detector=detector.name,
            model_id=detector.model_id,
            threshold=args.threshold,
            placements=source.name,
            tables=tables,
        ).save(target)
        per_table = seconds / max(len(tables), 1) * 1000
        print(f"{pdf.name}: {len(tables)} tables on {len(areas)} pages, "
              f"{seconds:.1f}s ({per_table:.0f} ms/table incl. rendering) -> {target}")


if __name__ == "__main__":
    main()
