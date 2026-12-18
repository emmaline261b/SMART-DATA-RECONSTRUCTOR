"""Grid building from table-structure model output (no model needed)."""

from pathlib import Path

from src.reconstruction.tables import StructureFile, StructureObject, TableStructure, table_from_structure
from src.udm.geometry import BoundingBox
from src.udm.physical import TextFragment


def _f(i: int, text: str, x0: float, y0: float, x1: float, y1: float) -> TextFragment:
    return TextFragment(f"f{i}", text, BoundingBox(x0, y0, x1, y1), None)


def _o(label: str, x0: float, y0: float, x1: float, y1: float, confidence: float = 0.9) -> StructureObject:
    return StructureObject(label, confidence, BoundingBox(x0, y0, x1, y1))


def _structure() -> TableStructure:
    # 4 rows (two header rows, a wrapped label, a plain row) x 3 columns.
    return TableStructure(1, BoundingBox(0, 0, 300, 100), [
        _o("table row", 0, 0, 300, 10),
        _o("table row", 0, 10, 300, 20),
        _o("table row", 0, 20, 300, 50),
        _o("table row", 0, 50, 300, 70),
        _o("table row", 0, 51, 300, 69, confidence=0.6),  # duplicate of the last row
        _o("table column", 0, 0, 150, 100),
        _o("table column", 150, 0, 220, 100),
        _o("table column", 220, 0, 300, 100),
        _o("table column header", 0, 0, 300, 20),
        _o("table spanning cell", 150, 0, 300, 10),
    ])


def _fragments() -> list[TextFragment]:
    return [
        _f(1, "For the year", 180, 2, 260, 9),
        _f(2, "2025", 190, 11, 210, 18),
        _f(3, "2024", 260, 11, 280, 18),
        _f(4, "Amounts received", 5, 22, 100, 30),
        _f(5, "on issue of units", 5, 32, 100, 40),
        _f(6, "236,201", 170, 32, 210, 40),
        _f(7, "555,511", 250, 32, 290, 40),
        _f(8, "Dilution levy", 5, 55, 80, 63),
        _f(9, "15", 200, 55, 210, 63),
    ]


def test_wrapped_label_stays_in_one_row_and_header_spans() -> None:
    table = table_from_structure(1, _structure(), _fragments())
    assert table is not None
    assert table.source == "tatr"
    assert (table.rows, table.columns) == (4, 3)  # duplicate row dropped
    by_position = {(c.row, c.column): c for c in table.cells}

    label = by_position[(2, 0)]
    assert [f.text for f in label.fragments] == ["Amounts received", "on issue of units"]
    assert [f.text for f in by_position[(2, 1)].fragments] == ["236,201"]
    assert table.header_rows == 2

    span = by_position[(0, 1)]
    assert (span.row_span, span.column_span) == (1, 2)


def test_no_columns_gives_no_table() -> None:
    structure = TableStructure(1, BoundingBox(0, 0, 300, 100), [_o("table row", 0, 0, 300, 20)])
    assert table_from_structure(1, structure, _fragments()) is None


def test_structure_file_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "x.tables.tatr.json"
    StructureFile("x.pdf", "abc", "tatr", "model", 0.3, "x.placements.heron.json", [_structure()]).save(path)
    loaded = StructureFile.load(path)
    assert loaded.tables[0].area == BoundingBox(0, 0, 300, 100)
    assert len(loaded.tables[0].objects) == len(_structure().objects)
    assert {o.label for o in loaded.tables[0].of("table row", 0.5)} == {"table row"}


def test_spanning_cell_never_glues_two_values() -> None:
    structure = _structure()
    structure.objects.append(_o("table spanning cell", 150, 10, 300, 20, confidence=0.95))  # over "2025" and "2024"
    table = table_from_structure(1, structure, _fragments())
    assert table is not None
    texts = {(c.row, c.column): " ".join(f.text for f in c.fragments) for c in table.cells}
    assert texts[(1, 1)] == "2025" and texts[(1, 2)] == "2024"


def test_style_header_rows_compares_with_first_value_row() -> None:
    from src.reconstruction.logical.tables import DetectedCell, DetectedTable, style_header_rows
    from src.udm.styles import TextStyle

    styles = {"purple": TextStyle("Helv", 8.0, False, False, "#8a42ff"), "black": TextStyle("Helv", 8.0, False, False, "#000000")}

    def cell(row: int, column: int, text: str, style: str) -> DetectedCell:
        box = BoundingBox(column * 50, row * 10, column * 50 + 40, row * 10 + 8)
        return DetectedCell(row, column, 1, 1, box, [TextFragment(f"{row}{column}", text, box, style)])

    rows = [("2025", "purple"), ("£'000", "purple"), ("35", "black"), ("89", "purple")]  # last = coloured total
    table = DetectedTable(1, BoundingBox(0, 0, 100, 40), 4, 2,
                          [cell(r, 1, text, style) for r, (text, style) in enumerate(rows)], [0, 50, 100], ruled=False)
    assert style_header_rows(table, styles) == 2

    same = DetectedTable(1, BoundingBox(0, 0, 100, 40), 2, 2,
                         [cell(0, 1, "Cost", "black"), cell(1, 1, "10", "black")], [0, 50, 100], ruled=False)
    assert style_header_rows(same, styles) is None


def test_superscript_marker_stays_after_its_word() -> None:
    structure = _structure()
    fragments = _fragments() + [_f(10, "1", 81, 54, 84, 59)]  # small "1" set higher, after "Dilution levy"
    table = table_from_structure(1, structure, fragments)
    assert table is not None
    label = next(c for c in table.cells if (c.row, c.column) == (3, 0))
    assert [f.text for f in label.fragments] == ["Dilution levy", "1"]
