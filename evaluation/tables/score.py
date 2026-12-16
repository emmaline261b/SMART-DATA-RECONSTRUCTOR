"""Score table reconstruction against hand-checked tables.

Usage::

    python -m evaluation.tables.score                 # all checked tables, current table builder
    python -m evaluation.tables.score --all           # also tables still marked "draft"

Metric: every value cell becomes a triple

    (row label, column header, value)

* row label     – text of the first column of the row,
* column header – texts of the header rows above the column, joined
  (a merged header cell counts for every column it covers),
* value         – the cell text.

Triples are compared as sets per table (normalised: case, whitespace,
quotes, trailing footnote markers such as "*", "2" or "*2" on labels).
This checks exactly what a value extractor needs: is each value attached
to the right row and the right column (period)? It does not care whether
the layout model split one table into several parts, as long as every
part knows its column headers.

``value_recall`` counts values found anywhere on the page, so a low triple
score with a high value recall means a structure problem, not a text one.
"""

import argparse
import csv
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from src.reconstruction.layout import load_and_attach, placements_path
from src.reconstruction.logical.builder import build_logical
from src.reconstruction.physical import ReconstructionOptions, reconstruct_document
from src.udm.geometry import BoundingBox
from src.udm.logical import Table
from src.udm.text import resolve_text

GT_DIR = Path(__file__).resolve().parent / "gt"
REPORTS = Path(__file__).resolve().parents[2] / "data" / "reports"

_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " "})
_FOOTNOTE = re.compile(r"(?:\*+\d*|\d{1,2}\*?|\*+)(?:\s*[,*]\s*\d{1,2})*:?$")

type Triple = tuple[str, str, str]


def normalise(text: str, *, label: bool = False) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_QUOTES).lower()
    text = " ".join(text.split())
    if label:
        # "Operating Charges*2" / "Distributions3" -> footnote markers dropped.
        # Only glued markers right after a letter or ")" are removed, so
        # labels ending in a number ("Class 2") keep it when spaced.
        text = re.sub(r"^\*+\s*", "", text)  # leading "*" refers to a footnote
        text = re.sub(r"(?<=[a-z):])" + _FOOTNOTE.pattern, "", text).strip(" :")
    return text


def triples(grid: list[list[str]], header_rows: int) -> set[Triple]:
    """Triples of a grid that uses the CSV conventions ('<' and '^')."""

    if not grid:
        return set()
    width = max(len(row) for row in grid)
    rows = [row + [""] * (width - len(row)) for row in grid]

    # Resolve merges so that every covered cell carries the merged text.
    resolved = [list(row) for row in rows]
    for r, row in enumerate(resolved):
        for c, value in enumerate(row):
            if value == "<":
                resolved[r][c] = resolved[r][c - 1] if c > 0 else ""
            elif value == "^":
                resolved[r][c] = resolved[r - 1][c] if r > 0 else ""

    headers = [
        normalise(" ".join(resolved[r][c] for r in range(min(header_rows, len(resolved))) if resolved[r][c]))
        for c in range(width)
    ]
    result: set[Triple] = set()
    for r in range(header_rows, len(resolved)):
        label = normalise(resolved[r][0], label=True)
        for c in range(1, width):
            if rows[r][c] in ("<", "^"):
                continue  # a merged cell counts once
            value = normalise(resolved[r][c])
            if value:
                result.add((label, headers[c], value))
    return result


@dataclass(slots=True)
class TableScore:
    name: str
    gt: int
    predicted: int
    matched: int
    value_recall: float

    @property
    def precision(self) -> float:
        return self.matched / self.predicted if self.predicted else 0.0

    @property
    def recall(self) -> float:
        return self.matched / self.gt if self.gt else 0.0

    @property
    def f1(self) -> float:
        total = self.gt + self.predicted
        return 2 * self.matched / total if total else 1.0


def predicted_grids(pdf: Path, page: int, area: BoundingBox | None, use_placements: bool) -> list[tuple[list[list[str]], int]]:
    """Grids (CSV conventions) and header-row counts of tables built on ``page``
    that overlap ``area``."""

    from .drafts import table_grid

    result = reconstruct_document(pdf, options=ReconstructionOptions(page_numbers=(page,)))
    if use_placements:
        load_and_attach(result.document, pdf, placements_path(pdf, "heron"))
    logical = build_logical(result.document, use_placements=use_placements)
    fragments = result.document.fragment_index()

    grids: list[tuple[list[list[str]], int]] = []
    for element in logical.elements.values():
        if not isinstance(element, Table):
            continue
        boxes = [fragments[ref].bbox for cell in element.cells for ref in cell.source_references
                 if ref in fragments and fragments[ref].bbox is not None]
        if area is not None and boxes:
            cx = sum(b.center_x for b in boxes if b) / len(boxes)
            cy = sum(b.center_y for b in boxes if b) / len(boxes)
            if not area.contains_point(cx, cy, 10):
                continue
        grids.append((table_grid(element, fragments), len(element.header_rows)))
    return grids


def page_text(pdf: Path, page: int) -> str:
    result = reconstruct_document(pdf, options=ReconstructionOptions(page_numbers=(page,)))
    fragments = result.document.fragment_index()
    return normalise(resolve_text(list(fragments), fragments))


def score_table(meta_path: Path, use_placements: bool) -> TableScore:
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    with meta_path.with_suffix(".csv").open(encoding="utf-8", newline="") as handle:
        gt_grid = [row for row in csv.reader(handle)]
    gt = triples(gt_grid, int(meta["header_rows"]))

    pdf = REPORTS / meta["pdf"]
    area = BoundingBox(*meta["bbox"]) if meta.get("bbox") else None
    predicted: set[Triple] = set()
    for grid, header_rows in predicted_grids(pdf, int(meta["page"]), area, use_placements):
        predicted |= triples(grid, header_rows)

    values = {value for _, _, value in gt}
    on_page = page_text(pdf, int(meta["page"]))
    found = sum(1 for value in values if value in on_page)
    return TableScore(meta_path.stem, len(gt), len(predicted), len(gt & predicted),
                      found / len(values) if values else 1.0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--all", action="store_true", help="include tables whose status is still 'draft'")
    parser.add_argument("--layout", choices=["heron", "none"], default="heron")
    parser.add_argument("tables", nargs="*", help="table names or prefixes (default: all)")
    args = parser.parse_args()

    metas = sorted(
        p for p in GT_DIR.glob("*.json")
        if (args.all or json.loads(p.read_text(encoding="utf-8")).get("status") == "checked")
        and (not args.tables or any(p.stem.startswith(t) for t in args.tables))
    )
    if not metas:
        raise SystemExit("No checked tables (status 'checked' in the JSON). Use --all to score drafts.")

    scores = [score_table(path, args.layout == "heron") for path in metas]
    print(f"{'table':16s} {'gt':>4s} {'pred':>5s} {'ok':>4s}  {'P':>5s} {'R':>5s} {'F1':>5s}  values")
    for s in scores:
        print(f"{s.name:16s} {s.gt:4d} {s.predicted:5d} {s.matched:4d}  "
              f"{s.precision:5.2f} {s.recall:5.2f} {s.f1:5.2f}  {s.value_recall:5.2f}")
    gt = sum(s.gt for s in scores)
    predicted = sum(s.predicted for s in scores)
    matched = sum(s.matched for s in scores)
    f1 = 2 * matched / (gt + predicted) if gt + predicted else 1.0
    print(f"{'TOTAL (micro)':16s} {gt:4d} {predicted:5d} {matched:4d}  "
          f"{matched / predicted if predicted else 0:5.2f} {matched / gt if gt else 0:5.2f} {f1:5.2f}")


if __name__ == "__main__":
    main()
