from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True, slots=True)
class PropertyMetadata:
    """Provenance and verification of a reconstructed property."""

    status: Literal[
        "known",
        "unknown",
        "not_applicable",
    ]

    source: (
        Literal[
            "pdf",
            "deterministic",
            "ai",
            "ocr",
        ]
        | None
    ) = None

    confidence: float | None = None

    verification_status: Literal[
        "not_verified",
        "agreement",
        "disagreement",
        "unresolved",
    ] = "not_verified"

    source_references: tuple[str, ...] = ()


@dataclass(slots=True)
class ReconstructionMetadata:
    """Metadata indexed by element ID and property name."""

    properties: dict[str, dict[str, PropertyMetadata]] = field(default_factory=dict[str, dict[str, PropertyMetadata]])
