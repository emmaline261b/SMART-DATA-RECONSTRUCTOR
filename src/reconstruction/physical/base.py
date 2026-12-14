from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, Literal

from src.udm.physical import PhysicalDocument

type EngineName = Literal[
    "pdfbox",
    "pypdfium2",
    "pdfminer",
    "pdfplumber",
    "pypdf",
    "pikepdf",
]


type CapabilityStatus = Literal[
    "supported",
    "partial",
    "unsupported",
    "not_evaluated",
]


@dataclass(frozen=True, slots=True)
class ReconstructionOptions:
    """Options shared by all physical reconstruction engines."""

    page_numbers: tuple[int, ...] | None = None

    deep: bool = False


@dataclass(frozen=True, slots=True)
class EngineCapabilities:
    """Declared physical reconstruction capabilities."""

    text: CapabilityStatus = "not_evaluated"
    page_geometry: CapabilityStatus = "not_evaluated"
    text_geometry: CapabilityStatus = "not_evaluated"
    character_geometry: CapabilityStatus = "not_evaluated"
    glyph_geometry: CapabilityStatus = "not_evaluated"

    font_name: CapabilityStatus = "not_evaluated"
    font_size: CapabilityStatus = "not_evaluated"
    font_weight: CapabilityStatus = "not_evaluated"
    font_style: CapabilityStatus = "not_evaluated"

    character_spacing: CapabilityStatus = "not_evaluated"
    word_spacing: CapabilityStatus = "not_evaluated"

    foreground_color: CapabilityStatus = "not_evaluated"
    background_color: CapabilityStatus = "not_evaluated"
    opacity: CapabilityStatus = "not_evaluated"

    lines: CapabilityStatus = "not_evaluated"
    rectangles: CapabilityStatus = "not_evaluated"

    selective_pages: CapabilityStatus = "not_evaluated"


@dataclass(frozen=True, slots=True)
class ExtractionIssue:
    """A limitation or problem encountered during reconstruction."""

    code: str
    message: str

    severity: Literal[
        "info",
        "warning",
        "error",
    ] = "warning"

    page_number: int | None = None
    element_id: str | None = None
    property_name: str | None = None


@dataclass(slots=True)
class ReconstructionResult:
    """Physical reconstruction result produced by one engine."""

    engine: EngineName
    engine_version: str

    document: PhysicalDocument

    capabilities: EngineCapabilities

    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])


class PhysicalReconstructionEngine(Protocol):
    """Common contract implemented by all reconstruction adapters."""

    @property
    def name(self) -> EngineName: ...

    @property
    def version(self) -> str: ...

    @property
    def capabilities(self) -> EngineCapabilities: ...

    def reconstruct(
        self,
        path: Path,
        *,
        options: ReconstructionOptions | None = None,
    ) -> ReconstructionResult: ...
