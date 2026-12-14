from pathlib import Path

from .base import (
    EngineName,
    PhysicalReconstructionEngine,
    ReconstructionOptions,
    ReconstructionResult,
)

from .adapters.pdfbox import PDFBoxAdapter
from .adapters.pdfium import PDFiumAdapter
from .adapters.pdfminer import PDFMinerAdapter
from .adapters.pdfplumber import PDFPlumberAdapter
from .adapters.pypdf import PyPDFAdapter
from .adapters.pikepdf import PikePDFAdapter

_ENGINE_REGISTRY: dict[
    EngineName,
    type[PhysicalReconstructionEngine],
] = {
    "pdfbox": PDFBoxAdapter,
    "pypdfium2": PDFiumAdapter,
    "pdfminer": PDFMinerAdapter,
    "pdfplumber": PDFPlumberAdapter,
    "pypdf": PyPDFAdapter,
    "pikepdf": PikePDFAdapter,
}


def available_engines() -> tuple[EngineName, ...]:
    """Return all registered reconstruction engines."""

    return tuple(_ENGINE_REGISTRY)


def get_engine(
    name: EngineName,
) -> PhysicalReconstructionEngine:
    """Create an instance of the selected engine."""

    if name not in _ENGINE_REGISTRY:
        raise ValueError(f"Unknown reconstruction engine: {name}")

    return _ENGINE_REGISTRY[name]()


def reconstruct_document(
    path: Path,
    *,
    engine: EngineName,
    options: ReconstructionOptions | None = None,
) -> ReconstructionResult:
    """Reconstruct the physical layer using the selected engine."""

    adapter = get_engine(engine)

    return adapter.reconstruct(
        path,
        options=options,
    )
