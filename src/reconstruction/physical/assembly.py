"""Shared assembly of engine output into the physical UDM layer.

Every adapter only has to report *raw characters* (or short text chunks)
and *raw graphics* in displayed, top-left-origin coordinates. This module
groups them into style-homogeneous runs on a single line, which is the
granularity the structure builder works with. Keeping this step common
makes the engine comparison fair: differences come from what the engines
extract, not from different grouping code.
"""

from dataclasses import dataclass
from math import isfinite
from typing import Literal

from src.udm.geometry import BoundingBox, PageGeometry
from src.udm.physical import GraphicElement, PhysicalPage, TextFragment
from src.udm.styles import StyleRegistry, TextStyle

_BOLD_MARKERS = ("bold", "black", "heavy", "demi", "semibold", "extrabold")
_ITALIC_MARKERS = ("italic", "oblique")


@dataclass(frozen=True, slots=True)
class RawChar:
    """A character (or short chunk) reported by an engine.

    Coordinates are PDF points with the origin at the top-left corner.
    """

    text: str
    x0: float
    y0: float
    x1: float
    y1: float

    style: TextStyle

    # Direction of the text on the displayed page, degrees counter-clockwise.
    rotation: float = 0.0


@dataclass(frozen=True, slots=True)
class RawGraphic:
    x0: float
    y0: float
    x1: float
    y1: float

    kind: Literal["line", "rectangle", "image"] = "rectangle"
    filled: bool | None = None
    stroked: bool | None = None


def style_from_font(
    font_name: str | None,
    font_size: float | None,
    *,
    bold: bool | None = None,
    italic: bool | None = None,
    color: str | None = None,
) -> TextStyle:
    """Build a TextStyle, inferring weight/slant from the font name when
    the engine does not report them."""

    clean_name = font_name.split("+", 1)[-1] if font_name else None
    lowered = (clean_name or "").lower()

    if bold is None and lowered:
        bold = any(marker in lowered for marker in _BOLD_MARKERS)

    if italic is None and lowered:
        italic = any(marker in lowered for marker in _ITALIC_MARKERS)

    size = (
        round(font_size, 2)
        if font_size is not None and isfinite(font_size) and font_size > 0
        else None
    )

    return TextStyle(
        font_name=clean_name,
        font_size=size,
        bold=bold,
        italic=italic,
        color=color,
    )


def rgb_to_hex(red: float, green: float, blue: float) -> str | None:
    components = (red, green, blue)

    if not all(isfinite(c) and 0 <= c <= 1 for c in components):
        return None

    return "#" + "".join(f"{round(c * 255):02x}" for c in components)


def color_from_components(value: object) -> str | None:
    """Convert gray / RGB / CMYK component tuples (0..1) to hex."""

    if isinstance(value, (int, float)):
        gray = float(value)
        return rgb_to_hex(gray, gray, gray)

    if not isinstance(value, (tuple, list)):
        return None

    raw = [component for component in value if isinstance(component, (int, float))]  # type: ignore[union-attr]
    components = [float(component) for component in raw]

    if len(components) == 1:
        return rgb_to_hex(components[0], components[0], components[0])

    if len(components) == 3:
        return rgb_to_hex(*components)

    if len(components) == 4:
        c, m, y, k = components
        return rgb_to_hex((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))

    return None


class PageAssembler:
    """Collects raw engine output for one page and builds a PhysicalPage."""

    def __init__(
        self,
        page_number: int,
        geometry: PageGeometry,
        styles: StyleRegistry,
    ) -> None:
        self.page_number = page_number
        self.geometry = geometry
        self._styles = styles
        self._chars: list[RawChar] = []
        self._graphics: list[RawGraphic] = []

    def add_char(self, char: RawChar) -> None:
        if not char.text or char.text in ("\r", "\n"):
            return

        if not all(isfinite(v) for v in (char.x0, char.y0, char.x1, char.y1)):
            return

        self._chars.append(char)

    def add_graphic(self, graphic: RawGraphic) -> None:
        if not all(isfinite(v) for v in (graphic.x0, graphic.y0, graphic.x1, graphic.y1)):
            return

        self._graphics.append(graphic)

    # --------------------------------------------------------

    def build(self) -> PhysicalPage:
        page_id = f"physical.page_{self.page_number}"

        page = PhysicalPage(
            id=page_id,
            page_number=self.page_number,
            geometry=self.geometry,
        )

        for index, (text, bbox, style, rotation) in enumerate(self._runs(), start=1):
            page.text_fragments.append(
                TextFragment(
                    id=f"{page_id}.run_{index}",
                    text=text,
                    bbox=bbox,
                    style_id=self._styles.register(style),
                    rotation=round(rotation, 1),
                )
            )

        for index, graphic in enumerate(self._graphics, start=1):
            bbox = BoundingBox(
                min(graphic.x0, graphic.x1),
                min(graphic.y0, graphic.y1),
                max(graphic.x0, graphic.x1),
                max(graphic.y0, graphic.y1),
            )
            kind = graphic.kind
            if kind == "rectangle" and min(bbox.width, bbox.height) <= 2.0:
                kind = "line"

            page.graphic_elements.append(
                GraphicElement(
                    id=f"{page_id}.graphic_{index}",
                    kind=kind,
                    bbox=bbox,
                    filled=graphic.filled,
                    stroked=graphic.stroked,
                )
            )

        return page

    # --------------------------------------------------------

    def _vertical_rules(self) -> list[tuple[float, float, float]]:
        rules: list[tuple[float, float, float]] = []
        for g in self._graphics:
            if g.kind == "image":
                continue
            x0, x1 = sorted((g.x0, g.x1))
            y0, y1 = sorted((g.y0, g.y1))
            if x1 - x0 <= 2.0 and y1 - y0 > 2.0:
                rules.append(((x0 + x1) / 2, y0, y1))
            elif x1 - x0 > 2.0 and y1 - y0 > 2.0:  # rectangle edges (cells)
                rules.extend(((x0, y0, y1), (x1, y0, y1)))
        return rules

    def _runs(self) -> list[tuple[str, BoundingBox, TextStyle, float]]:
        runs: list[tuple[str, BoundingBox, TextStyle, float]] = []
        rules = self._vertical_rules()

        def crosses_rule(left: RawChar, right: RawChar) -> bool:
            middle = (right.y0 + right.y1) / 2
            return any(
                left.x1 - 0.5 <= x <= right.x0 + 0.5 and y0 <= middle <= y1
                for x, y0, y1 in rules
            )

        text: list[str] = []
        box: list[float] = []
        style: TextStyle | None = None
        last: RawChar | None = None

        def flush() -> None:
            nonlocal text, box, style, last
            joined = "".join(text).strip()
            if joined and style is not None and box and last is not None:
                runs.append((joined, BoundingBox(*box), style, last.rotation))
            text, box, style, last = [], [], None, None

        for char in self._chars:
            size = char.style.font_size or max(char.y1 - char.y0, 1.0)

            if last is not None and style is not None:
                last_height = max(last.y1 - last.y0, 1.0)
                same_line = abs(
                    (char.y0 + char.y1) / 2 - (last.y0 + last.y1) / 2
                ) < max(last_height, char.y1 - char.y0) * 0.5
                gap = char.x0 - last.x1

                if (
                    not same_line
                    or char.x0 < last.x0 - 0.5  # jumped backwards (ligature parts share a box)
                    or gap > size * 1.5   # large gap: separate column / cell
                    or char.style != style
                    or abs(char.rotation - last.rotation) > 1.0
                    or (gap > 0 and crosses_rule(last, char))
                ):
                    # A space that only separates two styles belongs to neither.
                    flush()
                elif gap > size * 0.15 and not text[-1].endswith(" ") and not char.text.startswith(" "):
                    text.append(" ")

            if not text and not char.text.strip():
                continue  # do not start a run with whitespace

            if not text:
                style = char.style
            if char.text.strip():  # whitespace does not extend the box
                box = (
                    [char.x0, char.y0, char.x1, char.y1]
                    if not box
                    else [
                        min(box[0], char.x0),
                        min(box[1], char.y0),
                        max(box[2], char.x1),
                        max(box[3], char.y1),
                    ]
                )

            text.append(char.text)
            last = char

        flush()
        return runs
