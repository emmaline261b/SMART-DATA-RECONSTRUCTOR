from __future__ import annotations

from src.udm.geometry import BoundingBox, Point
from src.udm.styles import Color

from ..font_registry import FontRegistry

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
GRAY = Color(0.42, 0.42, 0.42)
RED = Color(0.70, 0.05, 0.20)
GREEN = Color(0.0, 0.35, 0.22)
LIGHT_GRAY = Color(0.92, 0.92, 0.92)


def a01() -> DocumentSpec:

    samples = (
        "Annual financial report",
        "Net asset value per share",
        "Management fee: 0.15%",
        "Total assets: 1,234,567.89",
        "Currency: EUR USD GBP PLN CHF",
        "Zażółć gęślą jaźń",
        "Évaluation des actifs",
        "Vermögensübersicht",
        "Información financiera",
        "€ £ $ ¥",
        "α β γ Δ Ω",
    )

    return DocumentSpec(
        id="A01",
        title="Basic text and Unicode",
        description="Unicode text extraction",
        level="atomic",
        pages=(
            PageSpec(
                elements=tuple(
                    TextSpec(
                        id=f"text_{index + 1}",
                        text=sample,
                        origin=Point(50.0, 60.0 + index * 30),
                    )
                    for index, sample in enumerate(samples)
                )
            ),
        ),
        tags=("text", "unicode"),
    )


def a02(registry: FontRegistry) -> DocumentSpec:

    faces = registry.compatible_faces()

    if not faces:
        raise ValueError("No compatible font faces")

    pages: list[PageSpec] = []

    for face in faces:

        elements: list[TextSpec] = [
            TextSpec(
                id="font_name",
                text=face.postscript_name,
                origin=Point(40.0, 40.0),
                font=FontSpec(face.face_id, 12.0),
            )
        ]

        y = 80.0

        for index, size in enumerate(
            (6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 14.0, 18.0, 24.0)
        ):

            elements.append(
                TextSpec(
                    id=f"sample_{index + 1}",
                    text=f"Net assets 1,234.56 ({size:g} pt)",
                    origin=Point(40.0, y),
                    font=FontSpec(face.face_id, size),
                )
            )

            y += max(25.0, size * 1.6)

        pages.append(PageSpec(elements=tuple(elements)))

    return DocumentSpec(
        id="A02",
        title="Font faces and sizes",
        description="Individual font variants at multiple sizes",
        level="atomic",
        pages=tuple(pages),
        tags=("font", "size", "weight", "italic"),
    )


def a03() -> DocumentSpec:

    samples = (
        "Agyp",
        "WWW",
        "iii",
        "1234567890",
        "AVATAR",
        "minimum",
        "Total net assets",
        "(1,234.56)",
    )

    elements: list[TextSpec | LineSpec] = []

    for index, sample in enumerate(samples):

        x = 70.0
        y = 80.0 + index * 65.0

        elements.extend(
            (
                LineSpec(
                    id=f"baseline_{index + 1}",
                    start=Point(40.0, y),
                    end=Point(550.0, y),
                    color=LIGHT_GRAY,
                    width=0.25,
                ),
                TextSpec(
                    id=f"text_{index + 1}",
                    text=sample,
                    origin=Point(x, y),
                    font=FontSpec("ArialMT", 24.0),
                ),
            )
        )

    return DocumentSpec(
        id="A03",
        title="Text and character geometry",
        description="Glyph dimensions and baseline positions",
        level="atomic",
        pages=(PageSpec(elements=tuple(elements)),),
        tags=("geometry", "character", "glyph"),
    )


def a04() -> DocumentSpec:

    elements: list[TextSpec] = []

    for index, spacing in enumerate((-0.5, 0.0, 0.25, 0.5, 1.0, 2.0)):

        elements.append(
            TextSpec(
                id=f"character_spacing_{index + 1}",
                text="Annual financial report",
                origin=Point(50.0, 60.0 + index * 35),
                font=FontSpec("ArialMT", 12.0),
                character_spacing=spacing,
            )
        )

    for index, spacing in enumerate((-0.5, 0.0, 1.0, 2.0, 4.0, 8.0)):

        elements.append(
            TextSpec(
                id=f"word_spacing_{index + 1}",
                text="Total net asset value",
                origin=Point(50.0, 320.0 + index * 35),
                font=FontSpec("ArialMT", 12.0),
                word_spacing=spacing,
            )
        )

    return DocumentSpec(
        id="A04",
        title="Character and word spacing",
        description="Positive, negative and zero spacing",
        level="atomic",
        pages=(PageSpec(elements=tuple(elements)),),
        tags=("character_spacing", "word_spacing"),
    )


def a05() -> DocumentSpec:

    colors = (BLACK, NAVY, GRAY, RED, GREEN)

    elements: list[TextSpec] = []

    for index, color in enumerate(colors):

        elements.append(
            TextSpec(
                id=f"color_{index + 1}",
                text="Financial statement",
                origin=Point(50.0, 60.0 + index * 35),
                font=FontSpec("ArialMT", 14.0),
                color=color,
            )
        )

    for index, opacity in enumerate((1.0, 0.75, 0.5, 0.25, 0.0)):

        elements.append(
            TextSpec(
                id=f"opacity_{index + 1}",
                text="Transparency sample",
                origin=Point(50.0, 300.0 + index * 35),
                font=FontSpec("ArialMT", 14.0),
                color=Color(0.08, 0.15, 0.30, opacity),
            )
        )

    return DocumentSpec(
        id="A05",
        title="Foreground color and opacity",
        description="RGB text colors and alpha values",
        level="atomic",
        pages=(PageSpec(elements=tuple(elements)),),
        tags=("color", "opacity"),
    )


def a06() -> DocumentSpec:

    backgrounds = (
        (LIGHT_GRAY, BLACK),
        (NAVY, WHITE),
        (GREEN, WHITE),
        (Color(0.95, 0.90, 0.75), BLACK),
        (Color(0.1, 0.3, 0.6, 0.25), BLACK),
    )

    elements: list[TextSpec | RectangleSpec] = []

    for index, (background, foreground) in enumerate(backgrounds):

        y = 50.0 + index * 80.0

        elements.extend(
            (
                RectangleSpec(
                    id=f"background_{index + 1}",
                    bbox=BoundingBox(40.0, y, 550.0, y + 50),
                    fill_color=background,
                ),
                TextSpec(
                    id=f"text_{index + 1}",
                    text="Statement of financial position",
                    origin=Point(55.0, y + 30),
                    font=FontSpec("ArialMT", 12.0),
                    color=foreground,
                ),
            )
        )

    return DocumentSpec(
        id="A06",
        title="Text backgrounds",
        description="Text painted over colored rectangles",
        level="atomic",
        pages=(PageSpec(elements=tuple(elements)),),
        tags=("background", "color", "overlap"),
    )


def a07() -> DocumentSpec:

    elements: list[LineSpec | RectangleSpec] = []

    for index, width in enumerate((0.25, 0.5, 0.75, 1.0, 2.0, 4.0)):

        y = 50.0 + index * 30.0

        elements.append(
            LineSpec(
                id=f"line_{index + 1}",
                start=Point(50.0, y),
                end=Point(300.0, y),
                width=width,
            )
        )

    for index, pattern in enumerate(((), (3.0, 2.0), (1.0, 2.0), (6.0, 2.0, 1.0, 2.0))):

        y = 270.0 + index * 30.0

        elements.append(
            LineSpec(
                id=f"dash_{index + 1}",
                start=Point(50.0, y),
                end=Point(300.0, y),
                dash_pattern=pattern,
            )
        )

    elements.extend(
        (
            LineSpec(
                id="vertical",
                start=Point(350.0, 50.0),
                end=Point(350.0, 230.0),
            ),
            LineSpec(
                id="diagonal",
                start=Point(400.0, 50.0),
                end=Point(500.0, 230.0),
            ),
            RectangleSpec(
                id="outline_rectangle",
                bbox=BoundingBox(50.0, 430.0, 250.0, 510.0),
                stroke_color=BLACK,
            ),
            RectangleSpec(
                id="filled_rectangle",
                bbox=BoundingBox(300.0, 430.0, 500.0, 510.0),
                fill_color=NAVY,
            ),
            RectangleSpec(
                id="combined_rectangle",
                bbox=BoundingBox(50.0, 550.0, 250.0, 630.0),
                fill_color=LIGHT_GRAY,
                stroke_color=RED,
                stroke_width=2.0,
                dash_pattern=(4.0, 2.0),
            ),
        )
    )

    return DocumentSpec(
        id="A07",
        title="Lines and rectangles",
        description="Vector geometry and stroke styles",
        level="atomic",
        pages=(PageSpec(elements=tuple(elements)),),
        tags=("line", "rectangle", "stroke", "dash"),
    )


def a08() -> DocumentSpec:

    angles = (
        0.0,
        15.0,
        30.0,
        45.0,
        90.0,
        135.0,
        180.0,
        270.0,
    )

    elements = tuple(
        TextSpec(
            id=f"rotation_{index + 1}",
            text=f"Rotation {angle:g}",
            origin=Point(
                150.0 + (index % 2) * 280.0,
                100.0 + (index // 2) * 190.0,
            ),
            font=FontSpec("ArialMT", 12.0),
            rotation=angle,
        )
        for index, angle in enumerate(angles)
    )

    return DocumentSpec(
        id="A08",
        title="Text rotation",
        description="Multiple text rotation angles",
        level="atomic",
        pages=(PageSpec(elements=elements),),
        tags=("text", "rotation", "geometry"),
    )


def a09() -> DocumentSpec:

    pages = tuple(
        PageSpec(
            rotation=rotation,
            elements=(
                TextSpec(
                    id="text_1",
                    text=f"Page rotation: {rotation}",
                    origin=Point(50.0, 60.0),
                ),
                TextSpec(
                    id="text_2",
                    text="Net asset value: 123.45",
                    origin=Point(100.0, 200.0),
                ),
                RectangleSpec(
                    id="rectangle_1",
                    bbox=BoundingBox(100.0, 250.0, 300.0, 350.0),
                    stroke_color=NAVY,
                ),
            ),
        )
        for rotation in (0, 90, 180, 270)
    )

    return DocumentSpec(
        id="A09",
        title="Page rotation",
        description="All four standard PDF page rotations",
        level="atomic",
        pages=pages,
        tags=("page", "rotation"),
    )


def a10() -> DocumentSpec:

    elements = (
        TextSpec(
            id="text_1",
            text="Page geometry sample",
            origin=Point(100.0, 120.0),
        ),
        RectangleSpec(
            id="rectangle_1",
            bbox=BoundingBox(100.0, 150.0, 300.0, 250.0),
            stroke_color=BLACK,
        ),
    )

    return DocumentSpec(
        id="A10",
        title="PDF page geometry",
        description="MediaBox, CropBox and UserUnit",
        level="atomic",
        pages=(
            PageSpec(elements=elements),
            PageSpec(
                media_box=BoundingBox(20.0, 30.0, 620.0, 830.0),
                elements=elements,
            ),
            PageSpec(
                crop_box=BoundingBox(40.0, 50.0, 550.0, 790.0),
                elements=elements,
            ),
            PageSpec(
                user_unit=2.0,
                elements=elements,
            ),
            PageSpec(
                media_box=BoundingBox(20.0, 30.0, 620.0, 830.0),
                crop_box=BoundingBox(60.0, 70.0, 580.0, 790.0),
                rotation=90,
                user_unit=1.5,
                elements=elements,
            ),
        ),
        tags=("mediabox", "cropbox", "userunit"),
    )


def a11() -> DocumentSpec:

    samples = (
        "office financial efficient",
        "ofﬁce ﬁnancial efﬁcient",
        "ﬀ ﬁ ﬂ",
        "−123.45 +123.45",
        "1\u00a0234.56",
        "10% 10‰",
        "© ® ™",
        "– — …",
        "x² x³ H₂O",
        "≤ ≥ ≠ ±",
        "æ Æ œ Œ ß",
    )

    return DocumentSpec(
        id="A11",
        title="Ligatures and special characters",
        description="Explicit Unicode ligatures and symbols",
        level="atomic",
        pages=(
            PageSpec(
                elements=tuple(
                    TextSpec(
                        id=f"sample_{index + 1}",
                        text=sample,
                        origin=Point(50.0, 60.0 + index * 35),
                        font=FontSpec("EBGaramond-Regular", 14.0),
                    )
                    for index, sample in enumerate(samples)
                )
            ),
        ),
        tags=("ligature", "unicode", "symbols"),
    )


def a12() -> DocumentSpec:

    pages = tuple(
        PageSpec(
            elements=(
                TextSpec(
                    id="page_label",
                    text=f"Unique page identifier: {number:03d}",
                    origin=Point(50.0, 60.0),
                ),
                TextSpec(
                    id="value",
                    text=f"Net asset value: {number * 123.45:.2f}",
                    origin=Point(50.0, 100.0),
                ),
            ),
        )
        for number in range(1, 21)
    )

    return DocumentSpec(
        id="A12",
        title="Selective page extraction",
        description="Twenty individually identifiable pages",
        level="atomic",
        pages=pages,
        tags=("selective_pages", "page_identity"),
    )


def build_atomic_scenarios(
    registry: FontRegistry,
) -> tuple[DocumentSpec, ...]:

    return (
        a01(),
        a02(registry),
        a03(),
        a04(),
        a05(),
        a06(),
        a07(),
        a08(),
        a09(),
        a10(),
        a11(),
        a12(),
    )
