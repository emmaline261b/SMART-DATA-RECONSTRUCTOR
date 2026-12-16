"""Draw the reconstructed structure on top of PDF pages.

Usage::

    python -m evaluation.visualize data/reports/VG.pdf --pages 11 12
    python -m evaluation.visualize data/reports/VG.pdf --pages 11 --layout none   # heuristics only

Each page is written to ``outputs/structure/<pdf>_p<N>[_heron].png``:

* thin dashed outline + small label: placement found by the layout model
* filled boxes: what SDR built from it (heading, paragraph, list item,
  table cell, page header/footer, footnote, table of contents)
* table cells show "row,column" so the table structure can be checked

Needs pypdfium2 and pillow (no GPU: placements are read from files).
"""

import argparse
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium  # pyright: ignore[reportMissingTypeStubs]
from PIL import Image, ImageDraw

from src.reconstruction.layout import load_and_attach, placements_path
from src.reconstruction.logical.builder import build_logical
from src.reconstruction.physical import ReconstructionOptions, reconstruct_document
from src.udm.geometry import BoundingBox
from src.udm.logical import (
    DocumentList,
    LogicalDocument,
    Note,
    PageDecoration,
    Paragraph,
    Section,
    Table,
    TableOfContents,
)
from src.udm.physical import PhysicalDocument, TextFragment

SCALE = 2.0

COLORS: dict[str, tuple[int, int, int]] = {
    "title": (220, 20, 60),
    "heading": (255, 140, 0),
    "paragraph": (30, 144, 255),
    "caption": (199, 21, 133),
    "list_item": (0, 170, 170),
    "table_cell": (0, 140, 0),
    "page_header": (128, 0, 128),
    "page_footer": (128, 0, 128),
    "page_number": (128, 0, 128),
    "note": (139, 69, 19),
    "toc_entry": (184, 134, 11),
}


def _union(boxes: list[BoundingBox]) -> BoundingBox | None:
    if not boxes:
        return None
    return BoundingBox(min(b.x0 for b in boxes), min(b.y0 for b in boxes),
                       max(b.x1 for b in boxes), max(b.y1 for b in boxes))


def collect(physical: PhysicalDocument, logical: LogicalDocument) -> dict[int, list[tuple[str, BoundingBox, str]]]:
    """(kind, box, caption) per page for every built element."""

    fragments: dict[str, TextFragment] = physical.fragment_index()
    page_of: dict[str, int] = {fid: int(fid.split(".page_")[1].split(".")[0]) for fid in fragments}
    shapes: dict[int, list[tuple[str, BoundingBox, str]]] = {}

    def add(kind: str, references: list[str], caption: str = "") -> None:
        by_page: dict[int, list[BoundingBox]] = {}
        for reference in references:
            fragment = fragments.get(reference)
            if fragment is not None and fragment.bbox is not None:
                by_page.setdefault(page_of[reference], []).append(fragment.bbox)
        for page, boxes in by_page.items():
            box = _union(boxes)
            if box is not None:
                shapes.setdefault(page, []).append((kind, box, caption))

    def visit(element_id: str) -> None:
        element = logical.elements[element_id]
        if isinstance(element, Section):
            if element.heading_id:
                visit(element.heading_id)
            for child in element.content_ids:
                visit(child)
        elif isinstance(element, Paragraph):
            caption = f"H{element.heading_level}" if element.kind in ("heading", "title") else element.kind
            add("heading" if element.kind == "heading" else element.kind, element.source_references, caption)
        elif isinstance(element, DocumentList):
            for item in element.items:
                add("list_item", item.source_references, f"item L{item.level}")
        elif isinstance(element, Table):
            source = element.structure_source or "?"
            for cell in element.cells:
                add("table_cell", cell.source_references, f"{cell.row_index},{cell.column_index}")
            if element.cells:
                first = element.cells[0]
                add("table_cell", first.source_references,
                    f"table {element.row_count}x{element.column_count} ({source})")
        elif isinstance(element, TableOfContents):
            for entry in element.entries:
                add("toc_entry", entry.source_references, f"toc → {entry.target_page or '-'}")
        elif isinstance(element, Note):
            add("note", element.source_references, "footnote")

    for element_id in logical.content_ids:
        visit(element_id)
    for element_id in logical.note_ids:
        visit(element_id)
    for element_id in logical.page_decoration_ids:
        decoration = logical.elements[element_id]
        if isinstance(decoration, PageDecoration):
            add(decoration.kind, decoration.source_references, decoration.kind)
    return shapes


def draw_page(image: Image.Image, shapes: list[tuple[str, BoundingBox, str]],
              placements: list[tuple[str, BoundingBox, float]]) -> Image.Image:
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    pen = ImageDraw.Draw(overlay)

    for kind, box, confidence in placements:  # model placements: dashed outline
        x0, y0, x1, y1 = (v * SCALE for v in (box.x0, box.y0, box.x1, box.y1))
        step = 8
        for x in range(int(x0), int(x1), step * 2):
            pen.line((x, y0, min(x + step, x1), y0), fill=(90, 90, 90, 255), width=1)
            pen.line((x, y1, min(x + step, x1), y1), fill=(90, 90, 90, 255), width=1)
        for y in range(int(y0), int(y1), step * 2):
            pen.line((x0, y, x0, min(y + step, y1)), fill=(90, 90, 90, 255), width=1)
            pen.line((x1, y, x1, min(y + step, y1)), fill=(90, 90, 90, 255), width=1)
        pen.text((x1 - 6 * len(kind) - 40, y0 - 11), f"{kind} {confidence:.2f}", fill=(90, 90, 90, 255))

    for kind, box, caption in shapes:  # built elements: translucent fill
        color = COLORS.get(kind, (0, 0, 0))
        x0, y0, x1, y1 = (v * SCALE for v in (box.x0, box.y0, box.x1, box.y1))
        pen.rectangle((x0, y0, x1, y1), outline=(*color, 230), width=2, fill=(*color, 45))
        if caption:
            pen.text((x0 + 2, y0 + 1), caption, fill=(*color, 255))

    return Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--pages", nargs="+", type=int, required=True)
    parser.add_argument("--layout", choices=["heron", "none"], default="heron")
    parser.add_argument("--placements-dir", type=Path)
    parser.add_argument("--out", type=Path, default=Path("outputs/structure"))
    args = parser.parse_args()

    result = reconstruct_document(args.pdf, options=ReconstructionOptions(page_numbers=tuple(args.pages)))
    if args.layout == "heron":
        path = placements_path(args.pdf, "heron", args.placements_dir)
        if not path.exists():
            raise SystemExit(f"No placements: {path}\nRun: python -m src.reconstruction.layout.detect {args.pdf}")
        load_and_attach(result.document, args.pdf, path)
    logical = build_logical(result.document, use_placements=args.layout == "heron")
    shapes = collect(result.document, logical)

    args.out.mkdir(parents=True, exist_ok=True)
    document: Any = pdfium.PdfDocument(str(args.pdf))
    try:
        for page in result.document.pages:
            pdf_page: Any = document[page.page_number - 1]
            try:
                image = pdf_page.render(scale=SCALE).to_pil()
            finally:
                pdf_page.close()
            placements = [(p.kind, p.bbox, p.confidence) for p in page.layout_placements]
            suffix = "_heron" if args.layout == "heron" else ""
            target = args.out / f"{args.pdf.stem}_p{page.page_number}{suffix}.png"
            draw_page(image, shapes.get(page.page_number, []), placements).save(target)
            print(target)
    finally:
        document.close()


if __name__ == "__main__":
    main()
