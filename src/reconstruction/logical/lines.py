"""Text lines: the basic unit the structure builder reasons about."""

import re
from collections import Counter
from dataclasses import dataclass, field

from src.udm.physical import PhysicalPage, TextFragment
from src.udm.styles import StyleRegistry, TextStyle
from src.udm.text import join_fragments

# Bullets, dashes and private-use glyphs (Symbol / Wingdings bullets).
BULLET_CHARS = "•◦▪▫‣⁃●○■□–—-·∙➢➤►▶✓✔"
_BULLET = re.compile(rf"^\s*([{re.escape(BULLET_CHARS)}]|[-])\s*")
_ENUM = re.compile(r"^\s*(\(?(?:\d{1,3}|[a-zA-Z]|[ivxlcIVXLC]{1,5})[.)])\s+")


def list_marker(text: str) -> str | None:
    """Return the list marker at the start of ``text`` (if any)."""

    match = _BULLET.match(text) or _ENUM.match(text)
    if match is None:
        return None
    return match.group(1).strip()


@dataclass(slots=True)
class Line:
    page: int
    fragments: list[TextFragment]
    styles: list[TextStyle]

    x0: float = 0.0
    y0: float = 0.0
    x1: float = 0.0
    y1: float = 0.0

    text: str = ""
    size: float = 0.0
    bold: bool = False
    italic: bool = False
    caps: bool = False
    color: str | None = None
    font: str | None = None

    underline: bool = False
    flags: set[str] = field(default_factory=set[str])

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def center_y(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def fragment_ids(self) -> list[str]:
        return [fragment.id for fragment in self.fragments]

    def finalize(self) -> "Line":
        boxes = [f.bbox for f in self.fragments if f.bbox is not None]
        self.x0 = min(b.x0 for b in boxes)
        self.y0 = min(b.y0 for b in boxes)
        self.x1 = max(b.x1 for b in boxes)
        self.y1 = max(b.y1 for b in boxes)
        self.text = join_fragments(self.fragments)

        weights: Counter[float] = Counter()
        bold = italic = 0
        colors: Counter[str | None] = Counter()
        fonts: Counter[str | None] = Counter()
        total = 0
        for fragment, style in zip(self.fragments, self.styles, strict=True):
            n = max(len(fragment.text.strip()), 1)
            total += n
            weights[round(style.font_size or (fragment.bbox.height if fragment.bbox else 0), 1)] += n
            bold += n if style.bold else 0
            italic += n if style.italic else 0
            colors[style.color] += n
            fonts[style.font_name] += n

        self.size = weights.most_common(1)[0][0] if weights else 0.0
        # A line counts as bold/italic only if (almost) all of it is.
        self.bold = bold >= 0.8 * total
        self.italic = italic >= 0.8 * total
        self.color = colors.most_common(1)[0][0]
        self.font = fonts.most_common(1)[0][0]
        letters = [c for c in self.text if c.isalpha()]
        self.caps = len(letters) >= 3 and all(c.isupper() for c in letters)
        return self


def build_lines(
    page: PhysicalPage,
    fragments: list[TextFragment],
    styles: StyleRegistry,
    *,
    split_gap: float = 1.5,
) -> list[Line]:
    """Group fragments into lines.

    Fragments on the same baseline are split into separate lines when a
    horizontal gap larger than ``split_gap`` × font size separates them
    (columns, table cells), with one exception: a lone list marker is kept
    with the text after it.
    """

    located = [f for f in fragments if f.bbox is not None]
    located.sort(key=lambda f: (f.bbox.center_y, f.bbox.x0))  # type: ignore[union-attr]

    rows: list[list[TextFragment]] = []
    for fragment in located:
        box = fragment.bbox
        assert box is not None
        for row in reversed(rows[-6:]):
            ref = row[0].bbox
            assert ref is not None
            overlap = min(ref.y1, box.y1) - max(ref.y0, box.y0)
            if overlap >= 0.5 * min(ref.height, box.height):
                row.append(fragment)
                break
        else:
            rows.append([fragment])

    def style_of(fragment: TextFragment) -> TextStyle:
        return styles.text_styles.get(fragment.style_id or "", TextStyle())

    lines: list[Line] = []
    for row in rows:
        row.sort(key=lambda f: f.bbox.x0)  # type: ignore[union-attr]
        current: list[TextFragment] = []
        for fragment in row:
            if current:
                previous = current[-1]
                assert previous.bbox is not None and fragment.bbox is not None
                size = style_of(previous).font_size or previous.bbox.height
                gap = fragment.bbox.x0 - previous.bbox.x1
                marker_only = len(current) == 1 and list_marker(previous.text + " x") is not None and len(previous.text) <= 4
                if gap > split_gap * size and not (marker_only and gap < 6 * size):
                    lines.append(Line(page.page_number, current, [style_of(f) for f in current]).finalize())
                    current = []
            current.append(fragment)
        if current:
            lines.append(Line(page.page_number, current, [style_of(f) for f in current]).finalize())

    return [line for line in lines if line.text]
