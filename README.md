# Smart Data Reconstructor (SDR)

## Project Overview

Smart Data Reconstructor (SDR) is a standalone application
designed to reconstruct PDF documents into editable,
structurally accurate and visually recognizable documents.

The application combines deterministic document processing
with specialized AI models to reconstruct document content,
layout, formatting, hierarchy and relationships between
document elements.

SDR is domain-independent and does not rely on predefined
business dictionaries or industry-specific extraction rules.

## Project Objectives

- Reconstruct the physical, logical and visual structure
  of PDF documents.
- Preserve text, typography, colors, tables, images,
  formatting and document hierarchy.
- Prioritize natural editability while maintaining
  visual correspondence with the source document.
- Support reconstruction of entire documents and
  selected document regions.
- Provide independent reconstruction verification.
- Identify structural discrepancies and uncertain results.
- Perform document processing and AI inference locally.

## Target Output Formats

- DOCX — editable document reconstruction.
- XLSX — editable reconstruction of selected tables.
- JSON — structured representation of the Unified
  Document Model (UDM).

PPTX support is outside the initial implementation scope.

## Reconstruction Architecture

SDR uses a hybrid reconstruction architecture combining:

- Deterministic PDF content and geometry extraction.
- Specialized AI models for structural reconstruction.
- Independent verification using Docling.
- Discrepancy detection and reporting.
- On-demand Deep Reconstruction of selected elements.
- Editable document generation.

The primary reconstruction engine remains independent
of Docling. Verification results do not automatically
overwrite primary reconstruction results.

## Unified Document Model (UDM)

The UDM is an intermediate, domain-independent document
representation consisting of two complementary layers.

### Physical Layer

Represents the original document content and its
physical appearance, including:

- Page dimensions and rotation.
- Text fragments and bounding boxes.
- Typography and colors.
- Graphical elements.
- Shared style definitions.
- Document resource references.

### Logical Layer

Represents the reconstructed document structure,
including:

- Sections and subsections.
- Titles, headings and paragraphs.
- Tables and merged cells.
- Ordered and unordered lists.
- Headers, footers and page numbers.
- References, footnotes and hyperlinks.
- Images, charts and captions.
- Reading order and document hierarchy.

Logical elements reference physical elements rather
than duplicating their content.

### Reconstruction Metadata

Stores property-level information about:

- Data provenance.
- Reconstruction confidence.
- Verification status.
- Source references.
- Known, unknown and non-applicable properties.

The UDM uses hierarchical identifiers, PDF-point
coordinates and shared style registries.

## Data Privacy and Resource Management

All document processing and AI inference are intended
to run on a local server.

Source documents, reconstructed models, intermediate
files and generated outputs are temporary session data
and must be removed after the session ends.

The initial version supports one active document per
user and one active reconstruction process on the server.

## AI Model Development

SDR will use independently developed or fine-tuned
specialized AI models.

Training, validation and testing datasets will consist
exclusively of internally generated synthetic documents
with corresponding ground truth.

Model selection, dataset generation and evaluation
methodology remain subject to further development.

## Technology Stack

- Python 3.12
- Python dataclasses with slots
- Strict static type checking with Pyright
- Local AI inference
- Docling as an independent verification engine

Additional technologies will be introduced as required.

---

## Development Log

### 13 December 2026

#### 28. Reconstruction Requirements and Architecture

Defined the functional and architectural requirements
for an independent document reconstruction application.

Established reconstruction scope, editability priorities,
verification principles, data privacy requirements,
AI model development strategy and target output formats.

Status: Design completed.

#### 29. Independent SDR Project Initialization

Established SDR as an independent application with
a dedicated Python environment and project structure.

- Created the SMART-DATA-RECONSTRUCTOR project.
- Created a Python 3.12 virtual environment.
- Configured .gitignore.
- Established the initial source directory.
- Created README.md and pyproject.toml.

Status: Completed.

#### 30. Unified Document Model Design

Defined the UDM architecture, including physical and
logical layers, hierarchical identifiers, geometry,
shared styles, document structure, table representation,
property-level provenance and schema versioning.

Established adaptive reconstruction granularity and
basic reference integrity requirements.

Status: Design completed.

#### 31.1. Internal Data Model Technology

Selected Python dataclasses with slots for internal
document representation.

Established strict static typing and runtime validation
at external component boundaries.

Status: Completed.

#### 31.2. Static Type Checking Configuration

Configured Pyright in pyproject.toml with strict
type checking and Python 3.12 compatibility.

Status: Configuration completed; verification pending.

#### 31.3. UDM Module Initialization

Created the initial UDM module:

- src/udm/**init**.py
- src/udm/models.py

Status: Completed.

#### 31.4. Bounding Box Representation

Implemented an immutable BoundingBox data model
with PDF-point coordinates and calculated width
and height properties.

Status: Implemented.

#### 31.5. Page Geometry

Implemented PageGeometry to represent source page
dimensions and rotation.

Status: Implemented.

#### 31.6. Physical UDM Layer

Implemented the initial physical document representation:

- RGB color representation.
- Text and graphic styles.
- Shared style registry.
- Text fragments.
- Graphical elements.
- Physical pages.
- Document resource references.
- Physical document container.

Status: Implemented.

#### 31.7. Logical UDM Layer

Implemented the initial logical document representation:

- Paragraph, cell and page layout styles.
- Titles, headings and paragraphs.
- Tables and merged cells.
- Ordered and unordered lists.
- Logical graphics.
- Page headers and footers.
- Document references and notes.
- Basic table of contents.
- Sections and layout breaks.
- Central logical element registry.

Status: Implemented.

#### 31.8. Reconstruction Metadata and Unified Model

Implemented property-level reconstruction metadata,
including provenance, confidence, verification status
and source references.

Introduced document, page and region reconstruction
scopes.

Integrated physical and logical layers into the
UnifiedDocument model with schema version 1.0.

Status: Implemented.

---

---

### 31.9. UDM Modularization and Extended Data Model

**Date:** 13 December 2026

Reorganized the Unified Document Model into independent
modules with clearly defined responsibilities.

Extended the data model to support detailed document
reconstruction while maintaining separation between
physical content, logical structure and reconstruction
metadata.

#### Module Structure

| Module           | Responsibility                              |
| ---------------- | ------------------------------------------- |
| geometry.py      | Page, element, character and glyph geometry |
| styles.py        | Physical and logical formatting             |
| physical.py      | Physical document representation            |
| logical.py       | Logical document structure                  |
| metadata.py      | Provenance, confidence and verification     |
| models.py        | Unified model and reconstruction scope      |
| serialization.py | JSON serialization                          |
| **init**.py      | Public package interface                    |

#### Module Dependencies

```mermaid
flowchart TD
    API["Public Interface<br/>__init__.py"]
    SERIAL["serialization.py"]
    UDM["models.py"]
    PHY["physical.py"]
    LOG["logical.py"]
    META["metadata.py"]
    GEO["geometry.py"]
    STYLE["styles.py"]

    API --> SERIAL
    API --> UDM
    SERIAL --> UDM
    UDM --> PHY
    UDM --> LOG
    UDM --> META
    UDM --> GEO
    PHY --> GEO
    PHY --> STYLE
    LOG --> STYLE
```

Arrows represent module dependencies.

#### Implemented Enhancements

- Modular UDM architecture without circular dependencies
  in the designed import structure.
- Character-level and glyph-level geometry representation.
- Adaptive reconstruction granularity.
- Extended text, cell and table formatting.
- Explicit table row and column representation.
- Complex table cell content.
- Multi-page table representation.
- Repeated table header references.
- Hierarchical table of contents entries.
- Logical element reconstruction scopes.
- Recursive JSON serialization with explicit type identifiers.
- Public UDM package interface.

#### Unified Document Model Architecture

```mermaid
flowchart TD
    UDM["UnifiedDocument v1.0"]

    UDM --> P["Physical Layer"]
    UDM --> L["Logical Layer"]
    UDM --> M["Metadata"]
    UDM --> S["Reconstruction Scope"]

    P --> P1["Pages and Geometry"]
    P --> P2["Text Fragments"]
    P --> P3["Graphics and Resources"]
    P --> P4["Physical Styles"]

    L --> L1["Sections and Paragraphs"]
    L --> L2["Tables and Cells"]
    L --> L3["Lists and References"]
    L --> L4["Logical Styles"]

    M --> M1["Provenance"]
    M --> M2["Confidence"]
    M --> M3["Verification Status"]

    S --> S1["Document"]
    S --> S2["Pages"]
    S --> S3["Regions"]
    S --> S4["Logical Elements"]

    L -.->|Source References| P
```

#### Adaptive Reconstruction Granularity

```mermaid
flowchart TD
    A["Standard Reconstruction"]
    A --> B["Text Fragments"]
    B --> C{"Detailed Geometry Required?"}

    C -->|No| D["Standard UDM"]
    C -->|Yes| E["Deep Reconstruction"]

    E --> F["Character Geometry"]
    E --> G["Glyph Geometry"]

    F --> H["Extended UDM"]
    G --> H
```

Detailed geometry is designed to be generated on demand
without replacing existing text fragments or invalidating
logical references.

The data model supports this architecture, but the
reconstruction engine itself has not yet been implemented.

#### Implementation Status

| Component                      | Status      |
| ------------------------------ | ----------- |
| Modular architecture           | Implemented |
| Physical data model            | Implemented |
| Logical data model             | Implemented |
| Style registries               | Implemented |
| Reconstruction metadata        | Implemented |
| Reconstruction scope           | Implemented |
| Deep Reconstruction data model | Implemented |
| JSON serialization             | Implemented |
| Public package interface       | Implemented |
| Reference integrity checks     | Pending     |
| Static type verification       | Pending     |
| Functional verification        | Pending     |

**Overall status:** Implementation completed.
Technical verification pending.

No additional external dependencies were introduced.

## 31.10 — UDM Technical Verification

**Date:** 13 December 2026
**Status:** Completed

### Implementation

- Installed Pyright 1.1.414.
- Installed pytest 9.2.0.
- Corrected 39 collection factory typing issues.
- Preserved strict static type checking.
- Created a reusable test suite in `tests/test_udm.py`.
- Implemented 26 automated test cases.

### Verification Results

| Verification             | Result       |
| ------------------------ | ------------ |
| Python syntax            | PASS         |
| Static type checking     | 0 errors     |
| Static analysis warnings | 0            |
| Automated tests          | 26/26 passed |
| Test execution time      | 0.06 s       |
| JSON serialization       | PASS         |

### Verification Workflow

```mermaid
flowchart LR
    A[UDM Source Code] --> B[Pyright Strict]
    A --> C[pytest]
    B --> D[Static Verification]
    C --> E[Runtime Verification]
    D --> F[Verified UDM Data Model]
    E --> F
```

## 32.6.1 — PDF Reconstruction Benchmark Environment

**Date:** 13 December 2026
**Status:** Completed

### Installed PDF Libraries

| Library       | Version  | Primary License           |
| ------------- | -------- | ------------------------- |
| Apache PDFBox | 3.0.8    | Apache-2.0                |
| pypdfium2     | 5.15.2   | BSD-3-Clause / Apache-2.0 |
| pdfminer.six  | 20260107 | MIT                       |
| pdfplumber    | 0.11.11  | MIT                       |
| pypdf         | 7.3.1    | BSD-3-Clause              |
| pikepdf       | 10.18.4  | MPL-2.0                   |

### Environment

- Python 3.12.16
- OpenJDK 21.0.13.1
- Independent SDR virtual environment
- Dependency consistency check: PASS
- Dependency versions recorded in requirements-linux-lock.txt

### Preliminary License Audit

- Reviewed installed package license metadata.
- Reviewed pikepdf third-party license documentation.
- Inspected pikepdf CycloneDX SBOM.
- Confirmed QPDF 12.4.2.
- Reviewed PDFBox LICENSE and NOTICE.
- Reviewed pdfium-binaries license.
- All six libraries admitted to local benchmarking.

### Outstanding Compliance Requirements

- Complete native dependency license review.
- Preserve required third-party attribution notices.
- Ensure MPL-2.0 compliance if pikepdf is selected.
- Complete production distribution compliance review.

### Next Stage

32.6.2 — Synthetic Benchmark Documents and Ground Truth.

## Development update — 2026-12-15

### 32.6 — Physical reconstruction engines

Implemented adapters for six PDF processing engines:

- Apache PDFBox
- PDFium (pypdfium2)
- PDFMiner
- pdfplumber
- pypdf
- pikepdf

Static verification completed:

- Java compilation successful.
- Python compilation successful.
- Pyright: 0 errors.
- Existing unit tests: 26/26 passed.

Extraction accuracy and runtime compatibility
remain subject to benchmark evaluation.

### 32.7 — Synthetic benchmark generator

Implemented:

- Cross-platform font discovery and registration.
- Font identification using PostScript names.
- Font metadata and SHA-256 tracking.
- Independent font metrics using FontTools.
- Declarative document specification.
- PDF rendering using ReportLab and pikepdf.
- Reference UDM generation.
- Character and glyph geometry.
- Command-line scenario selection.
- Generation manifests.

Atomic benchmark generation:

- Scenarios A01–A12: 12/12 generated.
- Total pages: 103.
- Discovered font faces: 72.
- Compatible static font faces: 66.
- Generation failures: 0.

Composite benchmark implementation:

- Reusable layout construction.
- Text alignment and wrapping.
- Mixed typography.
- Table construction and cell spanning.
- Scenarios B01–B10 implemented.

Composite benchmark verification:

- Scenarios B01–B10: 10/10 generated.
- Python compilation successful.
- Total benchmark scenarios: 22.
- Total benchmark pages: 113.
- Generation failures: 0.
- PDF dataset size: approximately 2.3 MB.
- Reference UDM size: approximately 25 MB.
- Visual and geometric accuracy verification pending.

### Current limitations

- Reference geometry accuracy requires verification.
- Binary reproducibility has not been verified.
- Advanced OpenType shaping and kerning are not implemented.
- Logical ground truth is not implemented.
- Font licensing requires further verification.
- macOS-specific font compatibility remains unverified.
- Native word-spacing operator coverage is incomplete.
- Font weight metadata requires semantic normalization.

## Update — 2026-12-15

### Synthetic PDF Benchmark Generator

Status: IMPLEMENTED AND VERIFIED

Implemented a synthetic benchmark generator for evaluating
physical PDF reconstruction engines against independently
generated reference data.

#### Implemented components

- Font discovery and registry.
- Static font compatibility and embedding checks.
- Font and glyph metrics extraction.
- Declarative document specification.
- Reusable document layout utilities.
- PDF rendering using ReportLab.
- PDF page geometry configuration using pikepdf.
- Reference UDM generation using FontTools metrics.
- Character-level and glyph-level reference geometry.
- Scenario selection through a CLI.
- Generation manifests with SHA-256 checksums,
  dependency versions and execution times.

#### Benchmark dataset

| Category  | Scenarios |
| --------- | --------: |
| Atomic    |        12 |
| Composite |        10 |
| Complex   |         8 |
| Total     |        30 |

- Total pages: 736
- Compatible font faces on Linux: 66
- PDF dataset size: approximately 3.9 MB
- Reference dataset size: approximately 421 MB
- Generation failures: 0

#### Generator workflow

```mermaid
flowchart TD
    A[Scenario specification] --> B[Document layout]
    F[Font registry] --> C[PDF renderer]
    F --> D[Reference generator]
    B --> C
    B --> D
    C --> E[Synthetic PDF]
    D --> G[Reference UDM JSON]
    E --> H[Generation manifest]
    G --> H
```

### Benchmark Evaluation Framework — Stage I

Status: IMPLEMENTED AND VERIFIED

Implemented:

- Evaluation result models and configurable tolerances.
- Property-level status classification.
- Accuracy, coverage and reference success rate.
- Bounded discrepancy example storage.
- Physical UDM deserialization.
- Reference integrity validation.
- Fragment-independent character representation.
- Unicode normalization (NFC and NFKC).
- Font name and rotation normalization.

Verification:

- Python compilation: PASS
- Strict Pyright analysis: PASS
- Reference loading: 5/5 scenarios
- Processed pages: 78
- Normalized characters: 24,814
- Reference character geometry coverage: 100%
- Evaluation model calculations: PASS

Limitations:

- Reference validation is partial.
- Reference loading is not streamed.
- Evaluation tolerances require calibration.
- Spatial matching and engine comparison remain pending.
- Reference geometry accuracy remains independently unverified.

### Benchmark Evaluation Framework — Stage II

Status: IMPLEMENTED AND INTEGRATION VERIFIED

Implemented:

- Character and word error rates.
- Precision, recall and F1 metrics.
- Bounding box IoU and coordinate errors.
- MAE, RMSE and maximum error aggregation.
- Spatial character matching using a grid index.
- Sequential fallback matching.
- Graphic element matching.
- Capability-aware property comparison.
- Character-weighted typography evaluation.
- Page-level comparison and document-level aggregation.

Verification:

- Python compilation: PASS
- Strict Pyright analysis: PASS
- Reference identity comparison: PASS
- Reconstruction engine integration: 6/6 PASS

Initial A01 results:

| Engine     | Character F1 |    Bbox MAE |
| ---------- | -----------: | ----------: |
| PDFBox     |       1.0000 | 2.243652 pt |
| PDFium     |       1.0000 | 3.818435 pt |
| PDFMiner   |       1.0000 | 1.157226 pt |
| PDFPlumber |       1.0000 | 1.157226 pt |
| pypdf      |       0.9462 | 9.052734 pt |
| pikepdf    |       0.0000 |         N/A |

Limitations:

- Initial results cover A01 only.
- Bounding box semantics differ between engines.
- Reference geometry requires independent validation.
- Spatial matching uses greedy assignment.
- Sequential fallback may introduce incorrect matches.
- Glyph-level comparison remains pending.
- Edit distance has quadratic time complexity.
- Performance measurements remain pending.
- No final engine selection has been made.

### Benchmark Evaluation Framework — Stage III

Date: 2026-12-15

Status: IMPLEMENTED AND VERIFIED

Implemented:

- Isolated reconstruction worker processes.
- Process-tree RSS monitoring, including JVM processes.
- Adapter initialization and reconstruction timing.
- Independent comparison timing.
- Worker timeout and process termination.
- RapidFuzz-based Levenshtein distance.
- JSON, CSV and Markdown reporting.
- Benchmark CLI with scenario and engine selection.
- Repeated executions and shallow/deep reconstruction modes.
- Failure isolation and incremental report generation.

Dependencies:

- RapidFuzz 3.14.7 — MIT
- psutil 7.2.2 — BSD-3-Clause

Verification:

- Python compilation: PASS
- Strict Pyright analysis: PASS
- Dependency consistency: PASS
- Benchmark executions: 18/18 successful
- Scenarios: A01, A10, B08
- Engines: all six registered adapters
- Dependency lock updated.

Findings:

- A10 exposed substantial coordinate discrepancies.
- B08 demonstrated differences in extraction order.
- PDFBox has higher startup and memory overhead.
- Successful execution does not imply reconstruction accuracy.

Outstanding limitations:

- Coordinate transformation discrepancies.
- Placeholder geometry handling.
- Bounding box semantic differences.
- Glyph-level evaluation.
- Sampled rather than exact peak memory measurements.
- Statistical aggregation of repeated executions.
- Selective page reconstruction benchmarking.

No final engine selection has been made.
