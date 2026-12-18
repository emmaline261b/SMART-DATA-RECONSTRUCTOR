"""Compare structure reconstruction configurations.

Usage::

    python -m evaluation.compare                        # all engines, with and without the layout model
    python -m evaluation.compare --layout none          # heuristics only (the baseline)
    python -m evaluation.compare --engines pdfplumber --docs S04 X_
    python -m evaluation.compare --pdf my.pdf --layout heron   # no ground truth: just dump the outline

A configuration is an engine (pdfplumber, pdfbox) plus a layout source:

* ``none``  – the heuristic builder alone (baseline),
* ``heron`` – placements from the Docling heron model, read from
  ``<pdf stem>.placements.heron.json`` next to the PDF (create them with
  ``python -m src.reconstruction.layout.detect``; detection needs a GPU or
  patience, scoring does not).

Every configuration is scored against the ground truth read from the DOCX.
Documents without a placement file are skipped for ``heron`` and listed
in the report.

Results go to ``evaluation/results/``:

* ``report.md``          – summary tables (read this first)
* ``scores.csv``         – one row per configuration × document × metric
* ``<config>/<doc>.md``  – what the configuration "saw", for eyeballing
* ``<config>/<doc>.json``– the same outline as JSON
"""

import argparse
import csv
import time
import traceback
from dataclasses import dataclass
from pathlib import Path

from src.reconstruction.layout import load_and_attach, placements_path
from src.reconstruction.logical.builder import build_logical
from src.reconstruction.physical import available_engines, reconstruct_document
from src.reconstruction.physical.base import EngineName
from src.reconstruction.tables import load_structures, structures_path

from .metrics import DocumentScore, score_document
from .outline import Outline, outline_from_udm

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "corpus" / "docs"
RESULTS = ROOT / "results"

METRICS = [
    "text_f1", "reading_order", "heading_f1", "heading_level", "hierarchy",
    "paragraph_f1", "list_f1", "list_level", "table_f1", "table_cells", "furniture_f1", "toc_f1",
]


LAYOUTS = ("none", "heron")


@dataclass(slots=True)
class Run:
    engine: str  # configuration label, e.g. "pdfplumber" or "pdfplumber+heron"
    document: str
    seconds: float
    score: DocumentScore | None
    error: str | None = None
    missing: bool = False  # no placement file: not run, not counted


class MissingPlacements(FileNotFoundError):
    pass


def configuration(engine: str, layout: str) -> str:
    return engine if layout == "none" else f"{engine}+{layout}"


def extract(
    pdf: Path,
    engine: EngineName,
    layout: str = "none",
    placements_dir: Path | None = None,
    *,
    tables: str = "alignment",
    style_headers: bool = False,
    prefer_rules: bool = False,
) -> tuple[Outline, float]:
    """Reconstruct one PDF. Time excludes model inference (stored in files).

    ``tables="tatr"`` builds grids inside table placements from stored
    table-structure model output (``<pdf stem>.tables.tatr.json``)."""

    started = time.perf_counter()
    result = reconstruct_document(pdf, engine=engine)
    structures = None
    if layout != "none":
        path = placements_path(pdf, layout, placements_dir)
        if not path.exists():
            raise MissingPlacements(str(path))
        load_and_attach(result.document, pdf, path)
        if tables != "alignment":
            structure_file = structures_path(pdf, tables, placements_dir)
            if not structure_file.exists():
                raise MissingPlacements(str(structure_file))
            structures = load_structures(pdf, structure_file)
    logical = build_logical(result.document, use_placements=layout != "none", table_structures=structures,
                            style_headers=style_headers, prefer_rules=prefer_rules)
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
    missing = [r for r in runs if r.missing]
    runs = [r for r in runs if not r.missing]
    documents = [d for d in documents if any(r.document == d for r in runs)]
    engines = [e for e in engines if any(r.engine == e for r in runs)]  # drop configurations that never ran
    # Averages compare configurations on the same documents only.
    common = {d for d in documents if all(any(r.engine == e and r.document == d for r in runs) for e in engines)}
    ok = [r for r in runs if r.score is not None and variant_of(r.document) == "original" and r.document in common]
    lines = ["# Structure reconstruction – comparison", ""]
    lines.append(
        "Scores are in [0, 1], higher is better; `–` means not applicable. "
        "A configuration is an engine plus a layout source: `pdfplumber` alone is the "
        "heuristic baseline, `pdfplumber+heron` uses placements from the Docling heron "
        "layout model. Times exclude layout detection (placements are read from files)."
    )
    lines.append("")

    # ---- summary per engine -------------------------------------------------
    lines.append("## Summary – original documents (mean over documents)")
    lines.append("")
    n_common = len({d for d in common if variant_of(d) == "original"})
    lines.append(f"Averages use the {n_common} original documents on which every configuration ran.")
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
                    if r.engine == engine and variant_of(r.document) == variant and r.document in common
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

    if missing:
        lines.append("")
        lines.append("## Not run: no placement file")
        lines.append("")
        lines.append("Create them with `python -m src.reconstruction.layout.detect <pdf>…`.")
        lines.append("")
        for run in missing:
            lines.append(f"- {run.engine} / {run.document}")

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
    parser.add_argument("--layout", choices=[*LAYOUTS, "both"], default="both",
                        help="layout source: none (heuristics), heron (model placements) or both (default)")
    parser.add_argument("--placements-dir", type=Path, help="folder with placement files (default: next to each PDF)")
    parser.add_argument("--pdf", type=Path, help="reconstruct a single PDF without ground truth")
    parser.add_argument("--out", type=Path, default=RESULTS)
    parser.add_argument(
        "--variants", nargs="*",
        help="variants to include, e.g. original rot90 (default: all found)",
    )
    args = parser.parse_args()

    layouts = list(LAYOUTS) if args.layout == "both" else [args.layout]
    configs = [(engine, layout) for engine in args.engines for layout in layouts]

    if args.pdf:
        for engine, layout in configs:
            label = configuration(engine, layout)
            try:
                outline, seconds = extract(args.pdf, engine, layout, args.placements_dir)
            except MissingPlacements as missing_file:
                print(f"{label}: skipped, no placement file {missing_file}")
                continue
            target = args.out / label / f"{args.pdf.stem}.md"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(outline.to_markdown(), encoding="utf-8")
            print(f"{label}: {seconds:.2f}s -> {target}")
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
    for engine, layout in configs:
        label = configuration(engine, layout)
        for document in documents:
            pdf = DOCS / f"{document}.pdf"
            truth = Outline.load(DOCS / f"{document.split('@')[0]}.gt.json")
            try:
                outline, seconds = extract(pdf, engine, layout, args.placements_dir)
                target = args.out / label
                target.mkdir(parents=True, exist_ok=True)
                outline.save(target / f"{document}.json")
                (target / f"{document}.md").write_text(outline.to_markdown(), encoding="utf-8")
                score = score_document(truth, outline)
                runs.append(Run(label, document, seconds, score))
                print(f"{label:18s} {document:28s} overall={score.overall:.2f}  {seconds:.2f}s")
            except MissingPlacements:
                runs.append(Run(label, document, 0.0, None, missing=True))
            except Exception as exc:  # keep going: one broken configuration must not stop the comparison
                runs.append(Run(label, document, 0.0, None, f"{type(exc).__name__}: {exc}"))
                print(f"{label:18s} {document:28s} ERROR {exc}")
                traceback.print_exc()

    skipped = sum(1 for r in runs if r.missing)
    if skipped:
        print(f"{skipped} runs skipped: no placement file (see report)")

    labels = [configuration(engine, layout) for engine, layout in configs]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "report.md").write_text(write_report(runs, labels, documents), encoding="utf-8")

    with (args.out / "scores.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["engine", "document", "metric", "value", "seconds"])
        for run in runs:
            if run.missing:
                continue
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
