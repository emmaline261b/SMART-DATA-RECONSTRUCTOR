"""Store the raw output of a table-structure model as JSON.

The model needs a GPU; building a table from its output does not. The
file keeps every detected object (row, column, header, spanning cell) with
its confidence, so the grid builder can be changed and re-run anywhere.

File: ``<pdf stem>.tables.<detector>.json`` next to the PDF by default.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from src.udm.geometry import BoundingBox

FORMAT = "sdr-table-structure/1"


@dataclass(slots=True)
class StructureObject:
    label: str  # "table row", "table column", "table column header", ...
    confidence: float
    bbox: BoundingBox  # page coordinates (pt, top-left origin)


@dataclass(slots=True)
class TableStructure:
    page_number: int
    area: BoundingBox  # the table placement the model looked at
    objects: list[StructureObject] = field(default_factory=list[StructureObject])

    def of(self, label: str, min_confidence: float = 0.0) -> list[StructureObject]:
        return [o for o in self.objects if o.label == label and o.confidence >= min_confidence]


def structures_path(pdf: Path, detector: str = "tatr", directory: Path | None = None) -> Path:
    return (directory or pdf.parent) / f"{pdf.stem}.tables.{detector}.json"


def _box(values: list[float]) -> BoundingBox:
    x0, y0, x1, y1 = (float(v) for v in values)
    return BoundingBox(x0, y0, x1, y1)


def _round(box: BoundingBox) -> list[float]:
    return [round(box.x0, 2), round(box.y0, 2), round(box.x1, 2), round(box.y1, 2)]


@dataclass(slots=True)
class StructureFile:
    pdf: str
    pdf_sha256: str
    detector: str
    model_id: str
    threshold: float
    placements: str  # the placement file whose table placements were used
    tables: list[TableStructure] = field(default_factory=list[TableStructure])

    def save(self, path: Path) -> None:
        data = {
            "format": FORMAT,
            "pdf": self.pdf,
            "pdf_sha256": self.pdf_sha256,
            "detector": self.detector,
            "model_id": self.model_id,
            "threshold": self.threshold,
            "placements": self.placements,
            "tables": [
                {
                    "page": table.page_number,
                    "area": _round(table.area),
                    "objects": [
                        {"label": o.label, "confidence": round(o.confidence, 4), "bbox": _round(o.bbox)}
                        for o in sorted(table.objects, key=lambda o: (o.label, o.bbox.y0, o.bbox.x0))
                    ],
                }
                for table in sorted(self.tables, key=lambda t: (t.page_number, t.area.y0, t.area.x0))
            ],
        }
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")

    @staticmethod
    def load(path: Path) -> "StructureFile":
        data = cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))
        if data.get("format") != FORMAT:
            raise ValueError(f"{path}: unsupported table structure format {data.get('format')!r}")
        result = StructureFile(
            pdf=str(data["pdf"]),
            pdf_sha256=str(data["pdf_sha256"]),
            detector=str(data["detector"]),
            model_id=str(data["model_id"]),
            threshold=float(data["threshold"]),
            placements=str(data.get("placements", "")),
        )
        for item in cast(list[dict[str, Any]], data["tables"]):
            table = TableStructure(int(item["page"]), _box(cast(list[float], item["area"])))
            for obj in cast(list[dict[str, Any]], item["objects"]):
                table.objects.append(
                    StructureObject(str(obj["label"]), float(obj["confidence"]), _box(cast(list[float], obj["bbox"])))
                )
            result.tables.append(table)
        return result


def load_structures(pdf: Path, path: Path, *, check_hash: bool = True) -> dict[int, list[TableStructure]]:
    """Structures by page number."""

    from src.reconstruction.layout import sha256_of

    stored = StructureFile.load(path)
    if check_hash and stored.pdf_sha256 != sha256_of(pdf):
        raise ValueError(f"{path} was produced for a different version of {pdf.name}")
    by_page: dict[int, list[TableStructure]] = {}
    for table in stored.tables:
        by_page.setdefault(table.page_number, []).append(table)
    return by_page
