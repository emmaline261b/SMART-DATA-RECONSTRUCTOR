from dataclasses import dataclass, field
from typing import Literal

from .geometry import BoundingBox
from .physical import PhysicalDocument
from .logical import LogicalDocument
from .metadata import ReconstructionMetadata

# ============================================================
# RECONSTRUCTION SCOPE
# ============================================================


@dataclass(frozen=True, slots=True)
class PageRegion:
    """Selected region of a source PDF page."""

    page_number: int
    bbox: BoundingBox


@dataclass(frozen=True, slots=True)
class ReconstructionScope:
    """Requested output scope of document reconstruction."""

    kind: Literal[
        "document",
        "pages",
        "regions",
        "elements",
    ] = "document"

    page_numbers: tuple[int, ...] = ()
    regions: tuple[PageRegion, ...] = ()
    element_ids: tuple[str, ...] = ()


# ============================================================
# UNIFIED DOCUMENT MODEL
# ============================================================


@dataclass(slots=True)
class UnifiedDocument:
    """Unified representation of a reconstructed document."""

    schema_version: Literal["1.0"] = "1.0"

    physical: PhysicalDocument = field(default_factory=PhysicalDocument)

    logical: LogicalDocument = field(default_factory=LogicalDocument)

    metadata: ReconstructionMetadata = field(default_factory=ReconstructionMetadata)

    scope: ReconstructionScope = field(default_factory=ReconstructionScope)
