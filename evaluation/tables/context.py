"""Score table context (fund, section, class, title) against hand-checked tables.

Usage::

    python -m evaluation.tables.context            # recommended configuration, all tables with a context
    python -m evaluation.tables.context --show     # also print what the program found

Ground truth: the ``context`` list in ``evaluation/tables/gt/*.json`` – the
texts that tell whose values these are, general to specific, e.g.
``["Vanguard ActiveLife Climate Aware 40-50% Equity Fund", "Performance
Comparative Table", "GBP Acc"]``.

Program side: for every row of the program's tables that lies inside the
checked table and has values, its context is ``Table.context`` (page
header, section headings, title) plus ``Table.row_context[row]`` (class and
section rows inside the table).

Score of a row: share of the expected items found in its context (an item is
found if one text contains the other, ignoring case, punctuation and
footnote markers). Score of a table: mean over its rows. ``complete`` is
the share of rows with every item found.

Context needs the whole document (the fund name may be printed pages
earlier), so each PDF is reconstructed in full once per configuration.
"""

import argparse
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from src.reconstruction.layout import load_and_attach, placements_path
from src.reconstruction.logical.builder import build_logical
from src.reconstruction.physical import reconstruct_document
from src.reconstruction.tables import load_structures, structures_path
from src.udm.geometry import BoundingBox
from src.udm.logical import LogicalDocument, Table
from src.udm.physical import TextFragment

from .score import GT_DIR, REPORTS

_NOISE = re.compile(r"[^\w%£$€ ]+")


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    text = re.sub(r"(?<=[a-z])\d+\b", "", text)  # glued footnote markers: "prices1"
    return " ".join(_NOISE.sub(" ", text).split())


def found(expected: str, context: list[str]) -> bool:
    e = normalise(expected)
    return any(e and c and (e in c or (len(c) >= 4 and c in e)) for c in map(normalise, context))


@dataclass(slots=True)
class ContextScore:
    name: str
    expected: list[str]
    rows: int
    score: float
    complete: float
    example: list[str]


def build(pdf: Path, layout: str, tables: str, style: bool, prefer_rules: bool
          ) -> tuple[LogicalDocument, dict[str, TextFragment]]:
    result = reconstruct_document(pdf)
    structures = None
    if layout != "none":
        load_and_attach(result.document, pdf, placements_path(pdf, layout))
        if tables != "alignment":
            structures = load_structures(pdf, structures_path(pdf, tables))
    logical = build_logical(result.document, use_placements=layout != "none", table_structures=structures,
                            style_headers=style, prefer_rules=prefer_rules)
    return logical, result.document.fragment_index()


def _rows_inside(table: Table, area: BoundingBox, fragments: dict[str, TextFragment]) -> list[int]:
    rows: dict[int, list[tuple[float, float]]] = {}
    valued: set[int] = set()
    for cell in table.cells:
        for ref in cell.source_references:
            box = fragments[ref].bbox if ref in fragments else None
            if box is not None:
                rows.setdefault(cell.row_index, []).append((box.center_x, box.center_y))
                if cell.column_index > 0:
                    valued.add(cell.row_index)
    inside: list[int] = []
    for row, points in rows.items():
        if row in table.header_rows or row not in valued:
            continue
        y = sum(p[1] for p in points) / len(points)
        if area.y0 - 2 <= y <= area.y1 + 2 and any(area.x0 <= p[0] <= area.x1 for p in points):
            inside.append(row)
    return sorted(inside)


def score_document(logical: LogicalDocument, fragments: dict[str, TextFragment],
                   metas: list[Path]) -> list[ContextScore]:
    tables = [e for e in logical.elements.values() if isinstance(e, Table)]
    scores: list[ContextScore] = []
    for meta_path in metas:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        expected = [str(item) for item in meta["context"]]
        area = BoundingBox(*meta["bbox"])
        page = int(meta["page"])
        row_scores: list[float] = []
        example: list[str] = []
        for table in tables:
            if page not in table.page_numbers:
                continue
            for row in _rows_inside(table, area, fragments):
                context = [e.text for e in table.context]
                if row < len(table.row_context):
                    context += [e.text for e in table.row_context[row]]
                row_scores.append(sum(found(item, context) for item in expected) / len(expected))
                if not example:
                    example = context
        rows = len(row_scores)
        scores.append(ContextScore(
            meta_path.stem, expected, rows,
            sum(row_scores) / rows if rows else 0.0,
            sum(1 for s in row_scores if s == 1.0) / rows if rows else 0.0,
            example,
        ))
    return scores


def checked_with_context() -> dict[str, list[Path]]:
    by_pdf: dict[str, list[Path]] = {}
    for path in sorted(GT_DIR.glob("*.json")):
        meta = json.loads(path.read_text(encoding="utf-8"))
        if meta.get("status") == "checked" and meta.get("context"):
            by_pdf.setdefault(str(meta["pdf"]), []).append(path)
    return by_pdf


def run(layout: str = "heron", tables: str = "tatr", style: bool = False, prefer_rules: bool = True
        ) -> list[ContextScore]:
    scores: list[ContextScore] = []
    for pdf_name, metas in checked_with_context().items():
        logical, fragments = build(REPORTS / pdf_name, layout, tables, style, prefer_rules)
        scores += score_document(logical, fragments, metas)
    return scores


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--layout", choices=["heron", "none"], default="heron")
    parser.add_argument("--tables", dest="grid", choices=["alignment", "tatr"], default="tatr")
    parser.add_argument("--style-headers", action="store_true")
    parser.add_argument("--no-prefer-rules", action="store_true", help="use TATR also for tables with a drawn grid")
    parser.add_argument("--show", action="store_true", help="print the context found for the first row")
    args = parser.parse_args()
    if args.grid != "alignment" and args.layout != "heron":
        raise SystemExit("--tables tatr works inside table placements: use --layout heron")

    scores = run(args.layout, args.grid, args.style_headers, not args.no_prefer_rules)
    if not scores:
        raise SystemExit("No checked table has a 'context' list yet.")
    print(f"{'table':14s} {'rows':>4s} {'score':>6s} {'complete':>8s}")
    for s in scores:
        print(f"{s.name:14s} {s.rows:4d} {s.score:6.2f} {s.complete:8.2f}")
        if args.show:
            print(f"    expected: {s.expected}")
            print(f"    found:    {s.example}")
    rows = sum(s.rows for s in scores)
    mean = sum(s.score * s.rows for s in scores) / rows if rows else 0.0
    complete = sum(s.complete * s.rows for s in scores) / rows if rows else 0.0
    print(f"{'TOTAL (rows)':14s} {rows:4d} {mean:6.2f} {complete:8.2f}")


if __name__ == "__main__":
    main()
