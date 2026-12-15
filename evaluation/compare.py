"""Compare PDF engines on structure reconstruction.

Usage::

    python -m evaluation.compare                        # all engines, all documents
    python -m evaluation.compare --engines pdfplumber pdfbox --docs S04 S08
    python -m evaluation.compare --pdf my.pdf --engines pdfplumber   # no ground truth: just dump the outline

For every (engine, document) pair the engine reconstructs the physical
layer, the shared heuristic builder (or the tagged structure for pikepdf)
produces the logical layer, and the result is scored against the
ground truth read from the DOCX.

Results go to ``evaluation/results/``:

* ``report.md``          – summary tables (read this first)
* ``scores.csv``         – one row per engine × document × metric
* ``<engine>/<doc>.md``  – what the engine "saw", for eyeballing
* ``<engine>/<doc>.json``– the same outline as JSON
"""

import argparse
import csv
import time
import traceback
from dataclasses import dataclass
from pathlib import Path

from src.reconstruction.logical.builder import build_logical
from src.reconstruction.physical import available_engines, reconstruct_document
from src.reconstruction.physical.base import EngineName

from .metrics import DocumentScore, score_document
from .outline import Outline, outline_from_udm

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "corpus" / "docs"
RESULTS = ROOT / "results"

METRICS = [
    "text_f1", "reading_order", "heading_f1", "heading_level", "hierarchy",
    "paragraph_f1", "list_f1", "list_level", "table_f1", "table_cells", "furniture_f1",
]


@dataclass(slots=True)
class Run:
    engine: str
    document: str
    seconds: float
    score: DocumentScore | None
    error: str | None = None


def extract(pdf: Path, engine: EngineName) -> tuple[Outline, float]:
    started = time.perf_counter()
    result = reconstruct_document(pdf, engine=engine)
    logical = result.logical if result.logical is not None else build_logical(result.document)
    outline = outline_from_udm(pdf.stem, result.document, logical)
    return outline, time.perf_counter() - started


def variant_of(document: str) -> str:
    return document.split("@", 1)[1] if "@" in document else "original"


def _fmt(value: float | None) -> str:
    return "–" if value is None else f"{value:.2f}"


def _mean(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return sum(present) / len(present) if present else None


def write_report(runs: list[Run], engines: list[str], documents: list[str]) -> str:
    ok = [r for r in runs if r.score is not None and variant_of(r.document) == "original"]
    lines = ["# Structure reconstruction – engine comparison", ""]
    lines.append(
        "Scores are in [0, 1], higher is better; `–` means not applicable. "
        "All engines except pikepdf go through the same heuristic structure builder, "
        "so differences come from what each engine extracts (text, positions, fonts, rules). "
        "pikepdf reads the tagged-PDF structure tree instead (declared structure)."
    )
    lines.append("")

    # ---- summary per engine -------------------------------------------------
    lines.append("## Summary – original documents (mean over documents)")
    lines.append("")
    lines.append("| engine | overall | " + " | ".join(METRICS) + " | time / doc (s) | errors |")
    lines.append("|---|---:|" + "---:|" * len(METRICS) + "---:|---:|")
    summary: list[tuple[float, str]] = []
    for engine in engines:
        engine_runs = [r for r in ok if r.engine == engine]
        errors = sum(1 for r in runs if r.engine == engine and r.error and variant_of(r.document) == "original")
        overall = _mean([r.score.overall for r in engine_runs if r.score])
        cells = [_fmt(_mean([r.score.metrics.get(m) for r in engine_runs if r.score])) for m in METRICS]
        seconds = _mean([r.seconds for r in engine_runs])
        summary.append((overall or 0.0, engine))
        lines.append(f"| **{engine}** | **{_fmt(overall)}** | " + " | ".join(cells) + f" | {_fmt(seconds)} | {errors} |")
    lines.append("")
    ranking = ", ".join(f"{e} ({s:.2f})" for s, e in sorted(summary, reverse=True))
    lines.append(f"Ranking by overall score: {ranking}.")
    lines.append("")

    # ---- robustness per variant --------------------------------------------------
    variants = sorted({variant_of(d) for d in documents}, key=lambda v: (v != "original", v))
    if len(variants) > 1:
        lines.append("## Robustness: overall score per encoding variant")
        lines.append("")
        lines.append(
            "Variants change only how pages are encoded (see `evaluation/corpus/variants.py`); "
            "they look identical, so a robust engine keeps its score."
        )
        lines.append("")
        lines.append("| engine | " + " | ".join(variants) + " | mean |")
        lines.append("|---|" + "---:|" * (len(variants) + 1))
        for engine in engines:
            row = []
            for variant in variants:
                values = [
                    r.score.overall if r.score else 0.0
                    for r in runs
                    if r.engine == engine and variant_of(r.document) == variant
                ]
                row.append(_fmt(sum(values) / len(values)) if values else "–")
            numeric = [float(v) for v in row if v != "–"]
            mean = sum(numeric) / len(numeric) if numeric else None
            lines.append(f"| {engine} | " + " | ".join(row) + f" | **{_fmt(mean)}** |")
        lines.append("")
        lines.append("Failed runs count as 0 in this table.")
        lines.append("")

    # ---- overall per document -------------------------------------------------
    lines.append("## Overall score per document")
    lines.append("")
    lines.append("| document | " + " | ".join(engines) + " |")
    lines.append("|---|" + "---:|" * len(engines))
    for document in documents:
        row = []
        for engine in engines:
            run = next((r for r in runs if r.engine == engine and r.document == document), None)
            row.append("ERR" if run is None or run.score is None else _fmt(run.score.overall))
        lines.append(f"| {document} | " + " | ".join(row) + " |")
    lines.append("")

    # ---- per metric detail ------------------------------------------------------
    lines.append("## Detail per document and metric")
    for document in documents:
        lines.append("")
        lines.append(f"### {document}")
        lines.append("")
        lines.append("| engine | " + " | ".join(METRICS) + " |")
        lines.append("|---|" + "---:|" * len(METRICS))
        for engine in engines:
            run = next((r for r in runs if r.engine == engine and r.document == document), None)
            if run is None or run.score is None:
                lines.append(f"| {engine} | " + " | ".join("ERR" for _ in METRICS) + " |")
                continue
            lines.append(f"| {engine} | " + " | ".join(_fmt(run.score.metrics.get(m)) for m in METRICS) + " |")

    failures = [r for r in runs if r.error]
    if failures:
        lines.append("")
        lines.append("## Errors")
        lines.append("")
        for run in failures:
            lines.append(f"- {run.engine} / {run.document}: `{run.error}`")

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--engines", nargs="*", default=list(available_engines()))
    parser.add_argument("--docs", nargs="*", help="document ids or prefixes (default: all with ground truth)")
    parser.add_argument("--pdf", type=Path, help="reconstruct a single PDF without ground truth")
    parser.add_argument("--out", type=Path, default=RESULTS)
    parser.add_argument(
        "--variants", nargs="*",
        help="variants to include, e.g. original rot90 (default: all found)",
    )
    args = parser.parse_args()

    if args.pdf:
        for engine in args.engines:
            outline, seconds = extract(args.pdf, engine)
            target = args.out / engine / f"{args.pdf.stem}.md"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(outline.to_markdown(), encoding="utf-8")
            print(f"{engine}: {seconds:.2f}s -> {target}")
        return

    documents = sorted(
        p.stem
        for p in DOCS.glob("*.pdf")
        if (DOCS / f"{p.stem.split('@')[0]}.gt.json").exists()
        and (not args.docs or any(p.stem.startswith(prefix) for prefix in args.docs))
        and (args.variants is None or variant_of(p.stem) in args.variants)
    )
    if not documents:
        raise SystemExit("No ground truth found. Run: python -m evaluation.corpus.build")

    runs: list[Run] = []
    for engine in args.engines:
        for document in documents:
            pdf = DOCS / f"{document}.pdf"
            truth = Outline.load(DOCS / f"{document.split('@')[0]}.gt.json")
            try:
                outline, seconds = extract(pdf, engine)
                target = args.out / engine
                target.mkdir(parents=True, exist_ok=True)
                outline.save(target / f"{document}.json")
                (target / f"{document}.md").write_text(outline.to_markdown(), encoding="utf-8")
                score = score_document(truth, outline)
                runs.append(Run(engine, document, seconds, score))
                print(f"{engine:11s} {document:22s} overall={score.overall:.2f}  {seconds:.2f}s")
            except Exception as exc:  # keep going: one broken engine must not stop the comparison
                runs.append(Run(engine, document, 0.0, None, f"{type(exc).__name__}: {exc}"))
                print(f"{engine:11s} {document:22s} ERROR {exc}")
                traceback.print_exc()

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "report.md").write_text(write_report(runs, args.engines, documents), encoding="utf-8")

    with (args.out / "scores.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["engine", "document", "metric", "value", "seconds"])
        for run in runs:
            if run.score is None:
                writer.writerow([run.engine, run.document, "error", run.error, ""])
                continue
            for metric in METRICS:
                value = run.score.metrics.get(metric)
                writer.writerow([run.engine, run.document, metric, "" if value is None else f"{value:.4f}", f"{run.seconds:.3f}"])
            writer.writerow([run.engine, run.document, "overall", f"{run.score.overall:.4f}", f"{run.seconds:.3f}"])

    print(f"\nReport: {args.out / 'report.md'}")


if __name__ == "__main__":
    main()
