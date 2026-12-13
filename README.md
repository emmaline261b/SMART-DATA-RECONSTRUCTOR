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
