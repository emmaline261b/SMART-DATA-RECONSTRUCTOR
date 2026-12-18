# Smart Data Reconstructor (SDR)

## Project Overview

Smart Data Reconstructor (SDR) reconstructs the **structure and hierarchy**
of PDF documents – title, headings and their levels, sections, paragraphs,
lists, tables (including merged cells and tables spanning pages), page
headers/footers and reading order – into a domain-independent Unified
Document Model (UDM).

The first target domain is UK *fees and charges* documents, but nothing in
the pipeline is domain specific: the same code is used for medical letters,
policies, terms and conditions, etc. Domain-specific extraction (e.g. "which
fee applies when") is meant to run **on top of** the reconstructed structure.

Visual fidelity (exact fonts, glyph geometry, styles) is deliberately out of
scope for the POC; only typography signals that reveal structure are kept.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install pdfplumber python-docx pikepdf pytest
# Java 17+ for PDFBox (control engine); LibreOffice only for rebuilding the test corpus
# pikepdf is used only by the corpus builder (robustness variants)

python -m pytest                      # unit + end-to-end tests
python -m evaluation.compare          # compare configurations -> evaluation/results/report.md
python -m evaluation.compare --pdf some.pdf --engines pdfplumber   # outline of any PDF
python -m evaluation.corpus.build     # rebuild DOCX -> PDF test corpus (needs LibreOffice)
```

PDFBox classes are committed; to recompile:

```bash
javac -cp tools/pdfbox/pdfbox-app-3.0.8.jar -d tools/pdfbox \
    tools/pdfbox/PhysicalDocumentReader.java tools/pdfbox/GraphicsReader.java
```

### Layout model (Docling heron)

A small local layout model (`docling-project/docling-layout-heron`, Apache-2.0,
~43 M parameters, RT-DETRv2) locates elements on each page: page header and
footer, title, section header, table, text, list item, footnote, caption,
table of contents, key-value area. These are stored as **placements**
(`LayoutPlacement`). Text always comes from pdfplumber; the model only says
what kind of element occupies an area of the page.

```bash
pip install transformers                       # plus torch with CUDA
# 1. run the model once (GPU); writes <pdf>.placements.heron.json next to each PDF
python -m src.reconstruction.layout.detect data/reports/*.pdf
python -m src.reconstruction.layout.detect evaluation/corpus/docs/*.pdf
# 2. everything else runs without GPU and reads the stored placements
python -m evaluation.compare                   # baseline vs +heron
python -m evaluation.visualize data/reports/VG.pdf --pages 11   # outputs/structure/VG_p11_heron.png
python -m evaluation.compare --pdf data/reports/VG.pdf --layout heron   # outline of any PDF
```

Placement files are tied to the PDF by its SHA-256, so rebuilding a corpus
document invalidates them. Add ready PDF+DOCX pairs (e.g. exported from
Google Docs) without rebuilding the corpus:
`python -m evaluation.corpus.build --external <folder> --no-scenarios`.

## Architecture

```mermaid
flowchart LR
    PDF --> E["Physical engine<br/>pdfplumber (PDFBox as control)"]
    E --> A["Shared assembly<br/>chars → style runs"]
    A --> P["Physical UDM<br/>runs + rules + styles"]
    P --> B["Structure builder<br/>(heuristics)"]
    PDF --> R["Page images"] --> M["Layout model (heron)<br/>placements"]
    M --> B
    B --> L["Logical UDM<br/>sections, headings, lists, tables"]
    L --> O["Outline / JSON / Markdown"]
```

| Package | Responsibility |
| --- | --- |
| `src/udm` | Unified Document Model: physical layer (text runs, rules, styles), logical layer (paragraphs, headings, lists, tables, page furniture, sections), metadata, JSON serialisation |
| `src/reconstruction/physical` | Engine adapters (pdfplumber, PDFBox). Adapters only report characters and vector graphics; `assembly.py` turns them into style-homogeneous runs the same way for every engine |
| `src/reconstruction/layout` | Layout models: Heron detector, label normalisation, placement files (JSON) and attaching them to the UDM, `detect` CLI |
| `src/reconstruction/logical` | Structure builder: watermark filter, fusion of placements with text, ruled / borderless / placement tables, page furniture, column-aware reading order, paragraphs, lists, table of contents, heading detection and levels, section nesting. Without placements it is purely heuristic (the baseline) |
| `evaluation/corpus` | DOCX test-document generator (10 scenarios), DOCX → tagged PDF via LibreOffice, robustness variants |
| `evaluation` | Ground truth read from DOCX semantics, outline format, structure metrics, engine comparison and report |

### Engines

| Engine | Role | Text geometry | Vector graphics | Notes |
| --- | --- | --- | --- | --- |
| pdfplumber | **primary** | chars | individual line segments and rectangles | MIT, pure Python (pdfminer.six underneath). Only the char/graphics API is used, **never `extract_text()`**, which merges words in many real reports |
| PDFBox | **control** | chars (direction-adjusted) | yes (`GraphicsReader`) | Apache-2.0, needs Java; independent implementation used to cross-check results |

### Ground truth

Ground truth is read from the **DOCX semantics**, not from appearance:
`Title` / `Heading N` styles and `w:outlineLvl` → headings, numbering /
`List …` styles → list items (with level), `w:tbl` with `gridSpan` and
`vMerge` → tables, header/footer parts → page furniture. Any DOCX can be
added: `python -m evaluation.corpus.build --extra path/to/docx_folder`.

### Metrics

`text_f1`, `reading_order`, `heading_f1`, `heading_level` (rank-normalised),
`hierarchy` (correct parent heading), `paragraph_f1`, `list_f1`,
`list_level`, `table_f1`, `table_cells`, `furniture_f1`. See
`evaluation/metrics.py` for definitions.

## Technology Stack

- Python 3.12 (dataclasses with slots, strict Pyright for `src`)
- pdfplumber (pdfminer.six) as the primary engine, Apache PDFBox as the control engine
- python-docx + LibreOffice for the test corpus
- Local processing only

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


## Update — 2026-12-15 (b)

### 33 — Pivot from visual reconstruction to structure and hierarchy

Status: IMPLEMENTED AND VERIFIED (synthetic corpus)

The benchmark had drifted towards visual fidelity (fonts, glyph geometry,
styles). The POC goal is structure and hierarchy, so the project was
refocused.

Removed:

- `benchmark/` (ReportLab generator, font registry, glyph/char reference
  data, evaluation framework) and `evaluation_correctness_audit.txt`.
  Everything remains available in git history.
- From the UDM: character/glyph geometry, Deep Reconstruction, colour
  objects, border/cell/table/page-layout styles, table row/column objects,
  TOC and reference objects. Schema version 2.0.

Added:

- Shared physical assembly (chars → runs, split at large gaps and at
  vertical rules) so every engine is processed identically.
- PDFBox: vector graphics (`GraphicsReader`), colour operators,
  direction-adjusted coordinates and crop-box handling.
- pypdfium2: path/image objects, loose (typographic) character boxes.
- pypdf: estimated run geometry, `re`/`m`/`l` rules.
- pikepdf: tagged-PDF structure tree reader (headings, lists, tables with
  spans, pagination artifacts) – a "declared structure" baseline.
- Heuristic structure builder (`src/reconstruction/logical`).
- DOCX corpus (10 scenarios incl. UK fees leaflet and medical discharge
  summary), ground truth from DOCX semantics, 4 robustness variants per
  document (`rot90`, `offset`, `untagged`, `notounicode`).
- Structure metrics, comparison CLI and report.
- Tests rewritten: 21 tests (UDM, builder, metrics, end-to-end).

Results (synthetic corpus, 10 documents):

| Engine | Original | rot90 | offset | untagged | notounicode |
| --- | ---: | ---: | ---: | ---: | ---: |
| pdfplumber | 1.00 | 1.00 | 1.00 | 1.00 | 0.06 |
| pdfminer | 1.00 | 1.00 | 1.00 | 1.00 | 0.06 |
| pypdfium2 | 1.00 | 1.00 | 1.00 | 1.00 | 0.00 |
| PDFBox | 1.00 | 1.00 | 1.00 | 1.00 | 0.02 |
| pypdf | 0.96 | 0.96 | 0.96 | 0.96 | 0.03 |
| pikepdf (tags) | 1.00 | 1.00 | 1.00 | 0.00 | 0.00 |

Findings:

- All initial differences between pdfplumber, pdfminer, pypdfium2 and
  PDFBox were adapter bugs (ligature boxes, colour operators, rotation,
  crop box), not engine limitations. Adapter quality matters more than
  the engine.
- pypdf lacks glyph widths: adjacent table cells and footers merge.
- pikepdf is only as good as the tags; LibreOffice flattens nested lists.
- No engine can read text without `/ToUnicode` maps → OCR fallback needed.
- The builder was tuned on this corpus and the corpus is clean
  (LibreOffice output). Scores of 1.00 do not transfer to real-world PDFs.

Limitations / next steps:

- Evaluate on real UK fees PDFs (bank publications) with hand-checked
  ground truth; add held-out synthetic scenarios not used for tuning.
- Footnotes, figures/captions of images, TOC, multi-level auto-numbered
  headings, table header detection for borderless tables.
- OCR fallback for pages without usable text.
- Pyright strict verification of the new code (not run in this session).


## Update — 2026-12-16

### 34 — Engine selection: pdfplumber (primary) + PDFBox (control)

Status: IMPLEMENTED

Decision based on three public annual reports (Baillie Gifford, L&G,
Vanguard; 627 pages), processed through the SDR pipeline:

| Engine | Operating Charges | Direct Transaction Costs | Words vs PDFBox (BG / L&G / VG) | Time (627 pages) |
| --- | ---: | ---: | --- | ---: |
| PDFBox | 398 | 223 | – | 73 s |
| pdfminer.six | 398 | 223 | 100 / 100 / 100 % | 27 s |
| pdfplumber (chars) | 398 | 223 | 100 / 100 / 100 % | 33 s |
| pypdfium2 (fixed adapter) | 398 | 223 | 98.2 / 99.9 / 100 % | 34 s |
| pypdf | 398 | 223 | 99.4 / 99.3 / 95.4 % | 8 s |
| pdfplumber `extract_text()` | 46 | 37 | 24.6 / 100 / 29.1 % | – |

Findings:

- The poor pdfplumber results of the earlier benchmark come from
  `extract_text()` (word segmentation), not from character extraction.
  Characters from pdfplumber are identical to pdfminer.six.
- pdfplumber and PDFBox (independent implementations) agree 100 % on words.
- For tables, pdfplumber/pdfminer report individual line segments; the
  pypdfium2 adapter only had path bounding boxes, which merges grid lines.

Changes:

- Kept adapters: pdfplumber (primary, default engine) and PDFBox (control).
- Removed adapters: pypdfium2, pdfminer (duplicate of pdfplumber), pypdf,
  pikepdf (tagged-structure reader; the target reports are untagged).
- Removed the `untagged` robustness variant (only relevant to pikepdf).
- Dependencies: pypdf and pypdfium2 dropped; pikepdf kept for the corpus
  builder only.


## Update — 2026-12-16 (b)

### 35 — Layout model placements fused with text (no table-structure model yet)

Status: IMPLEMENTED; full measurement pending (needs placements for the
whole corpus, produced on the GPU machine)

Added:

- UDM: `LayoutPlacement` on physical pages (kind, box, confidence, model);
  `placement_id` on logical elements (provenance); `TableOfContents`;
  `Table.structure_source` ("rules" / "alignment"); `TextFragment.rotation`.
- `src/reconstruction/layout`: Heron detector, placement files, `detect` CLI.
- Builder:
  - watermark filter (diagonal text; very light, oversized text) in both modes;
  - placements decide the kind of element: page header/footer (with the fund
    name as page context), title, section header, table, list item,
    footnote, caption, table of contents, text;
  - when the model hesitates between two kinds for one area: table beats
    text; a heading is kept only if its typography looks like a heading;
  - tables inside a table placement: rules if they form a grid, otherwise
    a projection of text extents (handles right-aligned numbers). This is
    the **baseline** for a table-structure model;
  - heading levels, reading order, sections and tables across pages are
    still computed by SDR.
- Ground truth: Word complex fields (`fldChar`) and TOC content controls
  (`w:sdt`); new `toc_entry` kind and `toc_f1` metric.
- Comparison: configurations `pdfplumber` (baseline) and
  `pdfplumber+heron`; averages only over documents where every
  configuration ran. `evaluation.visualize` draws the built structure on
  the page.
- Corpus: `X_UKFees_gdocs` (Google Docs export) added via `--external`.

First observations (placements from the smoke test, 20 pages):

- Vanguard / Baillie Gifford / L&G comparative tables: complete rows and
  columns with the model; without it the tables fall apart.
- Google Docs document: baseline 0.43; with placements on only 5 of 14
  pages already 0.64.
- Weak spots of the alignment baseline, visible on L&G: cells wrapping
  onto two lines become two rows ("Operating charges / (calculated on
  average price)").
- Footnote markers in superscript are glued to the text ("Operating
  Charges2", "100.001" = 100.00 + footnote 1). Not solved yet.

### 36 — First full measurement with the layout model; fixes

Status: IMPLEMENTED

Placements for the whole corpus (44 PDFs incl. variants) and the three
annual reports (627 pages, ~33 ms/page incl. rendering on RTX 5060 Ti).

First run: `pdfplumber+heron` 0.94 vs baseline 0.95 – the model helped
tables but hurt elsewhere. Causes and fixes:

| Problem | Fix |
| --- | --- |
| Pull quote in large italics labelled section header took the top heading level (S10) | a model heading ending like a sentence (".", "!") becomes text; numbered headings and "?" headings are kept |
| Key-value table inside one "text" placement became paragraphs (S09) | borderless tables are also detected inside text placements |
| Bold lead-in "Important:" labelled section header (S07) | heading covering only the start of a line joins the text that continues the line |
| Same heading style split into levels by upper case / missing number (Google Docs doc) | heading levels from model headings ignore upper case; unnamed = first-level numbered |
| `heron.py` failed strict Pyright | transformers objects handled as `Any` |

After the fixes (original documents, pdfplumber):

| Configuration | overall | heading_level | hierarchy | table_f1 | table_cells | Google Docs doc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | 0.95 | 0.93 | 0.93 | 0.75 | 0.75 | 0.43 |
| + heron | **0.98** | 1.00 | 1.00 | 1.00 | 0.97 | **0.79** |

Caveat: these fixes were made while looking at the same corpus that is
measured, so part of the gain is fitting to it. Report pages checked by eye
did not change. A held-out set (pages of real reports with hand-checked
structure) is needed before drawing conclusions.

Still open: Heron missed the table of contents of the Google Docs document
(entries become a list); footnote markers in superscript glued to text;
multi-line table cells split into rows (alignment baseline).


### 37 — Hand-checked report tables; table-structure model (TATR)

Status: IMPLEMENTED (TATR not yet run: needs the GPU)

Ground truth: 18 tables from the three annual reports (comparative tables,
statement of total return, change in net assets, notes), drafted from the
current output and corrected by hand (`evaluation/tables/`). Metric: every
value is a triple (row label, column header, value); it counts only if both
its row and its column (period) are right. Predicted rows are taken by
position, so one program table spanning two checked tables (two share
classes under one printed header) is split between them.

Alignment baseline (`pdfplumber+heron`): F1 **0.70**; every value is read
(value recall 1.00), so all errors are structure:

| Error | Tables |
| --- | --- |
| period / unit row not taken as header ("2025", "£'000" look like numbers) | BG p42, BG p48 |
| wrapped row labels split into several rows | LG p20, VG p24 |
| parts of one table without a header (Performance / Other Information / Prices boxes) | LG p39 |
| superscript footnote markers glued to values ("100.001") | BG p38, BG p41, VG p24 |
| component and total columns merged | LG p20 |

Table Transformer v1.1 (`microsoft/table-transformer-structure-recognition-v1.1-all`,
MIT, PubTables-1M + FinTabNet.c) runs on each table placement
(`python -m src.reconstruction.tables.detect`) and stores raw rows, columns,
header and spanning-cell boxes in `<pdf>.tables.tatr.json`. The grid is built
from them (`src/reconstruction/tables/grid.py`): text fragments go to the row
and column they overlap most; header rows = rows inside the column-header
box; spanning cells merge only when at most one covered cell has text.
Compare with `python -m evaluation.tables.score --tables tatr`.

Results on the 18 hand-checked tables (TATR run on RTX 5060 Ti: ~20 ms per
table incl. rendering, 956 tables of the three reports in 22 s):

| Grid inside table placements | F1 | with `--style-headers` |
| --- | ---: | ---: |
| text alignment | 0.70 | 0.74 |
| TATR | **0.85** | 0.85 |

TATR fixes spanning period headers (BG p42 t2), wrapped labels (LG p20 t1)
and unit/period header rows (BG p48). Header rows from typography help the
alignment grid (BG p48: periods printed in colour) but add nothing to TATR,
which finds the header rows itself. The first TATR run scored 0.74 because
superscript footnote markers were put before the label in a cell
("1 Opening Net Asset Value"); cell text is now ordered by line.

Still wrong with TATR: a period header over two columns seen over one only
(BG p42 t1), a subtotal row without label merged with the row above (LG p20
t2), parts of one table without the header (LG p39), footnote markers glued
to text ("100.001", "Note1").

### 38 — Table context: whose values a table holds

Status: IMPLEMENTED (ground truth for 3 of 18 tables so far)

A value is useful only if it is known whose it is: which fund, share class
and statement. Every table now has `context` (general to specific, each item
pointing to its source element) and every row `row_context`
(`src/reconstruction/logical/context.py`):

* page headers of the table's page (fund name in umbrella reports), section
  headings ("continued" removed), short paragraphs right before the table
  (statement titles) and the caption;
* an empty heading followed by same-level headings on the same page groups
  them (class heading above table titles printed in the same style); a
  heading followed by one starting in lower case is one wrapped heading;
* label-only rows inside the table give each row its class and section
  ("GBP Inc" / "Performance"); label lines in different styles are split;
  footnote-only labels are ignored.

Metric: `python -m evaluation.tables.context` (and section 3 of the
benchmark) – share of the hand-written context items found for every row
of the checked tables. On the 3 tables with a context the layout-model
configurations find all items; these are the tables the rules were written
on, so the number proves nothing until the other tables have a context.
