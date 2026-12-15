"""Small python-docx helpers used by the corpus scenarios.

Everything structural is expressed with real Word semantics (heading
styles, numbering, table merges, header/footer parts, outline levels),
so the ground truth can later be read back from the DOCX itself.
"""

from docx.document import Document as DocxDocument
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from docx.table import Table
from docx.text.paragraph import Paragraph


def set_base_font(doc: DocxDocument, name: str, size: float) -> None:
    style = doc.styles["Normal"]
    style.font.name = name
    style.font.size = Pt(size)
    r_fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        r_fonts.set(qn(attr), name)


def style_heading(
    doc: DocxDocument,
    level: int,
    *,
    font: str | None = None,
    size: float | None = None,
    bold: bool | None = None,
    italic: bool | None = None,
    color: str | None = None,
    all_caps: bool | None = None,
) -> None:
    style = doc.styles["Title" if level == 0 else f"Heading {level}"]
    if font:
        style.font.name = font
        r_fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("w:ascii", "w:hAnsi", "w:cs"):
            r_fonts.set(qn(attr), font)
        # remove theme fonts that would override the explicit font
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
            if r_fonts.get(qn(attr)) is not None:
                del r_fonts.attrib[qn(attr)]
    if size is not None:
        style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    if italic is not None:
        style.font.italic = italic
    if color is not None:
        style.font.color.rgb = RGBColor.from_string(color.lstrip("#"))
    if all_caps is not None:
        style.font.all_caps = all_caps


def page_break(doc: DocxDocument) -> None:
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def add_field(paragraph: Paragraph, instruction: str, placeholder: str = "1") -> None:
    """Insert a simple field (PAGE, NUMPAGES) into a paragraph."""

    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), instruction)
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = placeholder
    run.append(text)
    field.append(run)
    paragraph._p.append(field)  # pyright: ignore[reportPrivateUsage]


def set_outline_level(paragraph: Paragraph, level: int) -> None:
    """Mark a normally-styled paragraph as a heading (Word outline level).

    ``level`` is 1-based like heading styles. Word stores it 0-based.
    """

    p_pr = paragraph._p.get_or_add_pPr()  # pyright: ignore[reportPrivateUsage]
    outline = OxmlElement("w:outlineLvl")
    outline.set(qn("w:val"), str(level - 1))
    p_pr.append(outline)


def manual_heading(
    doc: DocxDocument,
    text: str,
    level: int,
    *,
    size: float,
    bold: bool = True,
    italic: bool = False,
    caps: bool = False,
    underline: bool = False,
    color: str | None = None,
    space_before: float = 12,
) -> Paragraph:
    """A heading made with direct formatting only (common in real files)."""

    paragraph = doc.add_paragraph()
    run = paragraph.add_run(text)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.all_caps = caps
    run.font.underline = underline
    if color:
        run.font.color.rgb = RGBColor.from_string(color.lstrip("#"))
    paragraph.paragraph_format.space_before = Pt(space_before)
    paragraph.paragraph_format.space_after = Pt(4)
    paragraph.paragraph_format.keep_with_next = True
    set_outline_level(paragraph, level)
    return paragraph


def rich_paragraph(doc: DocxDocument, parts: list[tuple[str, str]], style: str | None = None) -> Paragraph:
    """Paragraph from (text, flags) parts; flags may contain b, i, u."""

    paragraph = doc.add_paragraph(style=style)
    for text, flags in parts:
        run = paragraph.add_run(text)
        run.bold = "b" in flags or None
        run.italic = "i" in flags or None
        run.underline = "u" in flags or None
    return paragraph


def list_item(doc: DocxDocument, text: str, *, ordered: bool, level: int = 0) -> Paragraph:
    base = "List Number" if ordered else "List Bullet"
    style = base if level == 0 else f"{base} {level + 1}"
    return doc.add_paragraph(text, style=style)


def add_table(
    doc: DocxDocument,
    rows: list[list[str]],
    *,
    header_rows: int = 1,
    style: str | None = "Table Grid",
    widths_pt: list[float] | None = None,
    repeat_header: bool = False,
    bold_header: bool = True,
    font_size: float | None = None,
    shade_header: str | None = None,
) -> Table:
    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    if style:
        table.style = doc.styles[style]
    table.alignment = WD_TABLE_ALIGNMENT.LEFT

    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = table.cell(r, c)
            cell.text = value
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    if font_size:
                        run.font.size = Pt(font_size)
                    if r < header_rows and bold_header:
                        run.bold = True
            if r < header_rows and shade_header:
                shading = OxmlElement("w:shd")
                shading.set(qn("w:val"), "clear")
                shading.set(qn("w:color"), "auto")
                shading.set(qn("w:fill"), shade_header.lstrip("#"))
                cell._tc.get_or_add_tcPr().append(shading)  # pyright: ignore[reportPrivateUsage]

    if widths_pt:
        for row in table.rows:
            for c, width in enumerate(widths_pt):
                row.cells[c].width = Pt(width)

    if repeat_header:
        for r in range(header_rows):
            tr_pr = table.rows[r]._tr.get_or_add_trPr()  # pyright: ignore[reportPrivateUsage]
            header = OxmlElement("w:tblHeader")
            header.set(qn("w:val"), "true")
            tr_pr.append(header)

    return table


def merge(table: Table, top: int, left: int, bottom: int, right: int) -> None:
    """Merge a rectangular range, keeping the text of the top-left cell."""

    keep = table.cell(top, left).text
    merged = table.cell(top, left).merge(table.cell(bottom, right))
    merged.text = keep


def two_column_section(doc: DocxDocument, columns: int = 2, spacing_pt: float = 24) -> None:
    section = doc.add_section(WD_SECTION.CONTINUOUS)
    cols = section._sectPr.xpath("./w:cols")  # pyright: ignore[reportPrivateUsage]
    element = cols[0] if cols else OxmlElement("w:cols")
    element.set(qn("w:num"), str(columns))
    element.set(qn("w:space"), str(int(spacing_pt * 20)))
    if not cols:
        section._sectPr.append(element)  # pyright: ignore[reportPrivateUsage]


def single_column_section(doc: DocxDocument) -> None:
    section = doc.add_section(WD_SECTION.CONTINUOUS)
    for cols in section._sectPr.xpath("./w:cols"):  # pyright: ignore[reportPrivateUsage]
        cols.set(qn("w:num"), "1")


def set_header_footer(
    doc: DocxDocument,
    header: str | None,
    footer: str | None,
    *,
    page_numbers: str | None = "Page {PAGE} of {NUMPAGES}",
    footer_align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.CENTER,
    size: float = 8,
) -> None:
    """Set header/footer on the first section (later sections link to it)."""

    section = doc.sections[0]

    if header:
        paragraph = section.header.paragraphs[0]
        run = paragraph.add_run(header)
        run.font.size = Pt(size)

    if footer or page_numbers:
        paragraph = section.footer.paragraphs[0]
        paragraph.alignment = footer_align
        if footer:
            run = paragraph.add_run(footer + ("   " if page_numbers else ""))
            run.font.size = Pt(size)
        if page_numbers:
            template = page_numbers
            while template:
                if template.startswith("{PAGE}"):
                    add_field(paragraph, "PAGE")
                    template = template[len("{PAGE}"):]
                elif template.startswith("{NUMPAGES}"):
                    add_field(paragraph, "NUMPAGES")
                    template = template[len("{NUMPAGES}"):]
                else:
                    end = min(
                        (i for i in (template.find("{PAGE}"), template.find("{NUMPAGES}")) if i > 0),
                        default=len(template),
                    )
                    run = paragraph.add_run(template[:end])
                    run.font.size = Pt(size)
                    template = template[end:]
