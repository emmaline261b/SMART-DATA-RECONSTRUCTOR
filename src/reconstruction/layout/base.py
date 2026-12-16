"""Common types for layout models.

A layout model looks at the rendered image of a page and reports
*placements*: where on the page an element of a given kind (table, page
header, section header ...) is located. Coordinates are PDF points with the
origin at the top-left corner of the displayed page, the same convention as
the rest of the UDM.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from src.udm.geometry import BoundingBox
from src.udm.physical import PlacementKind

# Labels as reported by models -> UDM placement kinds.
_LABELS: dict[str, PlacementKind] = {
    "title": "title",
    "section_header": "section_header",
    "page_header": "page_header",
    "page_footer": "page_footer",
    "table": "table",
    "text": "text",
    "list_item": "list_item",
    "footnote": "footnote",
    "caption": "caption",
    "picture": "picture",
    "figure": "picture",
    "formula": "formula",
    "code": "code",
    "document_index": "document_index",
    "key_value_region": "key_value_region",
    "form": "form",
    "checkbox_selected": "checkbox",
    "checkbox_unselected": "checkbox",
}


def placement_kind(label: str) -> PlacementKind:
    """Normalise a model label ("Section-header", "section_header") to a kind."""

    key = label.strip().lower().replace("-", "_").replace(" ", "_")
    return _LABELS.get(key, "other")


@dataclass(frozen=True, slots=True)
class DetectedPlacement:
    """Raw detection, before it is attached to a UDM page."""

    page_number: int
    kind: PlacementKind
    bbox: BoundingBox
    confidence: float
    source_label: str


@dataclass(frozen=True, slots=True)
class PageSize:
    page_number: int
    width: float
    height: float


class LayoutDetector(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def model_id(self) -> str: ...

    def detect(
        self,
        pdf: Path,
        page_numbers: list[int] | None = None,
    ) -> tuple[list[PageSize], list[DetectedPlacement]]: ...
