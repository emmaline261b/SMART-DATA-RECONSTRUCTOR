import json

import pytest

from src.udm import (
    BoundingBox,
    DocumentList,
    ListItem,
    PageGeometry,
    Paragraph,
    PhysicalPage,
    Section,
    Table,
    TableCell,
    TextFragment,
    TextStyle,
    UnifiedDocument,
    to_dict,
    to_json,
)
from src.udm.text import join_fragments, resolve_text


def _fragment(fid: str, text: str, x0: float, y0: float = 100, width: float | None = None) -> TextFragment:
    width = width if width is not None else len(text) * 5
    return TextFragment(fid, text, BoundingBox(x0, y0, x0 + width, y0 + 10))


@pytest.fixture
def document() -> UnifiedDocument:
    doc = UnifiedDocument()
    style = doc.physical.styles.register(TextStyle("Arial", 14.0, bold=True))
    heading = TextFragment("p1.r1", "Fees and charges", BoundingBox(50, 50, 250, 65), style)
    body = TextFragment("p1.r2", "We may change our fees.", BoundingBox(50, 80, 250, 92))
    doc.physical.pages.append(
        PhysicalPage("physical.page_1", 1, PageGeometry(595, 842, 0), text_fragments=[heading, body])
    )
    h = doc.logical.add(Paragraph("h1", "heading", [heading.id], heading_level=1))
    p = doc.logical.add(Paragraph("p1", "paragraph", [body.id]))
    section = Section("s1", 1, heading_id=h, content_ids=[p])
    doc.logical.content_ids.append(doc.logical.add(section))
    return doc


def test_bounding_box_properties() -> None:
    box = BoundingBox(10, 20, 110, 70)
    assert (box.width, box.height, box.center_x, box.center_y) == (100, 50, 60, 45)
    assert box.contains_point(60, 45)
    assert not box.contains_point(5, 45)


def test_style_registry_deduplicates() -> None:
    doc = UnifiedDocument()
    a = doc.physical.styles.register(TextStyle("Arial", 10.0))
    b = doc.physical.styles.register(TextStyle("Arial", 10.0))
    c = doc.physical.styles.register(TextStyle("Arial", 12.0))
    assert a == b != c
    assert len(doc.physical.styles.text_styles) == 2


def test_duplicate_logical_id_rejected(document: UnifiedDocument) -> None:
    with pytest.raises(ValueError):
        document.logical.add(Paragraph("h1", "paragraph"))


def test_logical_text_is_resolved_from_physical(document: UnifiedDocument) -> None:
    fragments = document.physical.fragment_index()
    heading = document.logical.elements["h1"]
    assert isinstance(heading, Paragraph)
    assert resolve_text(heading.source_references, fragments) == "Fees and charges"


def test_join_fragments_spacing() -> None:
    a = _fragment("a", "Hello", 0, width=25)
    b = _fragment("b", "world", 30)          # gap -> space
    c = _fragment("c", "s", 55.2, width=5)   # touching -> no space
    assert join_fragments([a, b, c]) == "Hello worlds"


def test_table_cell_lookup_honours_spans() -> None:
    table = Table("t", row_count=2, column_count=2, cells=[
        TableCell("c1", 0, 0, row_span=2), TableCell("c2", 0, 1), TableCell("c3", 1, 1),
    ])
    assert table.cell_at(1, 0) is table.cells[0]
    assert table.cell_at(1, 1) is table.cells[2]
    assert table.cell_at(2, 0) is None


def test_list_model() -> None:
    lst = DocumentList("l", "ordered", [ListItem("i1", level=0, marker="1."), ListItem("i2", level=1)])
    assert [item.level for item in lst.items] == [0, 1]


def test_json_serialization_round_trip(document: UnifiedDocument) -> None:
    data = json.loads(to_json(document))
    assert data == to_dict(document)
    assert data["schema_version"] == "2.0"
    assert data["logical"]["elements"]["h1"]["__type__"] == "Paragraph"


def test_json_rejects_non_finite(document: UnifiedDocument) -> None:
    document.physical.pages[0].text_fragments.append(
        TextFragment("bad", "x", BoundingBox(float("nan"), 0, 1, 1))
    )
    with pytest.raises(ValueError):
        to_json(document)
