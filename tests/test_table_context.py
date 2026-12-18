"""Table context: whose values a table holds (fund, section, class, title)."""

from src.reconstruction.logical.context import attach_table_context, clean
from src.udm.geometry import BoundingBox
from src.udm.logical import LogicalDocument, PageDecoration, Paragraph, Section, Table, TableCell, TableContextEntry
from src.udm.physical import TextFragment


class _Doc:
    def __init__(self) -> None:
        self.logical = LogicalDocument()
        self.fragments: dict[str, TextFragment] = {}
        self._n = 0

    def frag(self, text: str, y: float = 0.0, style: str = "s") -> str:
        self._n += 1
        fid = f"f{self._n}"
        self.fragments[fid] = TextFragment(fid, text, BoundingBox(0, y, 50, y + 8), style)
        return fid

    def heading(self, text: str, level: int, page: int = 1, content: list[str] | None = None) -> str:
        self._n += 1
        p = Paragraph(f"p{self._n}", "heading", [self.frag(text)], heading_level=level, page_number=page)
        s = Section(f"s{self._n}", level, p.id, content or [])
        self.logical.add(p)
        self.logical.add(s)
        return s.id

    def paragraph(self, text: str, page: int = 1) -> str:
        self._n += 1
        p = Paragraph(f"p{self._n}", "paragraph", [self.frag(text)], page_number=page)
        self.logical.add(p)
        return p.id

    def table(self, rows: list[list[str]], header_rows: int = 0, page: int = 1) -> str:
        self._n += 1
        cells = [TableCell(f"t{self._n}c{r}_{c}", r, c, source_references=[self.frag(text, y=r * 10)])
                 for r, row in enumerate(rows) for c, text in enumerate(row) if text]
        t = Table(f"t{self._n}", len(rows), max(map(len, rows)), cells, list(range(header_rows)), [page])
        self.logical.add(t)
        return t.id


def _texts(entries: list[TableContextEntry]) -> list[str]:
    return [e.text for e in entries]


def test_clean_removes_continued() -> None:
    assert clean("Comparative Tables cont.") == "Comparative Tables"
    assert clean("5 Taxation (continued)") == "5 Taxation"
    assert clean("Trust Information continued") == "Trust Information"


def test_empty_heading_groups_following_same_level_headings_and_page_header() -> None:
    d = _Doc()
    t1 = d.table([["Opening value", "1.0"]])
    t2 = d.table([["Return after charges", "5%"]])
    sections = [
        d.heading("R-Class Distribution Units", 5),
        d.heading("Change in Net Asset Value per Unit", 5, content=[t1]),
        d.heading("Performance", 5, content=[t2]),
    ]
    top = d.heading("Comparative Tables continued", 2, content=sections)
    d.logical.content_ids.append(top)
    header = PageDecoration("h1", "page_header", [d.frag("Example Growth Fund")], page_number=1)
    d.logical.add(header)
    d.logical.page_decoration_ids.append(header.id)

    attach_table_context(d.logical, d.fragments)

    table2 = d.logical.elements[t2]
    assert isinstance(table2, Table)
    assert _texts(table2.context) == ["Example Growth Fund", "Comparative Tables", "R-Class Distribution Units", "Performance"]


def test_wrapped_heading_is_joined_not_grouped() -> None:
    d = _Doc()
    t1 = d.table([["Revenue", "10"]])
    t2 = d.table([["Opening net assets", "5"]])
    d.logical.content_ids += [
        d.heading("Statement of Total Return", 2),
        d.heading("for the year ended 15 December 2025", 2, content=[t1]),
        d.heading("Statement of Change in Net Assets", 2, content=[t2]),
    ]
    attach_table_context(d.logical, d.fragments)
    table1, table2 = d.logical.elements[t1], d.logical.elements[t2]
    assert isinstance(table1, Table) and isinstance(table2, Table)
    assert _texts(table1.context) == ["Statement of Total Return for the year ended 15 December 2025"]
    assert _texts(table2.context) == ["Statement of Change in Net Assets"]


def test_short_paragraph_before_table_is_a_lead_in() -> None:
    d = _Doc()
    t = d.table([["Revenue", "10"]])
    d.logical.content_ids += [d.heading("Financial Statements", 1,
                                        content=[d.paragraph("Statement of Total Return for the period"), t])]
    attach_table_context(d.logical, d.fragments)
    table = d.logical.elements[t]
    assert isinstance(table, Table)
    assert [(e.kind, e.text) for e in table.context][-1] == ("lead_in", "Statement of Total Return for the period")


def test_rows_know_their_class_and_section() -> None:
    d = _Doc()
    t = d.table([
        ["GBP Acc", "2025", "2024"],
        ["Change in Net Assets", "", ""],
        ["Opening value", "1.0", "0.9"],
        ["Performance", "", ""],
        ["Return", "5%", "4%"],
        ["2", "", ""],                     # footnote marker on its own line: ignored
        ["GBP Inc", "", ""],
        ["Change in Net Assets", "", ""],
        ["Opening value", "2.0", "1.9"],
    ], header_rows=1)
    d.logical.content_ids.append(t)
    attach_table_context(d.logical, d.fragments)
    table = d.logical.elements[t]
    assert isinstance(table, Table)
    assert _texts(table.row_context[2]) == ["GBP Acc", "Change in Net Assets"]
    assert _texts(table.row_context[4]) == ["GBP Acc", "Performance"]
    assert _texts(table.row_context[8]) == ["GBP Inc", "Change in Net Assets"]


def test_label_lines_in_different_styles_are_separate_labels() -> None:
    d = _Doc()
    t = d.table([["Opening value", "1.0"], ["x", ""], ["Opening value", "2.0"]])
    table = d.logical.elements[t]
    assert isinstance(table, Table)
    cell = next(c for c in table.cells if c.row_index == 1)
    cell.source_references = [d.frag("GBP Inc", y=10, style="regular"), d.frag("Change in Net Assets", y=20, style="bold")]
    d.logical.content_ids.append(t)
    attach_table_context(d.logical, d.fragments)
    assert _texts(table.row_context[2]) == ["GBP Inc", "Change in Net Assets"]
