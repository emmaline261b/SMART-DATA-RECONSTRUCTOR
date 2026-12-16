"""Save and load layout placements as JSON, and attach them to a UDM document.

Detection needs a GPU; structure reconstruction does not. Storing the
placements lets the model run once and the rest of the pipeline be
re-run (and evaluated) anywhere.

File: ``<pdf stem>.placements.<detector>.json`` next to the PDF by default.
"""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from src.udm.geometry import BoundingBox
from src.udm.physical import LayoutPlacement, PhysicalDocument

from .base import DetectedPlacement, PageSize, placement_kind

FORMAT = "sdr-layout-placements/1"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def placements_path(pdf: Path, detector: str = "heron", directory: Path | None = None) -> Path:
    return (directory or pdf.parent) / f"{pdf.stem}.placements.{detector}.json"


@dataclass(slots=True)
class PlacementFile:
    pdf: str
    pdf_sha256: str
    detector: str
    model_id: str
    threshold: float
    pages: list[PageSize] = field(default_factory=list[PageSize])
    placements: list[DetectedPlacement] = field(default_factory=list[DetectedPlacement])

    def save(self, path: Path) -> None:
        by_page: dict[int, list[DetectedPlacement]] = {}
        for placement in self.placements:
            by_page.setdefault(placement.page_number, []).append(placement)
        data = {
            "format": FORMAT,
            "pdf": self.pdf,
            "pdf_sha256": self.pdf_sha256,
            "detector": self.detector,
            "model_id": self.model_id,
            "threshold": self.threshold,
            "pages": [
                {
                    "page": size.page_number,
                    "width": round(size.width, 2),
                    "height": round(size.height, 2),
                    "placements": [
                        {
                            "kind": p.kind,
                            "label": p.source_label,
                            "confidence": round(p.confidence, 4),
                            "bbox": [round(p.bbox.x0, 2), round(p.bbox.y0, 2), round(p.bbox.x1, 2), round(p.bbox.y1, 2)],
                        }
                        for p in sorted(by_page.get(size.page_number, []), key=lambda p: (p.bbox.y0, p.bbox.x0))
                    ],
                }
                for size in self.pages
            ],
        }
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")

    @staticmethod
    def load(path: Path) -> "PlacementFile":
        data = cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))
        if data.get("format") != FORMAT:
            raise ValueError(f"{path}: unsupported placement file format {data.get('format')!r}")
        result = PlacementFile(
            pdf=str(data["pdf"]),
            pdf_sha256=str(data["pdf_sha256"]),
            detector=str(data["detector"]),
            model_id=str(data["model_id"]),
            threshold=float(data["threshold"]),
        )
        for page in cast(list[dict[str, Any]], data["pages"]):
            number = int(page["page"])
            result.pages.append(PageSize(number, float(page["width"]), float(page["height"])))
            for item in cast(list[dict[str, Any]], page["placements"]):
                x0, y0, x1, y1 = (float(v) for v in cast(list[float], item["bbox"]))
                label = str(item.get("label", item["kind"]))
                result.placements.append(
                    DetectedPlacement(number, placement_kind(str(item["kind"])), BoundingBox(x0, y0, x1, y1),
                                      float(item["confidence"]), label)
                )
        return result


def attach_placements(
    physical: PhysicalDocument,
    placements: PlacementFile,
    *,
    min_confidence: float = 0.0,
) -> int:
    """Copy placements onto the matching UDM pages. Returns how many were attached.

    Placements are scaled if the page size in the file differs slightly from
    the UDM page (e.g. different rounding of the crop box).
    """

    sizes = {size.page_number: size for size in placements.pages}
    by_page: dict[int, list[DetectedPlacement]] = {}
    for placement in placements.placements:
        if placement.confidence >= min_confidence:
            by_page.setdefault(placement.page_number, []).append(placement)

    attached = 0
    for page in physical.pages:
        detected = by_page.get(page.page_number, [])
        size = sizes.get(page.page_number)
        sx = page.geometry.width / size.width if size and size.width else 1.0
        sy = page.geometry.height / size.height if size and size.height else 1.0
        page.layout_placements = [
            LayoutPlacement(
                id=f"{page.id}.placement_{index}",
                kind=p.kind,
                bbox=BoundingBox(p.bbox.x0 * sx, p.bbox.y0 * sy, p.bbox.x1 * sx, p.bbox.y1 * sy),
                confidence=round(p.confidence, 4),
                source=placements.model_id,
                source_label=p.source_label,
            )
            for index, p in enumerate(detected, start=1)
        ]
        attached += len(page.layout_placements)
    return attached


def load_and_attach(physical: PhysicalDocument, pdf: Path, path: Path, *, check_hash: bool = True) -> int:
    placements = PlacementFile.load(path)
    if check_hash and placements.pdf_sha256 != sha256_of(pdf):
        raise ValueError(f"{path} was produced for a different version of {pdf.name}")
    return attach_placements(physical, placements)
