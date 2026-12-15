"""Metrics sanity checks and an end-to-end run on the committed corpus."""

from pathlib import Path

import pytest

from evaluation.ground_truth import outline_from_docx
from evaluation.metrics import normalize, score_document
from evaluation.outline import Block, Cell, Outline

DOCS = Path(__file__).resolve().parents[1] / "evaluation" / "corpus" / "docs"


def _outline() -> Outline:
    return Outline("doc", [
        Block("title", "Fees", 0),
        Block("heading", "Everyday banking", 1),
        Block("paragraph", "We do not charge for this account."),
        Block("list_item", "First", 0),
        Block("table", cells=[Cell(0, 0, "Service"), Cell(0, 1, "Fee")], rows=1, columns=2),
        Block("heading", "Overdrafts", 1),
        Block("paragraph", "Interest is charged monthly."),
    ])


def test_identical_outline_scores_one() -> None:
    score = score_document(_outline(), _outline())
    assert score.overall == pytest.approx(1.0)


def test_missing_heading_lowers_heading_f1_only() -> None:
    predicted = _outline()
    predicted.blocks[5] = Block("paragraph", "Overdrafts")
    metrics = score_document(_outline(), predicted).metrics
    assert metrics["heading_f1"] is not None and metrics["heading_f1"] < 1
    assert metrics["text_f1"] == pytest.approx(1.0)


def test_heading_levels_are_compared_by_rank() -> None:
    predicted = _outline()
    for block in predicted.blocks:
        if block.kind == "heading":
            block.level = 2  # same relative structure, different absolute number
    assert score_document(_outline(), predicted).metrics["heading_level"] == pytest.approx(1.0)


def test_normalize_strips_markers_and_quotes() -> None:
    assert normalize("•  “Hello”  –  World", strip_marker=True) == '"hello" - world'
    assert normalize("12. Item", strip_marker=True) == "item"


@pytest.mark.skipif(not (DOCS / "S08_uk_fees.docx").exists(), reason="corpus not built")
def test_ground_truth_from_docx() -> None:
    outline = outline_from_docx(DOCS / "S08_uk_fees.docx")
    kinds = [b.kind for b in outline.blocks]
    assert kinds[0] == "title"
    assert kinds.count("table") == 4
    payments = [b for b in outline.blocks if b.kind == "table"][2]
    assert any(c.column_span == 3 for c in payments.cells or [])


@pytest.mark.skipif(not (DOCS / "S08_uk_fees.pdf").exists(), reason="corpus not built")
def test_end_to_end_pdfplumber_on_fees_leaflet() -> None:
    from evaluation.compare import extract

    truth = Outline.load(DOCS / "S08_uk_fees.gt.json")
    predicted, _ = extract(DOCS / "S08_uk_fees.pdf", "pdfplumber")
    assert score_document(truth, predicted).overall >= 0.95
