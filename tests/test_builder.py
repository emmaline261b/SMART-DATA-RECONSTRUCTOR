"""Unit tests of the heuristic structure builder on hand-made pages."""

from src.reconstruction.logical.builder import build_logical
from src.reconstruction.physical.assembly import PageAssembler, RawChar, RawGraphic, style_from_font
from src.udm import PageGeometry, PhysicalDocument
from evaluation.outline import outline_from_udm

BODY = style_from_font("Body", 10)
BOLD = style_from_font("Body-Bold", 10)
H1 = style_from_font("Body-Bold", 16)
H2 = style_from_font("Body-Bold", 13)


def _text(page: PageAssembler, text: str, x: float, y: float, style=BODY) -> None:  # type: ignore[no-untyped-def]
    size = style.font_size or 10
    advance = size * 0.5
    for i, ch in enumerate(text):
        page.add_char(RawChar(ch, x + i * advance, y - size * 0.8, x + (i + 1) * advance, y + size * 0.2, style))


def _document(*pages_content) -> PhysicalDocument:  # type: ignore[no-untyped-def]
    doc = PhysicalDocument()
    for number, fill in enumerate(pages_content, start=1):
        page = PageAssembler(number, PageGeometry(595, 842, 0), doc.styles)
        fill(page)
        doc.pages.append(page.build())
    return doc


def _outline(doc: PhysicalDocument):  # type: ignore[no-untyped-def]
    return outline_from_udm("test", doc, build_logical(doc))


def test_headings_levels_and_paragraphs() -> None:
    def fill(p: PageAssembler) -> None:
        _text(p, "Fees and charges", 72, 100, H1)
        _text(p, "This leaflet explains our fees.", 72, 130)
        _text(p, "It continues on a second line.", 72, 142)
        _text(p, "Everyday banking", 72, 175, H2)
        _text(p, "We do not charge for this account.", 72, 200)

    blocks = _outline(_document(fill)).blocks
    kinds = [(b.kind, b.level) for b in blocks]
    assert kinds == [("title", 0), ("paragraph", None), ("heading", 1), ("paragraph", None)]
    assert blocks[1].text == "This leaflet explains our fees. It continues on a second line."


def test_list_items_and_levels() -> None:
    def fill(p: PageAssembler) -> None:
        _text(p, "Things to know:", 72, 100)
        _text(p, "• First item", 80, 120)
        _text(p, "• Nested item", 100, 134)
        _text(p, "• Second item", 80, 148)
        _text(p, "Closing paragraph.", 72, 180)

    blocks = _outline(_document(fill)).blocks
    items = [(b.text, b.level) for b in blocks if b.kind == "list_item"]
    assert items == [("• First item", 0), ("• Nested item", 1), ("• Second item", 0)]


def test_ruled_table_with_merged_cell() -> None:
    def fill(p: PageAssembler) -> None:
        # 3 columns x 2 rows; first row spans all columns (no inner rules)
        xs, ys = [72, 200, 300, 400], [100, 120, 140]
        for y in ys:
            p.add_graphic(RawGraphic(xs[0], y, xs[-1], y + 0.5, kind="line"))
        for x in (xs[0], xs[-1]):
            p.add_graphic(RawGraphic(x, ys[0], x + 0.5, ys[-1], kind="line"))
        for x in xs[1:-1]:
            p.add_graphic(RawGraphic(x, ys[1], x + 0.5, ys[2], kind="line"))
        _text(p, "International payments", 76, 114, BOLD)
        _text(p, "SEPA", 76, 134)
        _text(p, "Free", 204, 134)
        _text(p, "£9.50", 304, 134)
        _text(p, "Text after the table.", 72, 170)

    blocks = _outline(_document(fill)).blocks
    table = next(b for b in blocks if b.kind == "table")
    assert (table.rows, table.columns) == (2, 3)
    spans = {(c.row, c.column): (c.column_span, c.text) for c in table.cells or []}
    assert spans[(0, 0)] == (3, "International payments")
    assert spans[(1, 2)] == (1, "£9.50")


def test_repeated_header_and_page_number_are_furniture() -> None:
    def page(n: int):  # type: ignore[no-untyped-def]
        def fill(p: PageAssembler) -> None:
            _text(p, "Northbridge Bank plc", 72, 40)
            _text(p, f"Body text on page {n}.", 72, 200)
            _text(p, f"Page {n} of 2", 280, 810)
        return fill

    outline = _outline(_document(page(1), page(2)))
    assert [b.text for b in outline.blocks] == ["Body text on page 1.", "Body text on page 2."]
    assert {f.kind for f in outline.furniture} == {"page_header", "page_number"}


def test_two_columns_are_read_column_by_column() -> None:
    def fill(p: PageAssembler) -> None:
        for i in range(4):
            _text(p, f"left line {i} of the first column", 72, 100 + i * 12)
            _text(p, f"right line {i} of the second column", 320, 100 + i * 12)

    text = " ".join(b.text for b in _outline(_document(fill)).blocks)
    assert text.index("left line 3") < text.index("right line 0")


def test_borderless_key_value_table() -> None:
    def fill(p: PageAssembler) -> None:
        for i, (key, value) in enumerate([("Patient name", "Jane SAMPLE"), ("Date of birth", "01/02/1960"),
                                          ("Hospital number", "H1234567")]):
            _text(p, key, 72, 100 + i * 14)
            _text(p, value, 220, 100 + i * 14)

    table = next(b for b in _outline(_document(fill)).blocks if b.kind == "table")
    assert (table.rows, table.columns) == (3, 2)
