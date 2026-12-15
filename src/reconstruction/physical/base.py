from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

from src.udm.logical import LogicalDocument
from src.udm.physical import PhysicalDocument

type EngineName = Literal[
    "pdfbox",
    "pypdfium2",
    "pdfminer",
    "pdfplumber",
    "pypdf",
    "pikepdf",
]

type CapabilityStatus = Literal["supported", "partial", "unsupported"]


@dataclass(frozen=True, slots=True)
class ReconstructionOptions:
    """Options shared by all physical reconstruction engines."""

    page_numbers: tuple[int, ...] | None = None


@dataclass(frozen=True, slots=True)
class EngineCapabilities:
    """What an engine can deliver for structure reconstruction."""

    text: CapabilityStatus = "unsupported"
    text_geometry: CapabilityStatus = "unsupported"

    font_size: CapabilityStatus = "unsupported"
    font_weight: CapabilityStatus = "unsupported"
    font_style: CapabilityStatus = "unsupported"
    text_color: CapabilityStatus = "unsupported"

    vector_graphics: CapabilityStatus = "unsupported"  # table rules, boxes

    tagged_structure: CapabilityStatus = "unsupported"  # PDF structure tree

    selective_pages: CapabilityStatus = "unsupported"


@dataclass(frozen=True, slots=True)
class ExtractionIssue:
    """A limitation or problem encountered during reconstruction."""

    code: str
    message: str

    severity: Literal["info", "warning", "error"] = "warning"

    page_number: int | None = None


@dataclass(slots=True)
class ReconstructionResult:
    """Output produced by one engine.

    ``logical`` is filled only by engines that read structure directly
    from the PDF (tagged PDF). For all others the logical layer is built
    by ``src.reconstruction.logical``.
    """

    engine: EngineName
    engine_version: str

    document: PhysicalDocument

    capabilities: EngineCapabilities

    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])

    logical: LogicalDocument | None = None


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


def select_pages(
    page_count: int,
    options: ReconstructionOptions,
) -> list[int]:
    """Validate and normalise the page selection (1-based)."""

    if options.page_numbers is None:
        return list(range(1, page_count + 1))

    if any(
        type(number) is not int or number < 1 or number > page_count
        for number in options.page_numbers
    ):
        raise ValueError("Invalid page selection.")

    return sorted(set(options.page_numbers))
