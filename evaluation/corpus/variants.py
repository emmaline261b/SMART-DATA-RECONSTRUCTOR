"""Robustness variants of the corpus PDFs.

Each variant changes *how* a page is encoded, never what it looks like or
what its structure is, so the ground truth of the base document applies.
They reproduce encodings that are common in real-world PDFs and that
engines handle differently:

| variant      | change                                                       |
| ------------ | ------------------------------------------------------------ |
| rot90        | content drawn rotated, page has /Rotate 90 (looks identical) |
| offset       | MediaBox/CropBox does not start at (0, 0)                    |
| untagged     | structure tree removed (no /StructTreeRoot, no /MarkInfo)    |
| notounicode  | /ToUnicode maps removed from all fonts                       |

File name: ``<document>@<variant>.pdf``.
"""

from collections.abc import Callable
from pathlib import Path

import pikepdf


def _wrap(pdf: pikepdf.Pdf, page: pikepdf.Page, matrices: str) -> None:
    """Prefix the page content with ``q <matrices> cm`` and close with ``Q``."""

    page.contents_coalesce()
    content = page.obj.Contents.read_bytes()
    page.obj.Contents = pdf.make_stream(b"q " + matrices.encode() + b" cm\n" + content + b"\nQ\n")


def rot90(pdf: pikepdf.Pdf) -> None:
    for page in pdf.pages:
        x0, y0, x1, y1 = (float(v) for v in page.mediabox)
        width, height = x1 - x0, y1 - y0
        # Displayed point (x, y) must stay where it was after a clockwise
        # 90° page rotation: u = H - y, v = x  ->  cm = [0 1 -1 0 H 0].
        # "R cm T cm" maps a content point p to p·T·R: move to origin, rotate.
        _wrap(pdf, page, f"0 1 -1 0 {height:g} 0 cm 1 0 0 1 {-x0:g} {-y0:g}")
        box = pikepdf.Array([0, 0, height, width])
        page.obj.MediaBox = box
        page.obj.CropBox = box
        page.obj.Rotate = 90


def offset(pdf: pikepdf.Pdf, dx: float = 37.0, dy: float = 53.0) -> None:
    for page in pdf.pages:
        x0, y0, x1, y1 = (float(v) for v in page.mediabox)
        _wrap(pdf, page, f"1 0 0 1 {dx:g} {dy:g}")
        box = pikepdf.Array([x0 + dx, y0 + dy, x1 + dx, y1 + dy])
        page.obj.MediaBox = box
        page.obj.CropBox = box


def untagged(pdf: pikepdf.Pdf) -> None:
    for key in ("/StructTreeRoot", "/MarkInfo"):
        if key in pdf.Root:
            del pdf.Root[key]


def notounicode(pdf: pikepdf.Pdf) -> None:
    for obj in pdf.objects:
        if isinstance(obj, pikepdf.Dictionary) and obj.get("/Type") == pikepdf.Name.Font and "/ToUnicode" in obj:
            del obj["/ToUnicode"]


VARIANTS: dict[str, Callable[[pikepdf.Pdf], None]] = {
    "rot90": rot90,
    "offset": offset,
    "untagged": untagged,
    "notounicode": notounicode,
}


def make_variants(pdf_path: Path, names: list[str] | None = None) -> list[Path]:
    created: list[Path] = []
    for name, transform in VARIANTS.items():
        if names and name not in names:
            continue
        with pikepdf.open(pdf_path) as pdf:
            transform(pdf)
            target = pdf_path.with_name(f"{pdf_path.stem}@{name}.pdf")
            pdf.save(target)
            created.append(target)
    return created
