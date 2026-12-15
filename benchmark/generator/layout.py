from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from src.udm.geometry import BoundingBox, Point
from src.udm.styles import Color

from .font_metrics import TextMetricsCalculator

from .specification import (
    FontSpec,
    LineSpec,
    PhysicalElementSpec,
    RectangleSpec,
    TextSpec,
)

type Alignment = Literal["left", "center", "right"]

type VerticalAlignment = Literal["top", "center", "bottom"]

type BorderMode = Literal["full", "horizontal", "outer", "none"]


BLACK = Color(0.0, 0.0, 0.0)


@dataclass(frozen=True, slots=True)
class TextRun:
    text: str
    font: FontSpec = FontSpec()
    color: Color = BLACK
    baseline_shift: float = 0.0
    character_spacing: float = 0.0
    word_spacing: float = 0.0


@dataclass(frozen=True, slots=True)
class CellSpec:
    row: int
    column: int
    text: str

    row_span: int = 1
    column_span: int = 1

    font: FontSpec = FontSpec()
    color: Color = BLACK
    background: Color | None = None

    alignment: Alignment = "left"
    vertical_alignment: VerticalAlignment = "center"

    padding: float = 5.0
    line_spacing: float = 1.25


@dataclass(frozen=True, slots=True)
class TableLayout:
    id: str
    origin: Point

    column_widths: tuple[float, ...]
    row_heights: tuple[float, ...]
    cells: tuple[CellSpec, ...]

    border_mode: BorderMode = "full"
    border_color: Color = BLACK
    border_width: float = 0.5


class LayoutBuilder:

    def __init__(
        self,
        calculator: TextMetricsCalculator,
    ) -> None:
        self.calculator = calculator

    def text_width(
        self,
        text: str,
        font: FontSpec,
    ) -> float:

        if not text:
            return 0.0

        return self.calculator.measure(
            TextSpec(
                id="measurement",
                text=text,
                origin=Point(0.0, 0.0),
                font=font,
            )
        ).advance_width

    def wrap_text(
        self,
        text: str,
        font: FontSpec,
        max_width: float,
    ) -> tuple[str, ...]:

        if max_width <= 0:
            raise ValueError("Invalid text width")

        lines: list[str] = []

        for paragraph in text.split("\n"):

            if not paragraph:
                lines.append("")
                continue

            current = ""

            for word in paragraph.split():

                candidate = f"{current} {word}" if current else word

                if self.text_width(candidate, font) <= max_width:

                    current = candidate
                    continue

                if current:
                    lines.append(current)

                if self.text_width(word, font) > max_width:

                    raise ValueError(f"Word exceeds available width: {word}")

                current = word

            if current:
                lines.append(current)

        return tuple(lines)

    def aligned_text(
        self,
        *,
        element_id: str,
        text: str,
        x: float,
        baseline: float,
        width: float,
        font: FontSpec,
        alignment: Alignment = "left",
        color: Color = BLACK,
    ) -> TextSpec:

        text_width = self.text_width(text, font)

        if text_width > width + 0.000001:
            raise ValueError(f"Text exceeds available width: {text}")

        match alignment:

            case "left":
                origin_x = x

            case "center":
                origin_x = x + (width - text_width) / 2

            case "right":
                origin_x = x + width - text_width

        return TextSpec(
            id=element_id,
            text=text,
            origin=Point(origin_x, baseline),
            font=font,
            color=color,
        )

    def paragraph(
        self,
        *,
        element_id: str,
        text: str,
        origin: Point,
        width: float,
        font: FontSpec,
        line_spacing: float = 1.35,
        alignment: Alignment = "left",
        color: Color = BLACK,
    ) -> tuple[TextSpec, ...]:

        if line_spacing <= 0:
            raise ValueError("Invalid line spacing")

        lines = self.wrap_text(text, font, width)

        line_height = font.size * line_spacing

        return tuple(
            self.aligned_text(
                element_id=f"{element_id}.line_{index + 1}",
                text=line,
                x=origin.x,
                baseline=origin.y + index * line_height,
                width=width,
                font=font,
                alignment=alignment,
                color=color,
            )
            for index, line in enumerate(lines)
            if line
        )

    def mixed_line(
        self,
        *,
        element_id: str,
        origin: Point,
        runs: tuple[TextRun, ...],
    ) -> tuple[TextSpec, ...]:

        elements: list[TextSpec] = []

        cursor = origin.x

        for index, run in enumerate(runs):

            if not run.text:
                continue

            element = TextSpec(
                id=f"{element_id}.run_{index + 1}",
                text=run.text,
                origin=Point(cursor, origin.y),
                font=run.font,
                color=run.color,
                baseline_shift=run.baseline_shift,
                character_spacing=run.character_spacing,
                word_spacing=run.word_spacing,
            )

            elements.append(element)

            cursor += self.calculator.measure(element).advance_width

        return tuple(elements)

    @staticmethod
    def _boundaries(
        origin: float,
        sizes: tuple[float, ...],
    ) -> tuple[float, ...]:

        boundaries = [origin]

        for size in sizes:

            if size <= 0:
                raise ValueError("Layout dimensions must be positive")

            boundaries.append(boundaries[-1] + size)

        return tuple(boundaries)

    @staticmethod
    def _validate_table(
        table: TableLayout,
    ) -> dict[tuple[int, int], CellSpec]:

        rows = len(table.row_heights)
        columns = len(table.column_widths)

        if rows == 0 or columns == 0:
            raise ValueError("Empty table")

        occupied: dict[tuple[int, int], CellSpec] = {}

        for cell in table.cells:

            if cell.row < 0 or cell.column < 0:
                raise ValueError("Negative cell index")

            if cell.row_span < 1 or cell.column_span < 1:
                raise ValueError("Invalid cell span")

            if cell.row + cell.row_span > rows:
                raise ValueError("Cell exceeds table rows")

            if cell.column + cell.column_span > columns:
                raise ValueError("Cell exceeds table columns")

            if cell.padding < 0 or cell.line_spacing <= 0:
                raise ValueError("Invalid cell spacing")

            for row in range(
                cell.row,
                cell.row + cell.row_span,
            ):

                for column in range(
                    cell.column,
                    cell.column + cell.column_span,
                ):

                    position = (row, column)

                    if position in occupied:
                        raise ValueError(f"Overlapping cells: {position}")

                    occupied[position] = cell

        if len(occupied) != rows * columns:
            raise ValueError("Table contains undefined cell positions")

        return occupied

    def table(
        self,
        table: TableLayout,
    ) -> tuple[PhysicalElementSpec, ...]:

        occupied = self._validate_table(table)

        xs = self._boundaries(
            table.origin.x,
            table.column_widths,
        )

        ys = self._boundaries(
            table.origin.y,
            table.row_heights,
        )

        backgrounds: list[RectangleSpec] = []
        borders: list[LineSpec] = []
        texts: list[TextSpec] = []

        rows = len(table.row_heights)
        columns = len(table.column_widths)

        for cell in table.cells:

            cell_id = f"{table.id}.row_{cell.row + 1}" f".cell_{cell.column + 1}"

            x0 = xs[cell.column]
            x1 = xs[cell.column + cell.column_span]

            y0 = ys[cell.row]
            y1 = ys[cell.row + cell.row_span]

            if cell.background is not None:

                backgrounds.append(
                    RectangleSpec(
                        id=f"{cell_id}.background",
                        bbox=BoundingBox(x0, y0, x1, y1),
                        fill_color=cell.background,
                    )
                )

            if not cell.text:
                continue

            width = x1 - x0 - 2 * cell.padding

            lines = self.wrap_text(
                cell.text,
                cell.font,
                width,
            )

            line_height = cell.font.size * cell.line_spacing

            metrics = self.calculator.measure(
                TextSpec(
                    id="measurement",
                    text="Ag",
                    origin=Point(0.0, 0.0),
                    font=cell.font,
                )
            )

            ascent = -metrics.typographic_bbox.y0
            descent = metrics.typographic_bbox.y1

            content_height = ascent + descent + (len(lines) - 1) * line_height

            available_height = y1 - y0 - 2 * cell.padding

            if content_height > available_height + 0.000001:
                raise ValueError(f"Cell content exceeds height: {cell_id}")

            match cell.vertical_alignment:

                case "top":
                    top = y0 + cell.padding

                case "center":
                    top = y0 + cell.padding + (available_height - content_height) / 2

                case "bottom":
                    top = y1 - cell.padding - content_height

            baseline = top + ascent

            for index, line in enumerate(lines):

                if not line:
                    continue

                texts.append(
                    self.aligned_text(
                        element_id=(f"{cell_id}.line_{index + 1}"),
                        text=line,
                        x=x0 + cell.padding,
                        baseline=(baseline + index * line_height),
                        width=width,
                        font=cell.font,
                        alignment=cell.alignment,
                        color=cell.color,
                    )
                )

        def add_border(
            start: Point,
            end: Point,
        ) -> None:

            borders.append(
                LineSpec(
                    id=(f"{table.id}.border_{len(borders) + 1}"),
                    start=start,
                    end=end,
                    color=table.border_color,
                    width=table.border_width,
                )
            )

        if table.border_mode != "none":

            for row in range(rows + 1):

                if table.border_mode == "outer" and row not in (0, rows):
                    continue

                for column in range(columns):

                    if 0 < row < rows:

                        above = occupied[(row - 1, column)]
                        below = occupied[(row, column)]

                        if above is below:
                            continue

                    add_border(
                        Point(xs[column], ys[row]),
                        Point(xs[column + 1], ys[row]),
                    )

            if table.border_mode in ("full", "outer"):

                for column in range(columns + 1):

                    if table.border_mode == "outer" and column not in (0, columns):
                        continue

                    for row in range(rows):

                        if 0 < column < columns:

                            left = occupied[(row, column - 1)]
                            right = occupied[(row, column)]

                            if left is right:
                                continue

                        add_border(
                            Point(xs[column], ys[row]),
                            Point(xs[column], ys[row + 1]),
                        )

        return (
            *backgrounds,
            *borders,
            *texts,
        )
