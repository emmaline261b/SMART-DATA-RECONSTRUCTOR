from dataclasses import dataclass, field
from typing import Literal

# ============================================================
# COLORS
# ============================================================


@dataclass(frozen=True, slots=True)
class Color:
    red: float
    green: float
    blue: float
    opacity: float = 1.0


# ============================================================
# COMMON FORMATTING
# ============================================================


@dataclass(frozen=True, slots=True)
class BoxEdges:
    top: float | None = None
    right: float | None = None
    bottom: float | None = None
    left: float | None = None


@dataclass(frozen=True, slots=True)
class BorderStyle:
    width: float | None = None
    color: Color | None = None

    kind: Literal["solid", "dashed", "dotted", "double", "none"] | None = None


# ============================================================
# PHYSICAL STYLES
# ============================================================


@dataclass(frozen=True, slots=True)
class TextStyle:
    font_name: str | None = None
    font_size: float | None = None

    bold: bool | None = None
    italic: bool | None = None
    underline: bool | None = None
    strikethrough: bool | None = None

    foreground_color: Color | None = None
    background_color: Color | None = None

    baseline_shift: float | None = None
    character_spacing: float | None = None
    word_spacing: float | None = None

    vertical_position: Literal["normal", "superscript", "subscript"] | None = None


@dataclass(frozen=True, slots=True)
class GraphicStyle:
    fill_color: Color | None = None
    stroke_color: Color | None = None
    stroke_width: float | None = None
    dash_pattern: tuple[float, ...] | None = None


@dataclass(slots=True)
class StyleRegistry:
    text_styles: dict[str, TextStyle] = field(default_factory=dict[str, TextStyle])

    graphic_styles: dict[str, GraphicStyle] = field(default_factory=dict[str, GraphicStyle])


# ============================================================
# LOGICAL STYLES
# ============================================================


@dataclass(frozen=True, slots=True)
class ParagraphStyle:
    alignment: Literal["left", "center", "right", "justify"] | None = None

    line_spacing: float | None = None

    indent_left: float | None = None
    indent_right: float | None = None
    first_line_indent: float | None = None

    space_before: float | None = None
    space_after: float | None = None


@dataclass(frozen=True, slots=True)
class CellStyle:
    background_color: Color | None = None

    vertical_alignment: Literal["top", "center", "bottom"] | None = None

    padding: BoxEdges | None = None

    border_top: BorderStyle | None = None
    border_right: BorderStyle | None = None
    border_bottom: BorderStyle | None = None
    border_left: BorderStyle | None = None


@dataclass(frozen=True, slots=True)
class TableStyle:
    width: float | None = None

    alignment: Literal["left", "center", "right"] | None = None

    background_color: Color | None = None
    cell_spacing: float | None = None

    default_cell_style_id: str | None = None

    border_top: BorderStyle | None = None
    border_right: BorderStyle | None = None
    border_bottom: BorderStyle | None = None
    border_left: BorderStyle | None = None

    border_inside_horizontal: BorderStyle | None = None
    border_inside_vertical: BorderStyle | None = None


@dataclass(frozen=True, slots=True)
class PageLayout:
    margins: BoxEdges | None = None

    orientation: Literal["portrait", "landscape"] | None = None

    column_count: int | None = None
    column_spacing: float | None = None


@dataclass(slots=True)
class LogicalStyleRegistry:
    paragraph_styles: dict[str, ParagraphStyle] = field(default_factory=dict[str, ParagraphStyle])

    cell_styles: dict[str, CellStyle] = field(default_factory=dict[str, CellStyle])

    table_styles: dict[str, TableStyle] = field(default_factory=dict[str, TableStyle])

    page_layouts: dict[str, PageLayout] = field(default_factory=dict[str, PageLayout])
