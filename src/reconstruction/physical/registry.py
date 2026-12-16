from pathlib import Path

from .adapters.pdfbox import PDFBoxAdapter
from .adapters.pdfplumber import PDFPlumberAdapter
from .base import (
    EngineName,
    PhysicalReconstructionEngine,
    ReconstructionOptions,
    ReconstructionResult,
)

# pdfplumber (pdfminer.six underneath) is the primary engine; PDFBox is an
# independent implementation used as a control.
_ENGINE_REGISTRY: dict[EngineName, type[PhysicalReconstructionEngine]] = {
    "pdfplumber": PDFPlumberAdapter,
    "pdfbox": PDFBoxAdapter,
}

DEFAULT_ENGINE: EngineName = "pdfplumber"


def available_engines() -> tuple[EngineName, ...]:
    return tuple(_ENGINE_REGISTRY)


def get_engine(name: EngineName) -> PhysicalReconstructionEngine:
    if name not in _ENGINE_REGISTRY:
        raise ValueError(f"Unknown reconstruction engine: {name}")

    return _ENGINE_REGISTRY[name]()


def reconstruct_document(
    path: Path,
    *,
    engine: EngineName = DEFAULT_ENGINE,
    options: ReconstructionOptions | None = None,
) -> ReconstructionResult:
    return get_engine(engine).reconstruct(path, options=options)
