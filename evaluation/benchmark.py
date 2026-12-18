"""One benchmark of all configurations, for reports.

Usage::

    python -m evaluation.benchmark                      # everything
    python -m evaluation.benchmark --skip-structure     # report tables only (fast)

Configurations (what decides the structure):

========================  ===========  ==================  ===================
id                        layout       table grid          header rows
========================  ===========  ==================  ===================
``rules``                 heuristics   text alignment      first-row rules
``rules+style``           heuristics   text alignment      + typography
``heron``                 Heron model  text alignment      first-row rules
``heron+style``           Heron model  text alignment      + typography
``heron+tatr``            Heron model  TATR model          TATR
``heron+tatr+style``      Heron model  TATR model          + typography
``heron+lines+tatr``      Heron model  drawn grid if any,  TATR
                                       else TATR
========================  ===========  ==================  ===================

``rules`` uses no AI model at all. Text always comes from the PDF (pdfplumber).

Test sets:

1. **Report tables** – tables from real annual reports checked by hand
   (``evaluation/tables/gt``). Measures what a value extractor needs:
   * ``full``   – value in the right row *and* under the right column header (period),
   * ``row``    – value next to the right row label,
   * ``column`` – value under the right column header.
2. **Document structure** – the generated corpus with ground truth from DOCX
   (``evaluation/corpus/docs``): headings, paragraphs, lists, tables,
   page headers/footers, table of contents; originals and robustness variants
   (rotated pages, shifted crop box, fonts without ToUnicode).

Model output is read from stored files (``*.placements.heron.json``,
``*.tables.tatr.json``) – create them on a GPU with the ``detect`` commands.
A configuration whose files are missing for a document is skipped for that
document and the report says so.

3. **Table context** – for report tables with an expected ``context``
   (fund, section, class, title): share of it found for every row.

Results go to ``outputs/benchmark/``: ``benchmark.md`` (read this),
``tables.csv``, ``structure.csv``, ``benchmark.json``.
"""

import argparse
import csv
import json
import platform
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .compare import DOCS, METRICS, MissingPlacements, extract, variant_of
from .metrics import score_document
from .outline import Outline
from .tables.context import ContextScore, checked_with_context as context_tables, run as run_context_scores
from .tables.score import GT_DIR, TableScore, score_table

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "benchmark"


@dataclass(frozen=True, slots=True)
class Config:
    id: str
    name: str
    layout: str  # none | heron
    tables: str  # alignment | tatr
    style: bool
    models: str
    prefer_rules: bool = False


CONFIGS = [
    Config("rules", "No AI (rules only)", "none", "alignment", False, "none"),
    Config("rules+style", "No AI + typography", "none", "alignment", True, "none"),
    Config("heron", "Layout model", "heron", "alignment", False, "Heron"),
    Config("heron+style", "Layout model + typography", "heron", "alignment", True, "Heron"),
    Config("heron+tatr", "Layout + table model", "heron", "tatr", False, "Heron, TATR"),
    Config("heron+tatr+style", "Layout + table model + typography", "heron", "tatr", True, "Heron, TATR"),
    Config("heron+lines+tatr", "Layout + drawn grid, else table model", "heron", "tatr", False, "Heron, TATR", True),
]

# Measured on the development GPU (RTX 5060 Ti 16 GB), including page rendering.
MODEL_COST = {
    "Heron": "Docling Heron layout model (RT-DETRv2, ~43M parameters, Apache-2.0): ~30 ms per page, ~290 MiB VRAM",
    "TATR": "Table Transformer v1.1 structure model (~29M parameters, MIT): ~20 ms per table",
}

STRUCTURE_METRICS = ["heading_f1", "heading_level", "hierarchy", "paragraph_f1", "list_f1",
                     "table_f1", "table_cells", "furniture_f1", "toc_f1", "text_f1", "reading_order"]


# ---------------------------------------------------------------- report tables


@dataclass(slots=True)
class Counts:
    truth: int = 0
    found: int = 0
    matched: int = 0

    def add(self, truth: set[object], found: set[object]) -> None:
        self.truth += len(truth)
        self.found += len(found)
        self.matched += len(truth & found)

    @property
    def f1(self) -> float:
        total = self.truth + self.found
        return 2 * self.matched / total if total else 1.0

    @property
    def precision(self) -> float:
        return self.matched / self.found if self.found else 0.0

    @property
    def recall(self) -> float:
        return self.matched / self.truth if self.truth else 0.0


def table_metrics(score: TableScore) -> dict[str, tuple[set[object], set[object]]]:
    return {
        "full": (set(score.truth), set(score.found)),
        "row": ({(label, value) for label, _, value in score.truth}, {(label, value) for label, _, value in score.found}),
        "column": ({(header, value) for _, header, value in score.truth},
                   {(header, value) for _, header, value in score.found}),
    }


def run_tables(configs: list[Config]) -> tuple[list[dict[str, object]], dict[str, dict[str, Counts]]]:
    metas = sorted(p for p in GT_DIR.glob("*.json")
                   if json.loads(p.read_text(encoding="utf-8")).get("status") == "checked")
    rows: list[dict[str, object]] = []
    totals: dict[str, dict[str, Counts]] = {}
    for config in configs:
        groups: dict[str, Counts] = defaultdict(Counts)
        started = time.perf_counter()
        for meta in metas:
            report = json.loads(meta.read_text(encoding="utf-8"))["pdf"].removesuffix(".pdf")
            score = score_table(meta, config.layout == "heron", config.tables, config.style, config.prefer_rules)
            metrics = table_metrics(score)
            for name, (truth, found) in metrics.items():
                groups[name].add(truth, found)
                if name == "full":
                    groups[f"full:{report}"].add(truth, found)
            row: dict[str, object] = {"config": config.id, "table": meta.stem, "report": report,
                                      "values": score.gt, "value_recall": round(score.value_recall, 4)}
            for name, (truth, found) in metrics.items():
                counts = Counts()
                counts.add(truth, found)
                row[f"{name}_f1"] = round(counts.f1, 4)
            rows.append(row)
        totals[config.id] = dict(groups)
        print(f"tables     {config.id:18s} full F1 {groups['full'].f1:.2f}  ({time.perf_counter() - started:.0f}s)")
    return rows, totals


# ---------------------------------------------------------------- document structure


def page_count(pdf: Path) -> int:
    import pypdfium2 as pdfium  # pyright: ignore[reportMissingTypeStubs]

    document: Any = pdfium.PdfDocument(str(pdf))
    try:
        return max(len(document), 1)
    finally:
        document.close()


def run_structure(configs: list[Config]) -> list[dict[str, object]]:
    documents = sorted(p.stem for p in DOCS.glob("*.pdf") if (DOCS / f"{p.stem.split('@')[0]}.gt.json").exists())
    rows: list[dict[str, object]] = []
    for config in configs:
        done = skipped = 0
        for document in documents:
            pdf = DOCS / f"{document}.pdf"
            truth = Outline.load(DOCS / f"{document.split('@')[0]}.gt.json")
            row: dict[str, object] = {"config": config.id, "document": document, "variant": variant_of(document)}
            try:
                outline, seconds = extract(pdf, "pdfplumber", config.layout, tables=config.tables,
                                           style_headers=config.style, prefer_rules=config.prefer_rules)
            except MissingPlacements as missing:
                row["missing"] = Path(str(missing)).name
                rows.append(row)
                skipped += 1
                continue
            score = score_document(truth, outline)
            row.update({"pages": page_count(pdf), "seconds": round(seconds, 4),
                        "overall": round(score.overall, 4)})
            row.update({m: (None if score.metrics.get(m) is None else round(score.metrics[m] or 0.0, 4))
                        for m in METRICS})
            rows.append(row)
            done += 1
        print(f"structure  {config.id:18s} {done} documents" + (f", {skipped} skipped (no model files)" if skipped else ""))
    return rows


# ---------------------------------------------------------------- table context


def run_context(configs: list[Config]) -> dict[str, list[ContextScore]]:
    results: dict[str, list[ContextScore]] = {}
    if not context_tables():
        print("context    no checked table has a 'context' list – skipped")
        return results
    for config in configs:
        started = time.perf_counter()
        scores = run_context_scores(config.layout, config.tables, config.style, config.prefer_rules)
        results[config.id] = scores
        rows = sum(s.rows for s in scores)
        mean = sum(s.score * s.rows for s in scores) / rows if rows else 0.0
        print(f"context    {config.id:18s} score {mean:.2f}  ({time.perf_counter() - started:.0f}s)")
    return results


# ---------------------------------------------------------------- report


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _f(value: float | None) -> str:
    return "–" if value is None else f"{value:.2f}"


def _bold_best(cells: list[float | None]) -> list[str]:
    present = [c for c in cells if c is not None]
    best = max(present) if present and max(present) - min(present) > 1e-9 else None  # no bold when all equal
    return [("**" + _f(c) + "**") if c is not None and best is not None and abs(c - best) < 1e-9 else _f(c)
            for c in cells]


def write_report(configs: list[Config], table_totals: dict[str, dict[str, Counts]] | None,
                 table_rows: list[dict[str, object]], structure_rows: list[dict[str, object]],
                 context: dict[str, list[ContextScore]] | None = None) -> str:
    lines: list[str] = ["# Smart Data Reconstructor – benchmark", ""]
    lines.append(f"Generated {time.strftime('%Y-%m-%d %H:%M')} on {platform.platform()} (Python {platform.python_version()}).")
    lines.append("Text from the PDF with pdfplumber in every configuration; models run locally, no external services.")
    lines += ["", "## Configurations", "", "| id | name | AI models |", "| --- | --- | --- |"]
    lines += [f"| `{c.id}` | {c.name} | {c.models} |" for c in configs]
    lines += ["", "Model cost (measured on the development GPU):", ""]
    lines += [f"* {text}" for text in MODEL_COST.values()]

    if table_totals:
        tables = sorted({str(r["table"]) for r in table_rows})
        reports = sorted({str(r["report"]) for r in table_rows})
        values = sum(int(r["values"]) for r in table_rows if r["config"] == configs[0].id)  # type: ignore[arg-type]
        lines += ["", "## 1. Tables from real annual reports", "",
                  f"{len(tables)} tables from {len(reports)} reports ({', '.join(reports)}), {values} values, checked by hand.",
                  "A value counts as correct only if it is in the right row and under the right column header (period).", ""]
        header = "| configuration | full F1 | precision | recall | row F1 | column F1 | " + " | ".join(f"{r} F1" for r in reports) + " |"
        lines += [header, "|" + " --- |" * (6 + len(reports))]
        columns: list[list[float | None]] = []
        for c in configs:
            t = table_totals.get(c.id)
            if t is None:
                columns.append([None] * (5 + len(reports)))
                continue
            columns.append([t["full"].f1, t["full"].precision, t["full"].recall, t["row"].f1, t["column"].f1]
                           + [t[f"full:{r}"].f1 if f"full:{r}" in t else None for r in reports])
        by_metric = list(zip(*columns, strict=True))
        bolded = [_bold_best(list(m)) for m in by_metric]
        for i, c in enumerate(configs):
            lines.append(f"| {c.name} | " + " | ".join(b[i] for b in bolded) + " |")

        lines += ["", "Per table (full F1):", ""]
        lines += ["| table | values | " + " | ".join(c.id for c in configs) + " |", "|" + " --- |" * (2 + len(configs))]
        index = {(str(r["config"]), str(r["table"])): r for r in table_rows}
        for table in tables:
            first = index.get((configs[0].id, table))
            cells = [float(index[(c.id, table)]["full_f1"]) if (c.id, table) in index else None for c in configs]  # type: ignore[arg-type]
            lines.append(f"| {table} | {first['values'] if first else ''} | " + " | ".join(_bold_best(cells)) + " |")

    if structure_rows:
        done = [r for r in structure_rows if "missing" not in r]
        lines += ["", "## 2. Document structure (generated corpus, ground truth from DOCX)", ""]
        for originals, title in ((True, "Original documents"),
                                 (False, "Robustness variants (rotated, shifted, no ToUnicode)")):
            group = [r for r in done if (str(r["variant"]) == "original") == originals]
            if not group:
                continue
            ran = {c.id: {str(r["document"]) for r in group if r["config"] == c.id} for c in configs}
            active = [c for c in configs if ran[c.id]]
            common: set[str] = set(ran[active[0].id]) if active else set[str]()
            for c in active[1:]:
                common &= ran[c.id]
            lines += [f"### {title}", "", f"{len(common)} documents run by every configuration listed.", ""]
            shown = ["overall", *STRUCTURE_METRICS, "ms/page"]
            lines += ["| configuration | " + " | ".join(shown) + " |", "|" + " --- |" * (1 + len(shown))]
            columns = []
            for c in active:
                rows = [r for r in group if r["config"] == c.id and r["document"] in common]
                column: list[float | None] = []
                for metric in shown[:-1]:
                    column.append(_mean([float(r[metric]) for r in rows if r.get(metric) is not None]))  # type: ignore[arg-type]
                pages = sum(int(r["pages"]) for r in rows)  # type: ignore[arg-type]
                column.append(1000 * sum(float(r["seconds"]) for r in rows) / pages if pages else None)  # type: ignore[arg-type]
                columns.append(column)
            by_metric = list(zip(*columns, strict=True)) if columns else []
            bolded = [_bold_best(list(m)) for m in by_metric[:-1]] + ([[_f(v) for v in by_metric[-1]]] if by_metric else [])
            for i, c in enumerate(active):
                lines.append(f"| {c.name} | " + " | ".join(b[i] for b in bolded) + " |")
            if active:
                reference = [r for r in group if r["config"] == active[0].id and r["document"] in common]
                counts = [str(sum(1 for r in reference if metric == "overall" or r.get(metric) is not None))
                          for metric in shown[:-1]]
                lines.append("| *documents with this element* | " + " | ".join(counts) + " | |")
            missing = [c.id for c in configs if not ran[c.id]]
            if missing:
                lines += ["", f"Not run (model files missing): {', '.join(missing)}."]
            lines.append("")
        lines += ["ms/page: text extraction and structure building on the CPU, model inference excluded (stored)."]

    if context:
        first = next(iter(context.values()))
        lines += ["", "## 3. Table context (fund, section, class, title)", "",
                  f"{len(first)} hand-checked tables with an expected context; every table row is checked. "
                  "Score = share of the expected items found in the row's context; complete = rows with all items found.",
                  "", "| configuration | score | complete rows | rows |", "| --- | --- | --- | --- |"]
        context_cells: list[list[float | None]] = []
        context_rows: list[int] = []
        for c in configs:
            scores = context.get(c.id, [])
            total = sum(x.rows for x in scores)
            context_rows.append(total)
            context_cells.append([sum(x.score * x.rows for x in scores) / total if total else None,
                                  sum(x.complete * x.rows for x in scores) / total if total else None])
        context_bold = [_bold_best([cell[i] for cell in context_cells]) for i in range(2)]
        for i, c in enumerate(configs):
            lines.append(f"| {c.name} | {context_bold[0][i]} | {context_bold[1][i]} | {context_rows[i]} |")
        lines += ["", "Context needs the whole document; each report is reconstructed in full per configuration."]

    lines += ["", "## How to read", "",
              "* Variants without ToUnicode have fonts whose text cannot be decoded from the PDF; recovering it needs OCR,"
              " which is out of scope, so text-based scores drop for every configuration.",
              "* F1 = harmonic mean of precision (what the program produced is right) and recall (what is in the document was found).",
              "* Bold = best value in the column (table) or row (per table).",
              "* The report-table set is small; treat differences of a few points as noise.", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--configs", nargs="*", choices=[c.id for c in CONFIGS], help="default: all")
    parser.add_argument("--skip-tables", action="store_true")
    parser.add_argument("--skip-structure", action="store_true")
    parser.add_argument("--skip-context", action="store_true")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()

    configs = [c for c in CONFIGS if not args.configs or c.id in args.configs]
    table_rows: list[dict[str, object]] = []
    table_totals: dict[str, dict[str, Counts]] | None = None
    structure_rows: list[dict[str, object]] = []
    if not args.skip_tables:
        table_rows, table_totals = run_tables(configs)
    if not args.skip_structure:
        structure_rows = run_structure(configs)
    context: dict[str, list[ContextScore]] = {} if args.skip_context else run_context(configs)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "benchmark.md").write_text(write_report(configs, table_totals, table_rows, structure_rows, context),
                                           encoding="utf-8")
    for name, rows in (("tables.csv", table_rows), ("structure.csv", structure_rows)):
        if rows:
            fields = list(dict.fromkeys(key for row in rows for key in row))
            with (args.out / name).open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
    summary = {
        "configs": [{"id": c.id, "name": c.name, "layout": c.layout, "tables": c.tables, "style": c.style,
                     "prefer_rules": c.prefer_rules, "models": c.models} for c in configs],
        "tables": {cid: {k: {"truth": v.truth, "found": v.found, "matched": v.matched, "f1": round(v.f1, 4)}
                         for k, v in groups.items()} for cid, groups in (table_totals or {}).items()},
        "context": {cid: [{"table": x.name, "rows": x.rows, "score": round(x.score, 4), "complete": round(x.complete, 4)}
                          for x in scores] for cid, scores in context.items()},
    }
    (args.out / "benchmark.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(f"\nReport: {args.out / 'benchmark.md'}")


if __name__ == "__main__":
    main()
