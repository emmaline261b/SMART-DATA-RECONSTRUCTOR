"""Run the layout model on PDFs and store the placements (needs torch).

Usage::

    python -m src.reconstruction.layout.detect data/reports/*.pdf
    python -m src.reconstruction.layout.detect evaluation/corpus/docs/*.pdf --threshold 0.4
    python -m src.reconstruction.layout.detect big.pdf --pages 1 2 3 --out outputs/placements

Writes ``<pdf stem>.placements.heron.json`` next to each PDF (or into
``--out``). Existing files are skipped unless ``--force`` is given.
"""

import argparse
import time
from pathlib import Path

from .heron import DEFAULT_MODEL, HeronDetector
from .store import PlacementFile, placements_path, sha256_of


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdfs", nargs="+", type=Path)
    parser.add_argument("--pages", nargs="*", type=int, help="1-based page numbers (default: all)")
    parser.add_argument("--out", type=Path, help="output folder (default: next to each PDF)")
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--revision", help="pin a model revision (commit hash) for reproducibility")
    parser.add_argument("--force", action="store_true", help="overwrite existing placement files")
    args = parser.parse_args()

    pdfs = [p for p in args.pdfs if p.suffix.lower() == ".pdf"]
    targets = [(pdf, placements_path(pdf, "heron", args.out)) for pdf in pdfs]
    todo = [(pdf, target) for pdf, target in targets if args.force or not target.exists()]
    if not todo:
        print("Nothing to do (all placement files exist; use --force to overwrite).")
        return

    detector = HeronDetector(model_id=args.model, revision=args.revision, threshold=args.threshold,
                             batch_size=args.batch_size)
    print(f"{detector.model_id} loaded in {detector.load_seconds:.1f}s on {detector.device}")
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)

    for pdf, target in todo:
        started = time.perf_counter()
        sizes, placements = detector.detect(pdf, args.pages)
        seconds = time.perf_counter() - started
        PlacementFile(
            pdf=pdf.name,
            pdf_sha256=sha256_of(pdf),
            detector=detector.name,
            model_id=detector.model_id,
            threshold=args.threshold,
            pages=sizes,
            placements=placements,
        ).save(target)
        per_page = seconds / max(len(sizes), 1) * 1000
        print(f"{pdf.name}: {len(sizes)} pages, {len(placements)} placements, "
              f"{seconds:.1f}s ({per_page:.0f} ms/page incl. rendering) -> {target}")


if __name__ == "__main__":
    main()
