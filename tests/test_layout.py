"""Layout placements: cleaning, storage and fusion with text."""

from pathlib import Path

import pytest

from evaluation.outline import outline_from_udm
from src.reconstruction.layout import (
    DetectedPlacement,
    PageSize,
    PlacementFile,
    attach_placements,
    load_and_attach,
    placement_kind,
)
from src.reconstruction.logical.builder import build_logical
from src.reconstruction.logical.placements import clean_placements, remove_watermarks
from src.reconstruction.physical.assembly import PageAssembler, RawChar, style_from_font
from src.udm import BoundingBox, LayoutPlacement, PageGeometry, PhysicalDocument, TextFragment, TextStyle
from src.udm.logical import Note, PageDecoration, Table, TableOfContents

BODY = style_from_font("Body", 10)
BOLD = style_from_font("Body-Bold", 10)


def _text(page: PageAssembler, text: str, x: float, y: float, style: TextStyle = BODY, *, right: bool = False) -> None:
    size = style.font_size or 10
    advance = size * 0.5
    start = x - len(text) * advance if right else x
    for i, ch in enumerate(text):
        page.add_char(RawChar(ch, start + i * advance, y - size * 0.8, start + (i + 1) * advance, y + size * 0.2, style))


def _placement(pid: str, kind: str, box: tuple[float, float, float, float], confidence: float = 0.9) -> LayoutPlacement:
    return LayoutPlacement(pid, placement_kind(kind), BoundingBox(*box), confidence, "test-model", kind)


def _page(fill, placements: list[LayoutPlacement]) -> PhysicalDocument:  # type: ignore[no-untyped-def]
    doc = PhysicalDocument()
    page = PageAssembler(1, PageGeometry(595, 842, 0), doc.styles)
    fill(page)
    built = page.build()
    built.layout_placements = placements
    doc.pages.append(built)
    return doc


# ============================================================
# labels, cleaning, watermarks
# ============================================================


def test_placement_kind_normalisation() -> None:
    assert placement_kind("Section-header") == "section_header"
    assert placement_kind("Document Index") == "document_index"
    assert placement_kind("checkbox_selected") == "checkbox"
    assert placement_kind("something new") == "other"


def test_clean_prefers_table_over_text_on_same_area() -> None:
    kept, _ = clean_placements([
        _placement("a", "text", (70, 600, 530, 650), 0.65),
        _placement("b", "table", (71, 601, 531, 651), 0.55),
    ])
    assert [p.kind for p in kept] == ["table"]


def test_clean_keeps_uncertain_heading_with_alternative() -> None:
    kept, alternatives = clean_placements([
        _placement("a", "list_item", (90, 70, 180, 87), 0.74),
        _placement("b", "section_header", (90, 70, 180, 87), 0.52),
    ])
    assert [p.kind for p in kept] == ["section_header"]
    assert alternatives == {"b": "list_item"}


def test_clean_drops_weak_and_nested_placements() -> None:
    kept, _ = clean_placements([
        _placement("t", "table", (50, 100, 550, 400), 0.95),
        _placement("x", "text", (60, 120, 300, 140), 0.9),   # inside the table
        _placement("w", "text", (60, 500, 300, 520), 0.3),   # too weak
        _placement("p", "text", (60, 450, 300, 470), 0.8),
    ])
    assert [p.id for p in kept] == ["t", "p"]


def test_remove_watermarks() -> None:
    doc = PhysicalDocument()
    body = doc.styles.register(TextStyle("Arial", 10, color="#000000"))
    huge_light = doc.styles.register(TextStyle("Arial", 80, color="#dddddd"))
    box = BoundingBox(0, 0, 10, 10)
    fragments = [
        TextFragment("body", "Fees and charges " * 5, box, body),
        TextFragment("diag", "W", box, body, rotation=45.0),
        TextFragment("vert", "Total", box, body, rotation=90.0),
        TextFragment("light", "DRAFT", box, huge_light),
    ]
    assert [f.id for f in remove_watermarks(fragments, doc.styles)] == ["body", "vert"]


# ============================================================
# fusion
# ============================================================


def test_page_header_and_footer_placements_become_decorations() -> None:
    def fill(p: PageAssembler) -> None:
        _text(p, "Example Global Equity Fund", 72, 40)
        _text(p, "Body text of the page.", 72, 200)
        _text(p, "7", 290, 810)

    doc = _page(fill, [
        _placement("h", "page_header", (70, 28, 300, 45)),
        _placement("f", "page_footer", (285, 800, 300, 815)),
        _placement("t", "text", (70, 188, 300, 205)),
    ])
    logical = build_logical(doc)
    decorations = [logical.elements[i] for i in logical.page_decoration_ids]
    assert all(isinstance(d, PageDecoration) for d in decorations)
    assert {(d.kind, d.placement_id) for d in decorations if isinstance(d, PageDecoration)} == {
        ("page_header", "h"), ("page_number", "f"),
    }
    assert [b.text for b in outline_from_udm("t", doc, logical).blocks] == ["Body text of the page."]


def test_section_header_placement_wins_over_body_typography() -> None:
    def fill(p: PageAssembler) -> None:
        _text(p, "Charges", 72, 100)                      # body size, not bold
        _text(p, "We do not charge for this account.", 72, 130)

    doc = _page(fill, [
        _placement("s", "section_header", (70, 88, 120, 105)),
        _placement("t", "text", (70, 118, 300, 135)),
    ])
    blocks = outline_from_udm("t", doc, build_logical(doc)).blocks
    assert [(b.kind, b.text) for b in blocks][0] == ("heading", "Charges")
    # Without placements the same text is just a paragraph.
    plain = outline_from_udm("t", doc, build_logical(doc, use_placements=False)).blocks
    assert plain[0].kind == "paragraph"


def test_uncertain_heading_falls_back_when_typography_disagrees() -> None:
    def fill(p: PageAssembler) -> None:
        _text(p, "1. First step of the process", 72, 100)
        _text(p, "Closing paragraph.", 72, 130)

    doc = _page(fill, [
        _placement("a", "list_item", (70, 88, 300, 105), 0.74),
        _placement("b", "section_header", (70, 88, 300, 105), 0.52),
        _placement("t", "text", (70, 118, 300, 135)),
    ])
    blocks = outline_from_udm("t", doc, build_logical(doc)).blocks
    assert blocks[0].kind == "list_item"


def test_table_placement_with_right_aligned_numbers_and_label_rows() -> None:
    def fill(p: PageAssembler) -> None:
        _text(p, "GBP Acc", 72, 100)
        _text(p, "31 Oct 2025", 400, 100, right=True)
        _text(p, "31 Oct 2024", 500, 100, right=True)
        _text(p, "Change in net assets per share", 72, 118, BOLD)          # spanning label row
        rows = [("Operating charges", "(£0.53)", "(£0.50)"), ("Closing net asset value", "£116,646,307", "£95,606,000")]
        for i, (label, a, b) in enumerate(rows):
            y = 136 + 18 * i
            _text(p, label, 72, y)
            _text(p, a, 400, y, right=True)   # right-aligned numbers of different widths
            _text(p, b, 500, y, right=True)

    doc = _page(fill, [_placement("tab", "table", (60, 85, 510, 180))])
    logical = build_logical(doc)
    table = next(e for e in logical.elements.values() if isinstance(e, Table))
    assert table.placement_id == "tab"
    assert table.structure_source == "alignment"
    assert table.column_count == 3

    cells = {(c.row, c.column): c.text for c in outline_from_udm("t", doc, logical).blocks[0].cells or []}
    assert cells[(2, 1)] == "(£0.53)"
    assert cells[(3, 1)] == "£116,646,307"
    assert cells[(3, 2)] == "£95,606,000"
    assert cells[(1, 0)] == "Change in net assets per share"


def test_document_index_and_footnote_placements() -> None:
    def fill(p: PageAssembler) -> None:
        _text(p, "Contents", 72, 80, BOLD)
        _text(p, "About the Company ........ 1", 72, 100)
        _text(p, "Global Equity Fund ........ 17", 72, 114)
        _text(p, "* Collectively these comprise the report.", 72, 780)

    doc = _page(fill, [
        _placement("toc", "document_index", (70, 70, 300, 120)),
        _placement("fn", "footnote", (70, 770, 300, 785)),
    ])
    logical = build_logical(doc)
    toc = next(e for e in logical.elements.values() if isinstance(e, TableOfContents))
    assert [e.target_page for e in toc.entries] == [None, "1", "17"]  # "Contents" title, then two entries
    notes = [logical.elements[i] for i in logical.note_ids]
    assert len(notes) == 1 and isinstance(notes[0], Note) and notes[0].placement_id == "fn"


# ============================================================
# storage
# ============================================================


def test_placement_file_round_trip_and_attach(tmp_path: Path) -> None:
    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")
    stored = PlacementFile("doc.pdf", __import__("hashlib").sha256(b"%PDF-1.4 fake").hexdigest(), "heron", "model", 0.5,
                           [PageSize(1, 595, 842)],
                           [DetectedPlacement(1, "table", BoundingBox(10, 20, 110, 220), 0.9, "Table")])
    path = tmp_path / "doc.placements.heron.json"
    stored.save(path)

    loaded = PlacementFile.load(path)
    assert loaded.placements[0].kind == "table" and loaded.placements[0].source_label == "Table"

    doc = PhysicalDocument()
    doc.pages.append(PageAssembler(1, PageGeometry(595, 842, 0), doc.styles).build())
    assert load_and_attach(doc, pdf, path) == 1
    placement = doc.pages[0].layout_placements[0]
    assert placement.bbox == BoundingBox(10, 20, 110, 220) and placement.source == "model"

    pdf.write_bytes(b"%PDF-1.4 changed")
    with pytest.raises(ValueError):
        load_and_attach(doc, pdf, path)


def test_attach_scales_to_page_size() -> None:
    stored = PlacementFile("x.pdf", "0", "heron", "model", 0.5, [PageSize(1, 300, 400)],
                           [DetectedPlacement(1, "text", BoundingBox(30, 40, 60, 80), 0.9, "Text")])
    doc = PhysicalDocument()
    doc.pages.append(PageAssembler(1, PageGeometry(600, 800, 0), doc.styles).build())
    attach_placements(doc, stored)
    assert doc.pages[0].layout_placements[0].bbox == BoundingBox(60, 80, 120, 160)


def test_run_in_bold_lead_is_not_a_heading() -> None:
    def fill(p: PageAssembler) -> None:
        _text(p, "Important:", 72, 100, BOLD)
        _text(p, "you may be charged for late payments.", 130, 100)

    doc = _page(fill, [
        _placement("h", "section_header", (70, 88, 125, 105)),
        _placement("t", "text", (128, 88, 330, 105)),
    ])
    blocks = outline_from_udm("t", doc, build_logical(doc)).blocks
    assert [(b.kind, b.text) for b in blocks] == [("paragraph", "Important: you may be charged for late payments.")]


def test_sentence_in_large_type_is_not_a_heading_but_numbered_heading_is() -> None:
    big = style_from_font("Body", 16)

    def fill(p: PageAssembler) -> None:
        _text(p, "“Structure matters more than style.”", 72, 100, big)
        _text(p, "Body text follows here.", 72, 130)
        _text(p, "4. Charges.", 72, 160, big)
        _text(p, "More body text.", 72, 190)

    doc = _page(fill, [
        _placement("q", "section_header", (70, 85, 330, 105)),
        _placement("t", "text", (70, 118, 300, 135)),
        _placement("n", "section_header", (70, 145, 150, 165)),
        _placement("u", "text", (70, 178, 300, 195)),
    ])
    kinds = [(b.kind, b.text) for b in outline_from_udm("t", doc, build_logical(doc)).blocks]
    assert kinds[0][0] == "paragraph"
    # kept as a heading (here the only one on page 1, so it becomes the title)
    assert any(kind in ("heading", "title") and text == "4. Charges." for kind, text in kinds)


def test_key_value_table_inside_text_placement() -> None:
    def fill(p: PageAssembler) -> None:
        for i, (key, value) in enumerate([("Patient name", "Jane SAMPLE"), ("Date of birth", "01/02/1960"),
                                          ("Hospital number", "H1234567")]):
            _text(p, key, 72, 100 + i * 14)
            _text(p, value, 220, 100 + i * 14)

    doc = _page(fill, [_placement("kv", "text", (70, 88, 300, 135))])
    table = next(b for b in outline_from_udm("t", doc, build_logical(doc)).blocks if b.kind == "table")
    assert (table.rows, table.columns) == (3, 2)
