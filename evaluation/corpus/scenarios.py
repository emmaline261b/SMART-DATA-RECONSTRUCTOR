"""Test-document scenarios. Each one targets specific structural problems.

| id  | focus                                                         |
| --- | ------------------------------------------------------------- |
| S01 | Title + H1–H3, multi-page paragraphs                          |
| S02 | Deep numbered headings H1–H4 (H3/H4 same size as body)        |
| S03 | Bulleted / numbered / nested lists                            |
| S04 | Ruled tables: header row, merged cells, table across pages    |
| S05 | Page furniture: headers, footers, "Page X of Y"               |
| S06 | Two-column section between single-column parts                |
| S07 | Headings made with direct formatting only (no heading styles) |
| S08 | UK-style "fees and charges" leaflet                           |
| S09 | Medical discharge summary (borderless key-value table)        |
| S10 | Mixed fonts, coloured / caps / italic headings, pull quote    |
"""

import random
from collections.abc import Callable

from docx import Document
from docx.document import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

from .docx_helpers import (
    add_table,
    list_item,
    manual_heading,
    merge,
    page_break,
    rich_paragraph,
    set_base_font,
    set_header_footer,
    single_column_section,
    style_heading,
    two_column_section,
)
from .text_bank import FEES, GENERIC, MEDICAL, paragraph


def _new(font: str = "Liberation Sans", size: float = 11) -> DocxDocument:
    doc = Document()
    set_base_font(doc, font, size)
    return doc


# ============================================================


def s01_basic_hierarchy() -> DocxDocument:
    rng = random.Random(1)
    doc = _new("Carlito", 11)
    set_header_footer(doc, "Synthetic test document S01", None, page_numbers="{PAGE}")

    doc.add_paragraph("Basic Document Hierarchy", style="Title")
    doc.add_paragraph(paragraph(rng, GENERIC, (3, 4)))

    for chapter in range(1, 4):
        doc.add_heading(f"Chapter {chapter} overview", level=1)
        doc.add_paragraph(paragraph(rng, GENERIC, (4, 7)))
        for section in range(1, 3):
            doc.add_heading(f"Section {chapter}.{section} details", level=2)
            doc.add_paragraph(paragraph(rng, GENERIC, (3, 6)))
            if section == 2:
                doc.add_heading(f"Subsection {chapter}.{section}.1 notes", level=3)
                doc.add_paragraph(paragraph(rng, GENERIC, (2, 4)))
                doc.add_paragraph(paragraph(rng, GENERIC, (3, 5)))
    return doc


def s02_deep_numbered() -> DocxDocument:
    rng = random.Random(2)
    doc = _new("Liberation Serif", 11)
    for level, size in ((1, 15), (2, 13), (3, 11), (4, 11)):
        style_heading(doc, level, font="Liberation Sans", size=size, color="#000000")
    set_header_footer(doc, None, "S02 deep numbered headings", page_numbers="Page {PAGE}")

    doc.add_paragraph("Deep Numbered Headings", style="Title")
    for a in range(1, 3):
        doc.add_heading(f"{a} Main topic {a}", level=1)
        doc.add_paragraph(paragraph(rng, GENERIC))
        for b in range(1, 3):
            doc.add_heading(f"{a}.{b} Topic area {a}.{b}", level=2)
            doc.add_paragraph(paragraph(rng, GENERIC))
            for c in range(1, 3):
                doc.add_heading(f"{a}.{b}.{c} Detail {a}.{b}.{c}", level=3)
                doc.add_paragraph(paragraph(rng, GENERIC, (2, 3)))
                if c == 2:
                    doc.add_heading(f"{a}.{b}.{c}.1 Fine point", level=4)
                    doc.add_paragraph(paragraph(rng, GENERIC, (1, 3)))
    return doc


def s03_lists() -> DocxDocument:
    rng = random.Random(3)
    doc = _new("Liberation Sans", 10.5)
    set_header_footer(doc, "S03 lists", None, page_numbers="{PAGE}")

    doc.add_paragraph("Lists and Enumerations", style="Title")
    doc.add_heading("Simple bullet list", level=1)
    doc.add_paragraph("The following items are not ordered:")
    for text in ("Current accounts", "Savings accounts", "Credit cards", "Personal loans"):
        list_item(doc, text, ordered=False)
    doc.add_paragraph(paragraph(rng, GENERIC, (2, 3)))

    doc.add_heading("Numbered steps", level=1)
    for text in (
        "Open the application and sign in with your credentials.",
        "Select the document you would like to reconstruct from the list of recent files. "
        "This step can take a few seconds when the document is large.",
        "Review the detected headings and correct any mistakes.",
        "Export the structured result.",
    ):
        list_item(doc, text, ordered=True)

    doc.add_heading("Nested list", level=1)
    doc.add_paragraph(paragraph(rng, GENERIC, (1, 2)))
    nested = [
        (0, "Physical layer"), (1, "Text fragments"), (1, "Vector graphics"), (2, "Lines"),
        (2, "Rectangles"), (0, "Logical layer"), (1, "Headings and sections"), (1, "Tables"),
        (2, "Merged cells"), (0, "Metadata"),
    ]
    for level, text in nested:
        list_item(doc, text, ordered=False, level=level)

    doc.add_heading("Mixed numbered and bulleted", level=1)
    for level, ordered, text in [
        (0, True, "Prepare the source documents"), (1, False, "Collect DOCX files"),
        (1, False, "Convert to PDF"), (0, True, "Run every engine"), (1, False, "Record timings"),
        (0, True, "Compare with the ground truth"),
    ]:
        list_item(doc, text, ordered=ordered, level=level)
    doc.add_paragraph(paragraph(rng, GENERIC, (3, 4)))
    return doc


def s04_tables() -> DocxDocument:
    rng = random.Random(4)
    doc = _new("Liberation Sans", 10)
    set_header_footer(doc, "S04 tables", None, page_numbers="Page {PAGE} of {NUMPAGES}")

    doc.add_paragraph("Tables", style="Title")
    doc.add_heading("Simple table", level=1)
    doc.add_paragraph(paragraph(rng, GENERIC, (1, 2)))
    add_table(doc, [
        ["Product", "Monthly fee", "Interest rate"],
        ["Basic account", "£0.00", "0.00%"],
        ["Plus account", "£3.00", "1.25%"],
        ["Premier account", "£15.00", "2.10%"],
    ])
    doc.add_paragraph("Table 1: Account types and monthly fees", style="Caption")

    doc.add_heading("Merged cells", level=1)
    doc.add_paragraph(paragraph(rng, GENERIC, (1, 2)))
    table = add_table(doc, [
        ["Region", "Quarter", "Q1", "Q2"],
        ["North", "Sales", "120", "135"],
        ["", "Returns", "4", "6"],
        ["South", "Sales", "98", "110"],
        ["", "Returns", "3", "2"],
        ["Total", "", "225", "253"],
    ])
    merge(table, 1, 0, 2, 0)
    merge(table, 3, 0, 4, 0)
    merge(table, 5, 0, 5, 1)

    doc.add_heading("Long table across pages", level=1)
    doc.add_paragraph(paragraph(rng, GENERIC, (2, 3)))
    rows = [["Code", "Description", "Amount", "Frequency"]]
    for i in range(1, 46):
        rows.append([f"F{i:03d}", f"Service charge number {i}", f"£{i * 1.75:.2f}", "Monthly" if i % 3 else "Annual"])
    add_table(doc, rows, repeat_header=True, font_size=9)
    doc.add_paragraph(paragraph(rng, GENERIC, (2, 3)))
    return doc


def s05_page_furniture() -> DocxDocument:
    rng = random.Random(5)
    doc = _new("Liberation Serif", 11)
    set_header_footer(
        doc,
        "Acme Holdings Ltd  |  Annual policy statement  |  Ref: POL-2027-014",
        "Confidential – internal use only",
        page_numbers="Page {PAGE} of {NUMPAGES}",
        footer_align=WD_ALIGN_PARAGRAPH.RIGHT,
    )

    doc.add_paragraph("Annual Policy Statement", style="Title")
    for index in range(1, 5):
        doc.add_heading(f"Policy area {index}", level=1)
        for _ in range(3):
            doc.add_paragraph(paragraph(rng, GENERIC, (4, 7)))
        if index == 2:
            page_break(doc)
    return doc


def s06_two_columns() -> DocxDocument:
    rng = random.Random(6)
    doc = _new("DejaVu Sans", 9.5)
    set_header_footer(doc, "S06 newsletter layout", None, page_numbers="{PAGE}")

    doc.add_paragraph("Two Column Newsletter", style="Title")
    doc.add_paragraph(paragraph(rng, GENERIC, (3, 4)))

    two_column_section(doc)
    for index in range(1, 5):
        doc.add_heading(f"Column story {index}", level=2)
        doc.add_paragraph(paragraph(rng, GENERIC, (4, 6)))
        doc.add_paragraph(paragraph(rng, GENERIC, (3, 5)))

    single_column_section(doc)
    doc.add_heading("Full width conclusion", level=1)
    doc.add_paragraph(paragraph(rng, GENERIC, (4, 5)))
    return doc


def s07_visual_headings() -> DocxDocument:
    rng = random.Random(7)
    doc = _new("Liberation Sans", 10)
    set_header_footer(doc, None, "S07 direct formatting", page_numbers="{PAGE}")

    manual_heading(doc, "Terms and Conditions", 1, size=20, space_before=0)
    doc.add_paragraph(paragraph(rng, FEES, (2, 3)))
    for a in range(1, 4):
        manual_heading(doc, f"PART {a}: GENERAL PROVISIONS", 2, size=13, caps=True)
        doc.add_paragraph(paragraph(rng, FEES, (3, 5)))
        for b in range(1, 3):
            manual_heading(doc, f"{a}.{b} Scope of clause {a}.{b}", 3, size=11)
            doc.add_paragraph(paragraph(rng, FEES, (2, 4)))
            if b == 1:
                manual_heading(doc, "Definitions used in this clause", 4, size=10, bold=False, italic=True, underline=True)
                doc.add_paragraph(paragraph(rng, FEES, (2, 3)))
        rich_paragraph(doc, [("Important: ", "b"), (paragraph(rng, FEES, (1, 2)), "")])
    return doc


def s08_uk_fees() -> DocxDocument:
    rng = random.Random(8)
    brand = "#00539F"
    doc = _new("Liberation Sans", 9.5)
    style_heading(doc, 0, font="Liberation Sans", size=22, color=brand, bold=True)
    style_heading(doc, 1, font="Liberation Sans", size=13, color=brand, bold=True)
    style_heading(doc, 2, font="Liberation Sans", size=10.5, color="#000000", bold=True)
    set_header_footer(
        doc,
        "Northbridge Bank plc  |  Personal Current Account – Fees and charges",
        "Fees effective from 1 March 2027",
        page_numbers="Page {PAGE} of {NUMPAGES}",
    )

    doc.add_paragraph("Personal Current Account – Fees and charges", style="Title")
    doc.add_paragraph(
        "This leaflet explains the fees and charges for our personal current accounts. "
        "Please read it together with our account terms and conditions."
    )

    doc.add_heading("1. Everyday banking", level=1)
    add_table(doc, [
        ["Service", "How much it costs", "When we charge"],
        ["Monthly account fee – Standard", "Free", "Not applicable"],
        ["Monthly account fee – Premier", "£12.50", "On the 1st of each month"],
        ["Replacement debit card", "Free", "Not applicable"],
        ["Urgent replacement card (next day)*", "£10.00", "When you request it"],
        ["Copy statement (per statement)", "£5.00", "When you request it"],
        ["Banker's draft", "£15.00", "When you request it"],
    ], shade_header="#DCE6F2", widths_pt=[210, 120, 140])
    small = doc.add_paragraph("* Available to UK addresses only. Delivery times may vary.")
    small.runs[0].font.size = Pt(7.5)

    doc.add_heading("2. Overdrafts", level=1)
    doc.add_paragraph(paragraph(rng, FEES, (2, 3)))
    doc.add_heading("Arranged overdraft", level=2)
    add_table(doc, [
        ["Overdraft limit", "Interest rate (EAR)", "Representative APR"],
        ["Up to £500", "0% (interest free)", "0%"],
        ["£501 to £5,000", "39.9% variable", "39.9% variable"],
    ], shade_header="#DCE6F2")
    doc.add_heading("Unarranged overdraft", level=2)
    doc.add_paragraph(paragraph(rng, FEES, (2, 3)))
    doc.add_paragraph("Things you should know:")
    for text in (
        "We do not charge for unarranged overdrafts.",
        "We will tell you before we take any interest from your account.",
        "You can ask us to remove your overdraft at any time.",
    ):
        list_item(doc, text, ordered=False)

    doc.add_heading("3. International payments", level=1)
    table = add_table(doc, [
        ["Sending money abroad", "", ""],
        ["Payment type", "Online", "In branch"],
        ["SEPA payment in euro", "Free", "£9.50"],
        ["Worldwide payment (SWIFT)", "£5.00", "£25.00"],
        ["Receiving money from abroad", "", ""],
        ["Up to £100", "Free", "Free"],
        ["Over £100", "£2.00", "£2.00"],
    ], header_rows=2, shade_header="#DCE6F2")
    merge(table, 0, 0, 0, 2)
    merge(table, 4, 0, 4, 2)

    doc.add_heading("4. Using your card abroad", level=1)
    doc.add_paragraph(paragraph(rng, FEES, (3, 4)))
    add_table(doc, [
        ["Transaction", "Fee"],
        ["Card purchase in a foreign currency", "2.99% of the transaction value"],
        ["Cash withdrawal in a foreign currency", "2.99% plus £1.50"],
        ["Cash withdrawal in sterling abroad", "£1.50"],
    ], shade_header="#DCE6F2", widths_pt=[260, 210])

    doc.add_heading("5. Other information", level=1)
    for _ in range(3):
        doc.add_paragraph(paragraph(rng, FEES, (3, 5)))
    return doc


def s09_medical() -> DocxDocument:
    rng = random.Random(9)
    doc = _new("Gelasio", 10)
    for level, size in ((1, 12), (2, 10.5)):
        style_heading(doc, level, font="Liberation Sans", size=size, color="#1F3864", bold=True)
    style_heading(doc, 0, font="Liberation Sans", size=18, color="#1F3864")
    set_header_footer(
        doc,
        "St Elsewhere NHS Foundation Trust – Department of Medicine",
        "Patient: J. SAMPLE  NHS No: 000 000 0000",
        page_numbers="Page {PAGE} of {NUMPAGES}",
    )

    doc.add_paragraph("Discharge Summary", style="Title")
    add_table(doc, [
        ["Patient name", "Jane SAMPLE"],
        ["Date of birth", "01/02/1960"],
        ["Hospital number", "H1234567"],
        ["Admission date", "03/11/2027"],
        ["Discharge date", "08/11/2027"],
        ["Consultant", "Dr A. Example"],
    ], header_rows=0, style=None, widths_pt=[140, 300])

    doc.add_heading("Presenting complaint", level=1)
    doc.add_paragraph(paragraph(rng, MEDICAL, (2, 3)))
    doc.add_heading("Diagnosis", level=1)
    for text in ("Community acquired pneumonia (primary)", "Type 2 diabetes mellitus (known)", "Hypertension (known)"):
        list_item(doc, text, ordered=True)
    doc.add_heading("Clinical course", level=1)
    for _ in range(2):
        doc.add_paragraph(paragraph(rng, MEDICAL, (3, 5)))
    doc.add_heading("Investigations", level=2)
    doc.add_paragraph(paragraph(rng, MEDICAL, (2, 3)))

    doc.add_heading("Medications on discharge", level=1)
    add_table(doc, [
        ["Medication", "Dose", "Frequency", "Comments"],
        ["Amoxicillin", "500 mg", "Three times daily", "Complete 5 day course"],
        ["Metformin", "1 g", "Twice daily", "Unchanged"],
        ["Ramipril", "5 mg", "Once daily", "Unchanged"],
        ["Paracetamol", "1 g", "Up to four times daily", "As required"],
    ], shade_header="#D9E2F3")

    doc.add_heading("Follow-up actions for GP", level=1)
    for text in (
        "Review blood glucose control within two weeks.",
        "Repeat chest X-ray in six weeks to confirm resolution.",
        "Consider pneumococcal vaccination if not already given.",
    ):
        list_item(doc, text, ordered=True)

    doc.add_heading("Information given to the patient", level=1)
    doc.add_paragraph(paragraph(rng, MEDICAL, (2, 4)))
    signature = doc.add_paragraph("Dr B. Registrar, Specialty Registrar in Medicine")
    signature.runs[0].italic = True
    return doc


def s10_mixed_styles() -> DocxDocument:
    rng = random.Random(10)
    doc = _new("Fira Sans", 10)
    style_heading(doc, 0, font="Gelasio", size=24, color="#222222")
    style_heading(doc, 1, font="Gelasio", size=14, bold=True, all_caps=True, color="#7A1F1F")
    style_heading(doc, 2, font="Fira Sans", size=10, bold=False, color="#1565C0")
    style_heading(doc, 3, font="Fira Sans", size=10, bold=False, italic=True, color="#000000")
    set_header_footer(doc, "S10 mixed styles", None, page_numbers="{PAGE}")

    doc.add_paragraph("Mixed Typography Report", style="Title")
    doc.add_paragraph(paragraph(rng, GENERIC, (3, 4))).alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    for a in range(1, 4):
        doc.add_heading(f"Findings group {a}", level=1)
        doc.add_paragraph(paragraph(rng, GENERIC, (3, 5))).alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        for b in range(1, 3):
            doc.add_heading(f"Observation {a}.{b}", level=2)
            doc.add_paragraph(paragraph(rng, GENERIC, (2, 4)))
            doc.add_heading(f"Remark on observation {a}.{b}", level=3)
            doc.add_paragraph(paragraph(rng, GENERIC, (2, 3)))
        if a == 2:
            quote = doc.add_paragraph()
            run = quote.add_run("“Structure matters more than style.”")
            run.font.size = Pt(16)
            run.italic = True
            run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
            quote.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return doc


SCENARIOS: dict[str, Callable[[], DocxDocument]] = {
    "S01_basic_hierarchy": s01_basic_hierarchy,
    "S02_deep_numbered": s02_deep_numbered,
    "S03_lists": s03_lists,
    "S04_tables": s04_tables,
    "S05_page_furniture": s05_page_furniture,
    "S06_two_columns": s06_two_columns,
    "S07_visual_headings": s07_visual_headings,
    "S08_uk_fees": s08_uk_fees,
    "S09_medical": s09_medical,
    "S10_mixed_styles": s10_mixed_styles,
}
