from __future__ import annotations

from dataclasses import replace

from src.udm.geometry import BoundingBox, Point
from src.udm.styles import Color

from ..font_registry import FontRegistry
from ..font_metrics import TextMetricsCalculator

from ..layout import (
    BorderMode,
    CellSpec,
    LayoutBuilder,
    TableLayout,
    TextRun,
)

from ..specification import (
    DocumentSpec,
    FontSpec,
    LineSpec,
    PageSpec,
    RectangleSpec,
    TextSpec,
)

BLACK = Color(0.0, 0.0, 0.0)
WHITE = Color(1.0, 1.0, 1.0)

NAVY = Color(0.08, 0.15, 0.30)
GREEN = Color(0.0, 0.35, 0.22)
GRAY = Color(0.42, 0.42, 0.42)

LIGHT_GRAY = Color(0.94, 0.94, 0.94)
LIGHT_BLUE = Color(0.90, 0.93, 0.97)


BODY = FontSpec("ArialMT", 9.0)
BOLD = FontSpec("Arial-BoldMT", 9.0)
ITALIC = FontSpec("Arial-ItalicMT", 9.0)

TITLE = FontSpec("EBGaramond-Bold", 24.0)
HEADING = FontSpec("Roboto-Medium", 14.0)

TABLE_BODY = FontSpec("ArialMT", 8.0)
TABLE_HEADER = FontSpec("Arial-BoldMT", 8.0)


def b01(layout: LayoutBuilder) -> DocumentSpec:

    elements = (
        TextSpec(
            id="title",
            text="Investment review",
            origin=Point(45.0, 60.0),
            font=TITLE,
            color=NAVY,
        ),
        *layout.mixed_line(
            element_id="paragraph_1",
            origin=Point(45.0, 100.0),
            runs=(
                TextRun("The portfolio returned ", BODY),
                TextRun("8.42%", BOLD, GREEN),
                TextRun(" during the reporting period.", BODY),
            ),
        ),
        *layout.mixed_line(
            element_id="paragraph_2",
            origin=Point(45.0, 120.0),
            runs=(
                TextRun("The ", BODY),
                TextRun("reference benchmark", ITALIC),
                TextRun(" increased by ", BODY),
                TextRun("7.15%.", BOLD),
            ),
        ),
        *layout.paragraph(
            element_id="paragraph_3",
            text=(
                "Portfolio performance reflects changes in "
                "market valuations, investment income and "
                "operating expenses. The investment strategy "
                "remained consistent throughout the period."
            ),
            origin=Point(45.0, 155.0),
            width=505.0,
            font=BODY,
        ),
        *layout.mixed_line(
            element_id="paragraph_4",
            origin=Point(45.0, 220.0),
            runs=(
                TextRun(
                    "Total net assets: ",
                    FontSpec("Roboto-Regular", 11.0),
                ),
                TextRun(
                    "125,430,000",
                    FontSpec("Roboto-Bold", 16.0),
                    NAVY,
                ),
                TextRun(" EUR", BODY),
            ),
        ),
        TextSpec(
            id="footnote",
            text="All figures are synthetic benchmark values.",
            origin=Point(45.0, 265.0),
            font=FontSpec("Arial-ItalicMT", 6.0),
            color=GRAY,
        ),
    )

    return DocumentSpec(
        id="B01",
        title="Mixed typography",
        description="Paragraphs containing multiple font styles",
        level="composite",
        pages=(PageSpec(elements=elements),),
        tags=("paragraph", "font", "mixed_styles"),
    )


def b02(layout: LayoutBuilder) -> DocumentSpec:

    left = (
        "The investment objective is to achieve long-term "
        "capital growth through a diversified portfolio. "
        "Investment decisions are based on fundamental "
        "analysis and assessment of financial conditions."
    )

    right = (
        "Risk management procedures include monitoring "
        "market exposure, liquidity and concentration. "
        "Portfolio allocations are reviewed periodically "
        "against predefined investment restrictions."
    )

    elements = (
        TextSpec(
            id="title",
            text="Investment strategy and risk",
            origin=Point(45.0, 60.0),
            font=TITLE,
            color=NAVY,
        ),
        TextSpec(
            id="left.heading",
            text="Investment objective",
            origin=Point(45.0, 105.0),
            font=HEADING,
        ),
        TextSpec(
            id="right.heading",
            text="Risk management",
            origin=Point(310.0, 105.0),
            font=HEADING,
        ),
        *layout.paragraph(
            element_id="left.paragraph_1",
            text=left,
            origin=Point(45.0, 130.0),
            width=240.0,
            font=BODY,
        ),
        *layout.paragraph(
            element_id="right.paragraph_1",
            text=right,
            origin=Point(310.0, 130.0),
            width=240.0,
            font=BODY,
        ),
        *layout.paragraph(
            element_id="left.paragraph_2",
            text=right,
            origin=Point(45.0, 255.0),
            width=240.0,
            font=BODY,
        ),
        *layout.paragraph(
            element_id="right.paragraph_2",
            text=left,
            origin=Point(310.0, 255.0),
            width=240.0,
            font=BODY,
        ),
        LineSpec(
            id="separator",
            start=Point(297.5, 90.0),
            end=Point(297.5, 370.0),
            color=GRAY,
            width=0.25,
        ),
    )

    return DocumentSpec(
        id="B02",
        title="Multi-column layout",
        description="Two independent text columns",
        level="composite",
        pages=(PageSpec(elements=elements),),
        tags=("columns", "paragraph", "reading_order"),
    )


def financial_cells() -> tuple[CellSpec, ...]:

    values = (
        ("Asset category", "2026", "2025", "Change"),
        ("Equities", "82,450", "76,120", "8.32%"),
        ("Fixed income", "28,350", "29,420", "-3.64%"),
        ("Cash", "12,430", "10,250", "21.27%"),
        ("Other assets", "2,200", "2,100", "4.76%"),
        ("Total assets", "125,430", "117,890", "6.40%"),
    )

    return tuple(
        CellSpec(
            row=row,
            column=column,
            text=value,
            font=(TABLE_HEADER if row in (0, len(values) - 1) else TABLE_BODY),
            alignment=("left" if column == 0 else "right"),
        )
        for row, row_values in enumerate(values)
        for column, value in enumerate(row_values)
    )


def financial_table(
    layout: LayoutBuilder,
    *,
    scenario_id: str,
    title: str,
    border_mode: BorderMode,
    shaded: bool = False,
) -> DocumentSpec:

    cells = financial_cells()

    if shaded:

        cells = tuple(
            replace(
                cell,
                background=(
                    NAVY if cell.row == 0 else LIGHT_GRAY if cell.row % 2 == 0 else None
                ),
                color=WHITE if cell.row == 0 else BLACK,
            )
            for cell in cells
        )

    table = TableLayout(
        id="table_1",
        origin=Point(45.0, 100.0),
        column_widths=(215.0, 100.0, 100.0, 90.0),
        row_heights=(28.0, 25.0, 25.0, 25.0, 25.0, 28.0),
        cells=cells,
        border_mode=border_mode,
        border_color=GRAY,
    )

    elements = (
        TextSpec(
            id="title",
            text=title,
            origin=Point(45.0, 60.0),
            font=TITLE,
            color=NAVY,
        ),
        *layout.table(table),
        TextSpec(
            id="note",
            text="Amounts in thousands of EUR.",
            origin=Point(45.0, 280.0),
            font=FontSpec("Arial-ItalicMT", 7.0),
            color=GRAY,
        ),
    )

    return DocumentSpec(
        id=scenario_id,
        title=title,
        description=f"Financial table with {border_mode} borders",
        level="composite",
        pages=(PageSpec(elements=elements),),
        tags=("table", border_mode),
    )


def b03(layout: LayoutBuilder) -> DocumentSpec:

    return financial_table(
        layout,
        scenario_id="B03",
        title="Statement of assets",
        border_mode="full",
    )


def b04(layout: LayoutBuilder) -> DocumentSpec:

    return financial_table(
        layout,
        scenario_id="B04",
        title="Statement of assets",
        border_mode="none",
    )


def b05(layout: LayoutBuilder) -> DocumentSpec:

    return financial_table(
        layout,
        scenario_id="B05",
        title="Statement of assets",
        border_mode="horizontal",
        shaded=True,
    )


def b06(layout: LayoutBuilder) -> DocumentSpec:

    cells = (
        CellSpec(
            row=0,
            column=0,
            column_span=3,
            text="Portfolio allocation",
            font=TABLE_HEADER,
            background=NAVY,
            color=WHITE,
            alignment="center",
        ),
        CellSpec(
            row=1,
            column=0,
            row_span=2,
            text="Equities",
            font=TABLE_HEADER,
            background=LIGHT_GRAY,
        ),
        CellSpec(1, 1, "Domestic"),
        CellSpec(1, 2, "42.50%", alignment="right"),
        CellSpec(2, 1, "International"),
        CellSpec(2, 2, "23.25%", alignment="right"),
        CellSpec(
            row=3,
            column=0,
            row_span=2,
            text="Fixed income",
            font=TABLE_HEADER,
            background=LIGHT_GRAY,
        ),
        CellSpec(3, 1, "Government"),
        CellSpec(3, 2, "15.00%", alignment="right"),
        CellSpec(4, 1, "Corporate"),
        CellSpec(4, 2, "9.25%", alignment="right"),
        CellSpec(
            row=5,
            column=0,
            column_span=2,
            text="Cash and other assets",
        ),
        CellSpec(5, 2, "10.00%", alignment="right"),
        CellSpec(
            row=6,
            column=0,
            column_span=2,
            text="Total",
            font=TABLE_HEADER,
        ),
        CellSpec(
            row=6,
            column=2,
            text="100.00%",
            font=TABLE_HEADER,
            alignment="right",
        ),
    )

    table = TableLayout(
        id="table_1",
        origin=Point(45.0, 100.0),
        column_widths=(170.0, 220.0, 115.0),
        row_heights=(30.0,) * 7,
        cells=cells,
    )

    return DocumentSpec(
        id="B06",
        title="Merged table cells",
        description="Horizontal and vertical cell spanning",
        level="composite",
        pages=(
            PageSpec(
                elements=(
                    TextSpec(
                        id="title",
                        text="Portfolio allocation",
                        origin=Point(45.0, 60.0),
                        font=TITLE,
                    ),
                    *layout.table(table),
                )
            ),
        ),
        tags=("table", "row_span", "column_span"),
    )


def b07(layout: LayoutBuilder) -> DocumentSpec:

    values = (
        (
            "Expense category",
            "Description",
            "Rate",
        ),
        (
            "Management fee",
            "Annual fee calculated on the average " "net asset value of the portfolio.",
            "0.35%",
        ),
        (
            "Transaction costs",
            "Costs associated with purchases and sales " "of portfolio investments.",
            "0.08%",
        ),
        (
            "Administration",
            "Accounting services\nCustody services\n" "Reporting services",
            "0.12%",
        ),
        (
            "Other expenses",
            "Operating expenses incurred during " "the reporting period.",
            "0.05%",
        ),
    )

    cells = tuple(
        CellSpec(
            row=row,
            column=column,
            text=value,
            font=TABLE_HEADER if row == 0 else TABLE_BODY,
            alignment="right" if column == 2 else "left",
            vertical_alignment="top",
            background=LIGHT_BLUE if row == 0 else None,
        )
        for row, row_values in enumerate(values)
        for column, value in enumerate(row_values)
    )

    table = TableLayout(
        id="table_1",
        origin=Point(45.0, 100.0),
        column_widths=(130.0, 285.0, 90.0),
        row_heights=(28.0, 65.0, 65.0, 65.0, 65.0),
        cells=cells,
    )

    return DocumentSpec(
        id="B07",
        title="Multi-line table cells",
        description="Wrapped text and explicit line breaks",
        level="composite",
        pages=(
            PageSpec(
                elements=(
                    TextSpec(
                        id="title",
                        text="Operating expenses",
                        origin=Point(45.0, 60.0),
                        font=TITLE,
                    ),
                    *layout.table(table),
                )
            ),
        ),
        tags=("table", "multiline", "wrapping"),
    )


def b08(layout: LayoutBuilder) -> DocumentSpec:

    cells: list[CellSpec] = [
        CellSpec(
            row=0,
            column=0,
            row_span=2,
            text="Share class",
            font=TABLE_HEADER,
            background=NAVY,
            color=WHITE,
        ),
        CellSpec(
            row=0,
            column=1,
            column_span=2,
            text="2026",
            font=TABLE_HEADER,
            alignment="center",
            background=NAVY,
            color=WHITE,
        ),
        CellSpec(
            row=0,
            column=3,
            column_span=2,
            text="2025",
            font=TABLE_HEADER,
            alignment="center",
            background=NAVY,
            color=WHITE,
        ),
    ]

    for column, label in enumerate(
        ("NAV", "Return", "NAV", "Return"),
        start=1,
    ):

        cells.append(
            CellSpec(
                row=1,
                column=column,
                text=label,
                font=TABLE_HEADER,
                alignment="center",
                background=LIGHT_BLUE,
            )
        )

    values = (
        ("Class A EUR", "125.43", "8.42%", "115.69", "6.12%"),
        ("Class B EUR", "142.10", "8.55%", "130.91", "6.25%"),
        ("Class A GBP", "118.32", "7.80%", "109.76", "5.84%"),
        ("Class I USD", "156.82", "9.15%", "143.67", "7.03%"),
    )

    for row, row_values in enumerate(values, start=2):

        for column, value in enumerate(row_values):

            cells.append(
                CellSpec(
                    row=row,
                    column=column,
                    text=value,
                    font=TABLE_BODY,
                    alignment=("left" if column == 0 else "right"),
                )
            )

    table = TableLayout(
        id="table_1",
        origin=Point(45.0, 100.0),
        column_widths=(145.0, 90.0, 90.0, 90.0, 90.0),
        row_heights=(28.0, 25.0, 25.0, 25.0, 25.0, 25.0),
        cells=tuple(cells),
    )

    return DocumentSpec(
        id="B08",
        title="Multi-level table headers",
        description="Hierarchical column headers",
        level="composite",
        pages=(
            PageSpec(
                elements=(
                    TextSpec(
                        id="title",
                        text="Share class performance",
                        origin=Point(45.0, 60.0),
                        font=TITLE,
                    ),
                    *layout.table(table),
                )
            ),
        ),
        tags=("table", "headers", "hierarchy"),
    )


def b09(layout: LayoutBuilder) -> DocumentSpec:

    small = FontSpec("ArialMT", 6.0)

    elements = (
        TextSpec(
            id="title",
            text="Baseline variations",
            origin=Point(45.0, 60.0),
            font=TITLE,
        ),
        *layout.mixed_line(
            element_id="footnote_reference",
            origin=Point(45.0, 110.0),
            runs=(
                TextRun("Management fee", BODY),
                TextRun("1", small, baseline_shift=4.0),
                TextRun(": 0.35%", BODY),
            ),
        ),
        *layout.mixed_line(
            element_id="superscript",
            origin=Point(45.0, 160.0),
            runs=(
                TextRun("x", BODY),
                TextRun("2", small, baseline_shift=4.0),
                TextRun(" + y", BODY),
                TextRun("2", small, baseline_shift=4.0),
                TextRun(" = z", BODY),
                TextRun("2", small, baseline_shift=4.0),
            ),
        ),
        *layout.mixed_line(
            element_id="subscript",
            origin=Point(45.0, 210.0),
            runs=(
                TextRun("NAV", BODY),
                TextRun("t", small, baseline_shift=-3.0),
                TextRun(" / NAV", BODY),
                TextRun("t-1", small, baseline_shift=-3.0),
            ),
        ),
        TextSpec(
            id="footnote",
            text="1 Annual rate applied to net asset value.",
            origin=Point(45.0, 260.0),
            font=small,
            color=GRAY,
        ),
    )

    return DocumentSpec(
        id="B09",
        title="Superscript and subscript",
        description="Baseline shifts and mixed font sizes",
        level="composite",
        pages=(PageSpec(elements=elements),),
        tags=("baseline", "superscript", "subscript"),
    )


def b10() -> DocumentSpec:

    elements = (
        TextSpec(
            id="title",
            text="Overlapping elements",
            origin=Point(45.0, 60.0),
            font=TITLE,
        ),
        RectangleSpec(
            id="background",
            bbox=BoundingBox(45.0, 100.0, 550.0, 200.0),
            fill_color=LIGHT_BLUE,
        ),
        TextSpec(
            id="background_text",
            text="Net asset value: 125.43",
            origin=Point(60.0, 150.0),
            font=FontSpec("ArialMT", 18.0),
        ),
        TextSpec(
            id="overlay_text",
            text="DRAFT",
            origin=Point(100.0, 185.0),
            font=FontSpec("Roboto-Bold", 55.0),
            color=Color(0.2, 0.2, 0.2, 0.20),
            rotation=-15.0,
        ),
        TextSpec(
            id="covered_text",
            text="Partially covered text",
            origin=Point(45.0, 280.0),
            font=FontSpec("ArialMT", 14.0),
        ),
        RectangleSpec(
            id="cover",
            bbox=BoundingBox(100.0, 265.0, 145.0, 285.0),
            fill_color=WHITE,
        ),
        TextSpec(
            id="duplicate_1",
            text="Repeated text",
            origin=Point(45.0, 350.0),
            font=FontSpec("ArialMT", 14.0),
        ),
        TextSpec(
            id="duplicate_2",
            text="Repeated text",
            origin=Point(45.0, 350.0),
            font=FontSpec("ArialMT", 14.0),
        ),
        TextSpec(
            id="offset_overlap_1",
            text="Overlapping text",
            origin=Point(45.0, 430.0),
            font=FontSpec("ArialMT", 14.0),
        ),
        TextSpec(
            id="offset_overlap_2",
            text="Overlapping text",
            origin=Point(47.0, 432.0),
            font=FontSpec("ArialMT", 14.0),
            color=Color(0.0, 0.0, 0.5, 0.5),
        ),
    )

    return DocumentSpec(
        id="B10",
        title="Overlapping elements",
        description="Occlusion, transparency and duplicate text",
        level="composite",
        pages=(PageSpec(elements=elements),),
        tags=("overlap", "opacity", "duplicates", "occlusion"),
    )


def build_composite_scenarios(
    registry: FontRegistry,
) -> tuple[DocumentSpec, ...]:

    calculator = TextMetricsCalculator(registry)

    try:
        layout = LayoutBuilder(calculator)

        return (
            b01(layout),
            b02(layout),
            b03(layout),
            b04(layout),
            b05(layout),
            b06(layout),
            b07(layout),
            b08(layout),
            b09(layout),
            b10(),
        )

    finally:
        calculator.close()
