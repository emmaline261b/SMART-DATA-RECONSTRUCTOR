"""Score table reconstruction against hand-checked tables.

Usage::

    python -m evaluation.tables.score                 # all checked tables, current table builder
    python -m evaluation.tables.score --all           # also tables still marked "draft"
    python -m evaluation.tables.score --tables tatr   # grids from the table-structure model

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
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.reconstruction.layout import load_and_attach, placements_path
from src.reconstruction.logical.builder import build_logical
from src.reconstruction.physical import ReconstructionOptions, reconstruct_document
from src.reconstruction.tables import load_structures, structures_path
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

    return {triple for _, triple in row_triples(grid, header_rows)}


def row_triples(grid: list[list[str]], header_rows: int) -> list[tuple[int, Triple]]:
    """Triples with the index of the grid row they come from."""

    if not grid:
        return []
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

    # A header cell spanning rows ("^" below it) counts once in its column.
    headers = [
        normalise(" ".join(resolved[r][c] for r in range(min(header_rows, len(resolved)))
                           if resolved[r][c] and rows[r][c] != "^"))
        for c in range(width)
    ]
    result: list[tuple[int, Triple]] = []
    for r in range(header_rows, len(resolved)):
        label = normalise(resolved[r][0], label=True)
        for c in range(1, width):
            if rows[r][c] in ("<", "^"):
                continue  # a merged cell counts once
            value = normalise(resolved[r][c])
            if value:
                result.append((r, (label, headers[c], value)))
    return result


@dataclass(slots=True)
class TableScore:
    name: str
    gt: int
    predicted: int
    matched: int
    value_recall: float
    truth: set[Triple] = field(default_factory=set[Triple])
    found: set[Triple] = field(default_factory=set[Triple])
    missing: list[Triple] = field(default_factory=list[Triple])
    extra: list[Triple] = field(default_factory=list[Triple])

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


def predicted_triples(pdf: Path, page: int, area: BoundingBox | None, use_placements: bool,
                      tables: str = "alignment", style_headers: bool = False,
                      prefer_rules: bool = False) -> set[Triple]:
    """Triples of the tables built on ``page`` whose rows lie inside ``area``.

    Rows are selected one by one, so a table the program built across two
    hand-checked tables (e.g. two share classes under one printed header)
    is split between them. Each row keeps the column headers of the table
    it was built in: a row whose table has no header row gets empty
    column headers and its values count as wrong.
    """

    from .drafts import table_grid

    result = reconstruct_document(pdf, options=ReconstructionOptions(page_numbers=(page,)))
    if use_placements:
        load_and_attach(result.document, pdf, placements_path(pdf, "heron"))
    structures = None
    if tables != "alignment":
        path = structures_path(pdf, tables)
        if not path.exists():
            raise SystemExit(f"No table structures {path}: run python -m src.reconstruction.tables.detect first")
        structures = load_structures(pdf, path)
    logical = build_logical(result.document, use_placements=use_placements, table_structures=structures,
                            style_headers=style_headers, prefer_rules=prefer_rules)
    fragments = result.document.fragment_index()

    found: set[Triple] = set()
    for element in logical.elements.values():
        if not isinstance(element, Table):
            continue
        centres: dict[int, list[float]] = {}
        for cell in element.cells:
            for ref in cell.source_references:
                box = fragments[ref].bbox if ref in fragments else None
                if box is not None:
                    centres.setdefault(cell.row_index, []).append(box.center_y)
        grid = table_grid(element, fragments)
        for row, triple in row_triples(grid, len(element.header_rows)):
            ys = centres.get(row)
            if area is None or (ys and area.y0 - 2 <= sum(ys) / len(ys) <= area.y1 + 2
                                and any(area.x0 <= x <= area.x1 for x in _row_xs(element, row, fragments))):
                found.add(triple)
    return found


def _row_xs(table: Table, row: int, fragments: dict[str, Any]) -> list[float]:
    return [fragments[ref].bbox.center_x for cell in table.cells if cell.row_index == row
            for ref in cell.source_references if ref in fragments and fragments[ref].bbox is not None]


def page_text(pdf: Path, page: int) -> str:
    result = reconstruct_document(pdf, options=ReconstructionOptions(page_numbers=(page,)))
    fragments = result.document.fragment_index()
    return normalise(resolve_text(list(fragments), fragments))


def score_table(meta_path: Path, use_placements: bool, tables: str = "alignment",
                style_headers: bool = False, prefer_rules: bool = False) -> TableScore:
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    with meta_path.with_suffix(".csv").open(encoding="utf-8", newline="") as handle:
        gt_grid = [row for row in csv.reader(handle)]
    gt = triples(gt_grid, int(meta["header_rows"]))

    pdf = REPORTS / meta["pdf"]
    area = BoundingBox(*meta["bbox"]) if meta.get("bbox") else None
    predicted = predicted_triples(pdf, int(meta["page"]), area, use_placements, tables, style_headers, prefer_rules)

    values = {value for _, _, value in gt}
    on_page = page_text(pdf, int(meta["page"]))
    found = sum(1 for value in values if value in on_page)
    score = TableScore(meta_path.stem, len(gt), len(predicted), len(gt & predicted),
                       found / len(values) if values else 1.0)
    score.truth, score.found = gt, predicted
    score.missing = sorted(gt - predicted)
    score.extra = sorted(predicted - gt)
    return score


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--all", action="store_true", help="include tables whose status is still 'draft'")
    parser.add_argument("--layout", choices=["heron", "none"], default="heron")
    parser.add_argument("--tables", dest="grid", choices=["alignment", "tatr"], default="alignment",
                        help="how grids are built inside table placements (tatr needs --layout heron)")
    parser.add_argument("--style-headers", action="store_true",
                        help="let typography (colour, weight) decide table header rows where it can")
    parser.add_argument("--diff", action="store_true", help="list wrong triples: '-' expected, '+' produced")
    parser.add_argument("tables", nargs="*", help="table names or prefixes (default: all)")
    args = parser.parse_args()

    metas = sorted(
        p for p in GT_DIR.glob("*.json")
        if (args.all or json.loads(p.read_text(encoding="utf-8")).get("status") == "checked")
        and (not args.tables or any(p.stem.startswith(t) for t in args.tables))
    )
    if not metas:
        raise SystemExit("No checked tables (status 'checked' in the JSON). Use --all to score drafts.")

    if args.grid != "alignment" and args.layout != "heron":
        raise SystemExit("--tables tatr works inside table placements: use --layout heron")
    scores = [score_table(path, args.layout == "heron", args.grid, args.style_headers) for path in metas]
    print(f"{'table':16s} {'gt':>4s} {'pred':>5s} {'ok':>4s}  {'P':>5s} {'R':>5s} {'F1':>5s}  values")
    for s in scores:
        print(f"{s.name:16s} {s.gt:4d} {s.predicted:5d} {s.matched:4d}  "
              f"{s.precision:5.2f} {s.recall:5.2f} {s.f1:5.2f}  {s.value_recall:5.2f}")
    if args.diff:
        for s in scores:
            if s.missing or s.extra:
                print(f"\n== {s.name}")
                for sign, items in (("-", s.missing), ("+", s.extra)):
                    for label, header, value in items:
                        print(f"  {sign} {label!r:55.55s} | {header!r:45.45s} | {value}")
        print()
    gt = sum(s.gt for s in scores)
    predicted = sum(s.predicted for s in scores)
    matched = sum(s.matched for s in scores)
    f1 = 2 * matched / (gt + predicted) if gt + predicted else 1.0
    print(f"{'TOTAL (micro)':16s} {gt:4d} {predicted:5d} {matched:4d}  "
          f"{matched / predicted if predicted else 0:5.2f} {matched / gt if gt else 0:5.2f} {f1:5.2f}")


if __name__ == "__main__":
    main()
