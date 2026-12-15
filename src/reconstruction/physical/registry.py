from pathlib import Path

from .adapters.pdfbox import PDFBoxAdapter
from .adapters.pdfium import PDFiumAdapter
from .adapters.pdfminer import PDFMinerAdapter
from .adapters.pdfplumber import PDFPlumberAdapter
from .adapters.pikepdf import PikePDFAdapter
from .adapters.pypdf import PyPDFAdapter
from .base import (
    EngineName,
    PhysicalReconstructionEngine,
    ReconstructionOptions,
    ReconstructionResult,
)

_ENGINE_REGISTRY: dict[EngineName, type[PhysicalReconstructionEngine]] = {
    "pdfbox": PDFBoxAdapter,
    "pypdfium2": PDFiumAdapter,
    "pdfminer": PDFMinerAdapter,
    "pdfplumber": PDFPlumberAdapter,
    "pypdf": PyPDFAdapter,
    "pikepdf": PikePDFAdapter,
}


def available_engines() -> tuple[EngineName, ...]:
    return tuple(_ENGINE_REGISTRY)


def get_engine(name: EngineName) -> PhysicalReconstructionEngine:
    if name not in _ENGINE_REGISTRY:
        raise ValueError(f"Unknown reconstruction engine: {name}")

    return _ENGINE_REGISTRY[name]()


def reconstruct_document(
    path: Path,
    *,
    engine: EngineName,
    options: ReconstructionOptions | None = None,
) -> ReconstructionResult:
    return get_engine(engine).reconstruct(path, options=options)
