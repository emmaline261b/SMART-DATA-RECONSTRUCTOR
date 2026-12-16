"""Create draft table ground truth to be corrected by hand.

Usage::

    python -m evaluation.tables.drafts data/reports/VG.pdf --pages 11 12

For every table found on the given pages (layout model placements + the
current table builder) three files are written to ``evaluation/tables/gt``:

* ``<pdf>_p<page>_t<k>.csv``  – the table grid (edit this)
* ``<pdf>_p<page>_t<k>.png``  – the table as it looks in the PDF
* ``<pdf>_p<page>_t<k>.json`` – metadata (edit ``header_rows``, ``status``)

CSV conventions (one CSV row = one table row):

* write each cell's text as printed (numbers exactly as in the PDF,
  e.g. ``(£0.53)`` or ``1,008,693``);
* a merged cell: text in its top-left cell, ``<`` in cells merged with the
  cell on the left, ``^`` in cells merged with the cell above;
* an empty cell: leave it empty.

In the JSON set ``header_rows`` to the number of rows at the top that are
column headers (e.g. 2 for "For the Year Ended" / "31 October 2025") and
``status`` to ``"checked"`` once the CSV matches the PDF. If the layout model
split one visual table into several, merge them into one CSV and delete
the others.
"""

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium  # pyright: ignore[reportMissingTypeStubs]

from src.reconstruction.layout import load_and_attach, placements_path
from src.reconstruction.logical.builder import build_logical
from src.reconstruction.physical import ReconstructionOptions, reconstruct_document
from src.udm.logical import Table
from src.udm.text import resolve_text

GT_DIR = Path(__file__).resolve().parent / "gt"
SCALE = 2.0
MARGIN = 8.0  # pt around the table in the picture


def table_grid(table: Table, fragments: dict[str, Any]) -> list[list[str]]:
    grid = [["" for _ in range(table.column_count)] for _ in range(table.row_count)]
    for cell in table.cells:
        for r in range(cell.row_index, min(cell.row_index + cell.row_span, table.row_count)):
            for c in range(cell.column_index, min(cell.column_index + cell.column_span, table.column_count)):
                if r == cell.row_index and c == cell.column_index:
                    grid[r][c] = resolve_text(cell.source_references, fragments)
                elif r == cell.row_index:
                    grid[r][c] = "<"
                else:
                    grid[r][c] = "^"
    return grid


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--pages", nargs="+", type=int, required=True)
    parser.add_argument("--out", type=Path, default=GT_DIR)
    parser.add_argument("--force", action="store_true", help="overwrite existing files (also checked ones!)")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    document: Any = pdfium.PdfDocument(str(args.pdf))
    try:
        for page_number in args.pages:
            result = reconstruct_document(args.pdf, options=ReconstructionOptions(page_numbers=(page_number,)))
            load_and_attach(result.document, args.pdf, placements_path(args.pdf, "heron"))
            logical = build_logical(result.document)
            fragments = result.document.fragment_index()
            placements = {p.id: p for p in result.document.pages[0].layout_placements}

            tables = [e for e in logical.elements.values() if isinstance(e, Table)]
            page: Any = document[page_number - 1]
            try:
                image = page.render(scale=SCALE).to_pil()
            finally:
                page.close()

            for index, table in enumerate(tables, start=1):
                stem = f"{args.pdf.stem}_p{page_number}_t{index}"
                csv_path = args.out / f"{stem}.csv"
                meta_path = args.out / f"{stem}.json"
                if meta_path.exists() and not args.force:
                    print(f"{stem}: exists, skipped")
                    continue

                with csv_path.open("w", newline="", encoding="utf-8") as handle:
                    csv.writer(handle).writerows(table_grid(table, fragments))

                placement = placements.get(table.placement_id or "")
                if placement is not None:
                    box = placement.bbox
                    crop = (
                        max(0, int((box.x0 - MARGIN) * SCALE)), max(0, int((box.y0 - MARGIN) * SCALE)),
                        min(image.width, int((box.x1 + MARGIN) * SCALE)), min(image.height, int((box.y1 + MARGIN) * SCALE)),
                    )
                    image.crop(crop).save(args.out / f"{stem}.png")
                    bbox = [round(v, 1) for v in (box.x0, box.y0, box.x1, box.y1)]
                else:
                    bbox = None

                meta = {
                    "pdf": args.pdf.name,
                    "page": page_number,
                    "bbox": bbox,
                    "header_rows": len(table.header_rows),
                    "status": "draft",
                    "draft_source": f"heron + {table.structure_source}",
                    "notes": "",
                }
                meta_path.write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
                print(f"{stem}: {table.row_count}x{table.column_count}")
    finally:
        document.close()


if __name__ == "__main__":
    main()
