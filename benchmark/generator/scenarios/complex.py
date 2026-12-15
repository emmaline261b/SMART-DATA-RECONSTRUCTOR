from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from random import Random

from src.udm.geometry import BoundingBox, Point
from src.udm.styles import Color

from ..font_registry import FontRegistry
from ..font_metrics import TextMetricsCalculator

from ..layout import (
    CellSpec,
    LayoutBuilder,
    TableLayout,
)

from ..specification import (
    DocumentSpec,
    FontSpec,
    LineSpec,
    PageSpec,
    PhysicalElementSpec,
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
SMALL = FontSpec("ArialMT", 7.0)

TITLE = FontSpec("EBGaramond-Bold", 26.0)
H1 = FontSpec("Roboto-Bold", 18.0)
H2 = FontSpec("Roboto-Medium", 14.0)
H3 = FontSpec("Arial-BoldMT", 11.0)

TABLE_BODY = FontSpec("ArialMT", 8.0)
TABLE_HEADER = FontSpec("Arial-BoldMT", 8.0)

SEED = 42

PAGE_WIDTH = 595.2756
PAGE_HEIGHT = 841.8898

MARGIN = 45.0
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN


def page_decorations(
    page_number: int,
    total_pages: int,
    *,
    width: float = PAGE_WIDTH,
    height: float = PAGE_HEIGHT,
    label: str = "Synthetic financial report",
) -> tuple[PhysicalElementSpec, ...]:

    return (
        TextSpec(
            id="page_header",
            text=label,
            origin=Point(MARGIN, 25.0),
            font=SMALL,
            color=GRAY,
        ),
        LineSpec(
            id="header_separator",
            start=Point(MARGIN, 35.0),
            end=Point(width - MARGIN, 35.0),
            color=GRAY,
            width=0.25,
        ),
        LineSpec(
            id="footer_separator",
            start=Point(MARGIN, height - 45.0),
            end=Point(width - MARGIN, height - 45.0),
            color=GRAY,
            width=0.25,
        ),
        TextSpec(
            id="page_footer",
            text=f"Page {page_number} of {total_pages}",
            origin=Point(MARGIN, height - 28.0),
            font=SMALL,
            color=GRAY,
        ),
    )


def heading(
    element_id: str,
    text: str,
    baseline: float,
    font: FontSpec = H1,
) -> TextSpec:

    return TextSpec(
        id=element_id,
        text=text,
        origin=Point(MARGIN, baseline),
        font=font,
        color=NAVY,
    )


def c01(layout: LayoutBuilder) -> DocumentSpec:

    page_1 = PageSpec(
        elements=(
            *page_decorations(1, 2),
            heading(
                "title",
                "Annual investment report",
                80.0,
                TITLE,
            ),
            heading(
                "section_1.heading",
                "1. Investment overview",
                135.0,
            ),
            *layout.paragraph(
                element_id="section_1.paragraph_1",
                text=(
                    "This report presents the financial "
                    "position and investment performance "
                    "of a synthetic portfolio during the "
                    "reporting period."
                ),
                origin=Point(MARGIN, 160.0),
                width=CONTENT_WIDTH,
                font=BODY,
            ),
            heading(
                "section_1.subsection_1.heading",
                "1.1 Investment objective",
                220.0,
                H2,
            ),
            *layout.paragraph(
                element_id="section_1.subsection_1.paragraph_1",
                text=(
                    "The portfolio seeks long-term capital "
                    "growth through investments in a "
                    "diversified range of financial assets."
                ),
                origin=Point(MARGIN, 245.0),
                width=CONTENT_WIDTH,
                font=BODY,
            ),
            heading(
                "section_1.subsection_2.heading",
                "1.2 Portfolio strategy",
                310.0,
                H2,
            ),
            heading(
                "section_1.subsection_2.topic_1",
                "1.2.1 Asset allocation",
                345.0,
                H3,
            ),
            *layout.paragraph(
                element_id="section_1.subsection_2.paragraph_1",
                text=(
                    "Asset allocation is determined by "
                    "market conditions, investment objectives "
                    "and predefined exposure limits."
                ),
                origin=Point(MARGIN, 370.0),
                width=CONTENT_WIDTH,
                font=BODY,
            ),
            heading(
                "section_1.subsection_2.topic_2",
                "1.2.2 Investment restrictions",
                430.0,
                H3,
            ),
            *layout.paragraph(
                element_id="section_1.subsection_2.paragraph_2",
                text=(
                    "The portfolio is subject to restrictions "
                    "concerning concentration, liquidity "
                    "and counterparty exposure."
                ),
                origin=Point(MARGIN, 455.0),
                width=CONTENT_WIDTH,
                font=BODY,
            ),
            heading(
                "section_2.heading",
                "2. Financial performance",
                540.0,
            ),
            *layout.paragraph(
                element_id="section_2.paragraph_1",
                text=(
                    "Financial performance is evaluated "
                    "using net asset value, investment "
                    "income and total portfolio return."
                ),
                origin=Point(MARGIN, 565.0),
                width=CONTENT_WIDTH,
                font=BODY,
            ),
        )
    )

    page_2 = PageSpec(
        elements=(
            *page_decorations(2, 2),
            heading(
                "section_2.subsection_1.heading",
                "2.1 Performance measurement",
                80.0,
                H2,
            ),
            *layout.paragraph(
                element_id="section_2.subsection_1.paragraph_1",
                text=(
                    "Performance is measured using changes "
                    "in portfolio valuation adjusted for "
                    "subscriptions, redemptions and "
                    "distributions."
                ),
                origin=Point(MARGIN, 105.0),
                width=CONTENT_WIDTH,
                font=BODY,
            ),
            heading(
                "section_3.heading",
                "3. Risk management",
                185.0,
            ),
            heading(
                "section_3.subsection_1.heading",
                "3.1 Market risk",
                220.0,
                H2,
            ),
            *layout.paragraph(
                element_id="section_3.subsection_1.paragraph_1",
                text=(
                    "Market risk represents the potential "
                    "impact of changes in market prices "
                    "on portfolio valuation."
                ),
                origin=Point(MARGIN, 245.0),
                width=CONTENT_WIDTH,
                font=BODY,
            ),
            heading(
                "section_3.subsection_2.heading",
                "3.2 Liquidity risk",
                310.0,
                H2,
            ),
            *layout.paragraph(
                element_id="section_3.subsection_2.paragraph_1",
                text=(
                    "Liquidity risk is monitored through "
                    "the assessment of trading volumes "
                    "and expected redemption requirements."
                ),
                origin=Point(MARGIN, 335.0),
                width=CONTENT_WIDTH,
                font=BODY,
            ),
            heading(
                "section_4.heading",
                "4. Notes to the report",
                420.0,
            ),
            *layout.paragraph(
                element_id="section_4.paragraph_1",
                text=(
                    "All entities, transactions and "
                    "financial values in this document "
                    "are synthetic and intended exclusively "
                    "for reconstruction benchmarking."
                ),
                origin=Point(MARGIN, 445.0),
                width=CONTENT_WIDTH,
                font=BODY,
            ),
        )
    )

    return DocumentSpec(
        id="C01",
        title="Document hierarchy",
        description=(
            "Sections, subsections, heading levels " "and cross-page continuation"
        ),
        level="complex",
        pages=(page_1, page_2),
        seed=SEED,
        tags=(
            "hierarchy",
            "sections",
            "headings",
            "paragraphs",
            "page_decorations",
        ),
    )


def c02(layout: LayoutBuilder) -> DocumentSpec:

    cells: list[CellSpec] = [
        CellSpec(
            row=0,
            column=0,
            row_span=2,
            text="Asset category",
            font=TABLE_HEADER,
            background=NAVY,
            color=WHITE,
        ),
        CellSpec(
            row=0,
            column=1,
            column_span=2,
            text="Current period",
            font=TABLE_HEADER,
            background=NAVY,
            color=WHITE,
            alignment="center",
        ),
        CellSpec(
            row=0,
            column=3,
            column_span=2,
            text="Previous period",
            font=TABLE_HEADER,
            background=NAVY,
            color=WHITE,
            alignment="center",
        ),
    ]

    for column, label in enumerate(
        ("Value", "Weight", "Value", "Weight"),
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
        ("Domestic equities", "42,500", "42.50%", "40,000", "40.00%"),
        ("International equities", "23,250", "23.25%", "25,000", "25.00%"),
        ("Total equities", "65,750", "65.75%", "65,000", "65.00%"),
        ("Government bonds", "15,000", "15.00%", "17,000", "17.00%"),
        ("Corporate bonds", "9,250", "9.25%", "8,000", "8.00%"),
        ("Total fixed income", "24,250", "24.25%", "25,000", "25.00%"),
        ("Cash and equivalents", "8,000", "8.00%", "7,500", "7.50%"),
        ("Other assets", "2,000", "2.00%", "2,500", "2.50%"),
        ("Total assets", "100,000", "100.00%", "100,000", "100.00%"),
        ("Operating liabilities", "(450)", "", "(400)", ""),
        ("Net assets", "99,550", "", "99,600", ""),
    )

    for row, row_values in enumerate(values, start=2):

        subtotal = row_values[0].startswith("Total")
        final_total = row_values[0] == "Net assets"

        for column, value in enumerate(row_values):

            cells.append(
                CellSpec(
                    row=row,
                    column=column,
                    text=value,
                    font=(TABLE_HEADER if subtotal or final_total else TABLE_BODY),
                    alignment=("left" if column == 0 else "right"),
                    background=(
                        LIGHT_BLUE if final_total else LIGHT_GRAY if subtotal else None
                    ),
                )
            )

    table = TableLayout(
        id="financial_statement",
        origin=Point(MARGIN, 125.0),
        column_widths=(165.0, 90.0, 80.0, 90.0, 80.0),
        row_heights=(30.0, 25.0) + (28.0,) * len(values),
        cells=tuple(cells),
        border_mode="horizontal",
        border_color=GRAY,
        border_width=0.5,
    )

    return DocumentSpec(
        id="C02",
        title="Complex financial statement",
        description=(
            "Hierarchical headers, subtotals, " "negative values and empty cells"
        ),
        level="complex",
        pages=(
            PageSpec(
                elements=(
                    *page_decorations(1, 1),
                    heading(
                        "title",
                        "Statement of net assets",
                        80.0,
                        TITLE,
                    ),
                    *layout.table(table),
                    *layout.paragraph(
                        element_id="table_note",
                        text=(
                            "Amounts are expressed in "
                            "thousands of EUR. Parentheses "
                            "indicate negative values. "
                            "Empty cells represent "
                            "non-applicable measurements."
                        ),
                        origin=Point(MARGIN, 530.0),
                        width=CONTENT_WIDTH,
                        font=SMALL,
                        color=GRAY,
                    ),
                )
            ),
        ),
        seed=SEED,
        tags=(
            "table",
            "hierarchical_headers",
            "subtotals",
            "empty_cells",
            "negative_values",
        ),
    )


def paginate_table(
    layout: LayoutBuilder,
    *,
    table_id: str,
    column_widths: tuple[float, ...],
    header_cells: tuple[CellSpec, ...],
    body_rows: tuple[tuple[str, ...], ...],
    top: float = 115.0,
    bottom: float = 770.0,
    header_height: float = 30.0,
    row_height: float = 25.0,
) -> tuple[tuple[PhysicalElementSpec, ...], ...]:

    if header_height <= 0 or row_height <= 0:
        raise ValueError("Invalid row dimensions")

    if not body_rows:
        raise ValueError("Table has no body rows")

    available_height = bottom - top - header_height

    rows_per_page = int(available_height // row_height)

    if rows_per_page < 1:
        raise ValueError("Insufficient space for table pagination")

    pages: list[tuple[PhysicalElementSpec, ...]] = []

    for start in range(
        0,
        len(body_rows),
        rows_per_page,
    ):

        chunk = body_rows[start : start + rows_per_page]

        cells = list(header_cells)

        for local_row, values in enumerate(
            chunk,
            start=1,
        ):

            if len(values) != len(column_widths):
                raise ValueError("Invalid number of table columns")

            global_row = start + local_row

            for column, value in enumerate(values):

                cells.append(
                    CellSpec(
                        row=local_row,
                        column=column,
                        text=value,
                        font=TABLE_BODY,
                        alignment=("left" if column == 0 else "right"),
                        background=(LIGHT_GRAY if global_row % 2 == 0 else None),
                    )
                )

        table = TableLayout(
            id=table_id,
            origin=Point(MARGIN, top),
            column_widths=column_widths,
            row_heights=((header_height,) + (row_height,) * len(chunk)),
            cells=tuple(cells),
            border_mode="horizontal",
            border_color=GRAY,
            border_width=0.25,
        )

        pages.append(layout.table(table))

    return tuple(pages)


def c03(layout: LayoutBuilder) -> DocumentSpec:

    rng = Random(SEED)

    headers = (
        "Security",
        "Quantity",
        "Price",
        "Market value",
    )

    header_cells = tuple(
        CellSpec(
            row=0,
            column=column,
            text=value,
            font=TABLE_HEADER,
            color=WHITE,
            background=NAVY,
            alignment=("left" if column == 0 else "right"),
        )
        for column, value in enumerate(headers)
    )

    rows: list[tuple[str, ...]] = []

    for number in range(1, 121):

        quantity = rng.randint(100, 5000)

        price = Decimal(rng.randint(1000, 50000)) / Decimal(100)

        market_value = quantity * price

        rows.append(
            (
                f"Synthetic security {number:03d}",
                f"{quantity:,}",
                f"{price:,.2f}",
                f"{market_value:,.2f}",
            )
        )

    table_pages = paginate_table(
        layout,
        table_id="holdings",
        column_widths=(205.0, 90.0, 90.0, 120.0),
        header_cells=header_cells,
        body_rows=tuple(rows),
    )

    total_pages = len(table_pages)

    pages = tuple(
        PageSpec(
            elements=(
                *page_decorations(
                    index + 1,
                    total_pages,
                ),
                heading(
                    "title",
                    (
                        "Schedule of investments"
                        if index == 0
                        else "Schedule of investments (continued)"
                    ),
                    80.0,
                    H1,
                ),
                *elements,
            )
        )
        for index, elements in enumerate(table_pages)
    )

    return DocumentSpec(
        id="C03",
        title="Multi-page investment table",
        description=(
            "120 investment rows with repeated " "headers and automatic pagination"
        ),
        level="complex",
        pages=pages,
        seed=SEED,
        tags=(
            "table",
            "pagination",
            "repeated_headers",
            "continuation",
        ),
    )


def c04(layout: LayoutBuilder) -> DocumentSpec:

    paragraph_text = (
        "The synthetic portfolio contains a diversified "
        "selection of financial instruments. Investment "
        "exposure is monitored through periodic valuation "
        "and analysis of portfolio characteristics."
    )

    page_1 = PageSpec(
        elements=(
            *page_decorations(1, 4),
            heading(
                "title",
                "Portfolio overview",
                80.0,
                TITLE,
            ),
            *layout.paragraph(
                element_id="introduction",
                text=paragraph_text,
                origin=Point(MARGIN, 130.0),
                width=CONTENT_WIDTH,
                font=BODY,
            ),
            RectangleSpec(
                id="summary_background",
                bbox=BoundingBox(MARGIN, 200.0, 550.0, 300.0),
                fill_color=LIGHT_BLUE,
            ),
            TextSpec(
                id="summary_label",
                text="Total portfolio value",
                origin=Point(60.0, 230.0),
                font=H2,
                color=NAVY,
            ),
            TextSpec(
                id="summary_value",
                text="125,430,000 EUR",
                origin=Point(60.0, 275.0),
                font=FontSpec("Roboto-Bold", 28.0),
                color=GREEN,
            ),
        )
    )

    column_width = (CONTENT_WIDTH - 2 * 15.0) / 3

    columns: list[PhysicalElementSpec] = []

    for column, title in enumerate(("Equities", "Fixed income", "Liquidity")):

        x = MARGIN + column * (column_width + 15.0)

        columns.append(
            TextSpec(
                id=f"column_{column + 1}.heading",
                text=title,
                origin=Point(x, 130.0),
                font=H2,
                color=NAVY,
            )
        )

        columns.extend(
            layout.paragraph(
                element_id=f"column_{column + 1}.paragraph",
                text=paragraph_text,
                origin=Point(x, 155.0),
                width=column_width,
                font=BODY,
            )
        )

    page_2 = PageSpec(
        elements=(
            *page_decorations(2, 4),
            heading(
                "title",
                "Portfolio composition",
                80.0,
                TITLE,
            ),
            *columns,
        )
    )

    landscape_width = PAGE_HEIGHT
    landscape_height = PAGE_WIDTH

    values = (
        (
            "Asset category",
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
        ),
        (
            "Equities",
            "61,200",
            "62,400",
            "63,100",
            "64,500",
            "65,200",
            "65,750",
        ),
        (
            "Fixed income",
            "24,800",
            "24,600",
            "24,500",
            "24,400",
            "24,300",
            "24,250",
        ),
        (
            "Cash",
            "9,000",
            "8,900",
            "8,700",
            "8,500",
            "8,200",
            "8,000",
        ),
    )

    cells = tuple(
        CellSpec(
            row=row,
            column=column,
            text=value,
            font=(TABLE_HEADER if row == 0 else TABLE_BODY),
            alignment=("left" if column == 0 else "right"),
            background=(LIGHT_BLUE if row == 0 else None),
        )
        for row, row_values in enumerate(values)
        for column, value in enumerate(row_values)
    )

    table = TableLayout(
        id="landscape_table",
        origin=Point(MARGIN, 125.0),
        column_widths=(150.0,) + (100.0,) * 6,
        row_heights=(30.0,) * len(values),
        cells=cells,
    )

    page_3 = PageSpec(
        width=landscape_width,
        height=landscape_height,
        elements=(
            *page_decorations(
                3,
                4,
                width=landscape_width,
                height=landscape_height,
            ),
            heading(
                "title",
                "Monthly portfolio valuation",
                80.0,
                TITLE,
            ),
            *layout.table(table),
        ),
    )

    compact_width = 419.5276
    compact_height = 595.2756

    page_4 = PageSpec(
        width=compact_width,
        height=compact_height,
        elements=(
            *page_decorations(
                4,
                4,
                width=compact_width,
                height=compact_height,
            ),
            heading(
                "title",
                "Additional information",
                80.0,
                H1,
            ),
            *layout.paragraph(
                element_id="compact_paragraph",
                text=paragraph_text,
                origin=Point(MARGIN, 120.0),
                width=compact_width - 2 * MARGIN,
                font=BODY,
            ),
        ),
    )

    return DocumentSpec(
        id="C04",
        title="Variable document layout",
        description=("Single-column, three-column, landscape " "and compact pages"),
        level="complex",
        pages=(page_1, page_2, page_3, page_4),
        seed=SEED,
        tags=(
            "layout",
            "columns",
            "landscape",
            "page_size",
        ),
    )


def scalability_page(
    layout: LayoutBuilder,
    page_number: int,
    total_pages: int,
) -> PageSpec:

    rng = Random(SEED + page_number)

    values: list[tuple[str, ...]] = [("Asset", "Quantity", "Price", "Value")]

    for row in range(1, 11):

        quantity = rng.randint(100, 5000)

        price = Decimal(rng.randint(1000, 50000)) / Decimal(100)

        value = quantity * price

        values.append(
            (
                f"Asset {page_number:04d}-{row:02d}",
                f"{quantity:,}",
                f"{price:,.2f}",
                f"{value:,.2f}",
            )
        )

    cells = tuple(
        CellSpec(
            row=row,
            column=column,
            text=value,
            font=(TABLE_HEADER if row == 0 else TABLE_BODY),
            alignment=("left" if column == 0 else "right"),
            background=(
                LIGHT_BLUE if row == 0 else LIGHT_GRAY if row % 2 == 0 else None
            ),
        )
        for row, row_values in enumerate(values)
        for column, value in enumerate(row_values)
    )

    table = TableLayout(
        id="portfolio_table",
        origin=Point(MARGIN, 175.0),
        column_widths=(205.0, 90.0, 90.0, 120.0),
        row_heights=(26.0,) * len(values),
        cells=cells,
        border_mode="horizontal",
        border_color=GRAY,
    )

    return PageSpec(
        elements=(
            *page_decorations(
                page_number,
                total_pages,
                label="Scalability benchmark",
            ),
            heading(
                "title",
                f"Portfolio report {page_number:04d}",
                80.0,
                H1,
            ),
            *layout.paragraph(
                element_id="introduction",
                text=(
                    "This page contains synthetic investment "
                    "data for evaluating document reconstruction "
                    "performance under increasing document size."
                ),
                origin=Point(MARGIN, 115.0),
                width=CONTENT_WIDTH,
                font=BODY,
            ),
            *layout.table(table),
            TextSpec(
                id="note",
                text="All values are synthetic.",
                origin=Point(MARGIN, 500.0),
                font=SMALL,
                color=GRAY,
            ),
        )
    )


def build_scalability_scenarios(
    layout: LayoutBuilder,
) -> tuple[DocumentSpec, ...]:

    page_counts = (1, 10, 100, 500)

    scenarios: list[DocumentSpec] = []

    base_pages = tuple(
        scalability_page(
            layout,
            page_number,
            500,
        )
        for page_number in range(1, 501)
    )

    for page_count in page_counts:

        pages: list[PageSpec] = []

        for page_number, base_page in enumerate(
            base_pages[:page_count],
            start=1,
        ):

            elements = tuple(
                (
                    replace(
                        element,
                        text=f"Page {page_number} of {page_count}",
                    )
                    if (isinstance(element, TextSpec) and element.id == "page_footer")
                    else element
                )
                for element in base_page.elements
            )

            pages.append(
                replace(
                    base_page,
                    elements=elements,
                )
            )

        scenarios.append(
            DocumentSpec(
                id=f"C05-{page_count:03d}",
                title=f"Scalability: {page_count} pages",
                description=(
                    "Controlled document scaling with " "consistent page complexity"
                ),
                level="complex",
                pages=tuple(pages),
                seed=SEED,
                tags=(
                    "scalability",
                    "performance",
                    f"pages_{page_count}",
                ),
            )
        )

    return tuple(scenarios)


def build_complex_scenarios(
    registry: FontRegistry,
) -> tuple[DocumentSpec, ...]:

    calculator = TextMetricsCalculator(registry)

    try:
        layout = LayoutBuilder(calculator)

        return (
            c01(layout),
            c02(layout),
            c03(layout),
            c04(layout),
            *build_scalability_scenarios(layout),
        )

    finally:
        calculator.close()
