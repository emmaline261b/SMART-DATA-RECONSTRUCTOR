"""Table detection.

1. Ruled tables: horizontal and vertical rules (lines, thin rectangles and
   the edges of cell-shading rectangles) are snapped into a grid; missing
   inner rules mean merged cells.
2. Borderless tables: consecutive rows of text pieces whose left edges line
   up in the same column positions.
3. Tables located by a layout model: the model says *where* the table is;
   rows and columns come from rules inside that area if there are any,
   otherwise from the horizontal projection of the text (see
   ``table_in_placement``). The projection method is the baseline for a
   future table-structure model.
"""

import re

from dataclasses import dataclass, field

from src.udm.geometry import BoundingBox
from src.udm.physical import GraphicElement, TextFragment
from src.udm.styles import TextStyle

from .lines import Line

_SNAP = 2.0  # pt


@dataclass(slots=True)
class DetectedCell:
    row: int
    column: int
    row_span: int
    column_span: int
    bbox: BoundingBox
    fragments: list[TextFragment] = field(default_factory=list[TextFragment])


@dataclass(slots=True)
class DetectedTable:
    page: int
    bbox: BoundingBox
    rows: int
    columns: int
    cells: list[DetectedCell]
    column_edges: list[float]
    ruled: bool = True
    used_graphic_ids: set[str] = field(default_factory=set[str])
    pages: list[int] = field(default_factory=list[int])
    placement_id: str | None = None
    header_rows: int | None = None  # None = decide later from typography
    source: str | None = None  # structure model that built the grid (None = rules/alignment)

    def __post_init__(self) -> None:
        if not self.pages:
            self.pages = [self.page]

    @property
    def y0(self) -> float:
        return self.bbox.y0

    @property
    def y1(self) -> float:
        return self.bbox.y1

    @property
    def x0(self) -> float:
        return self.bbox.x0

    @property
    def x1(self) -> float:
        return self.bbox.x1


@dataclass(slots=True)
class _Segment:
    horizontal: bool
    position: float  # y for horizontal, x for vertical
    start: float
    end: float
    source: str


def _segments(graphics: list[GraphicElement]) -> list[_Segment]:
    segments: list[_Segment] = []
    for g in graphics:
        if g.kind == "image":
            continue
        b = g.bbox
        if max(b.width, b.height) < 4.0:
            continue  # dots, glyph debris
        if b.height <= _SNAP and b.width > _SNAP:
            segments.append(_Segment(True, b.center_y, b.x0, b.x1, g.id))
        elif b.width <= _SNAP and b.height > _SNAP:
            segments.append(_Segment(False, b.center_x, b.y0, b.y1, g.id))
        elif b.width > _SNAP and b.height > _SNAP:
            # Rectangle: cell shading or a box. Use its edges.
            segments.append(_Segment(True, b.y0, b.x0, b.x1, g.id))
            segments.append(_Segment(True, b.y1, b.x0, b.x1, g.id))
            segments.append(_Segment(False, b.x0, b.y0, b.y1, g.id))
            segments.append(_Segment(False, b.x1, b.y0, b.y1, g.id))
    return segments


def _touches(a: _Segment, b: _Segment, tolerance: float = 2.5) -> bool:
    if a.horizontal == b.horizontal:
        return (
            abs(a.position - b.position) <= tolerance
            and a.start <= b.end + tolerance
            and b.start <= a.end + tolerance
        )
    h, v = (a, b) if a.horizontal else (b, a)
    return (
        h.start - tolerance <= v.position <= h.end + tolerance
        and v.start - tolerance <= h.position <= v.end + tolerance
    )


def _cluster(values: list[float], tolerance: float = _SNAP) -> list[float]:
    result: list[float] = []
    for value in sorted(values):
        if result and value - result[-1] <= tolerance:
            continue
        result.append(value)
    return result


def _covered(segments: list[_Segment], horizontal: bool, position: float, start: float, end: float) -> bool:
    """Is the edge [start, end] at ``position`` drawn (>= 60 % covered)?"""

    length = end - start
    if length <= 0:
        return True
    pieces = sorted(
        (max(s.start, start), min(s.end, end))
        for s in segments
        if s.horizontal == horizontal and abs(s.position - position) <= _SNAP + 0.5
    )
    covered = 0.0
    cursor = start
    for a, b in pieces:
        if b <= cursor:
            continue
        covered += b - max(a, cursor)
        cursor = b
    return covered >= 0.6 * length


def detect_ruled_tables(page: int, graphics: list[GraphicElement]) -> list[DetectedTable]:
    segments = _segments(graphics)
    if not segments:
        return []

    # Connected components of touching segments.
    parent = list(range(len(segments)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    order = sorted(range(len(segments)), key=lambda i: min(segments[i].start, segments[i].position))
    for index, i in enumerate(order):
        for j in order[index + 1 : index + 400]:
            if _touches(segments[i], segments[j]):
                parent[find(i)] = find(j)

    components: dict[int, list[_Segment]] = {}
    for i, segment in enumerate(segments):
        components.setdefault(find(i), []).append(segment)

    tables: list[DetectedTable] = []
    for group in components.values():
        horizontal = [s for s in group if s.horizontal]
        vertical = [s for s in group if not s.horizontal]
        if len(horizontal) < 2 or len(vertical) < 2:
            continue

        ys = _cluster([s.position for s in horizontal])
        xs = _cluster([s.position for s in vertical])
        if len(ys) < 2 or len(xs) < 2 or (len(ys) - 1) * (len(xs) - 1) < 2:
            continue

        rows, columns = len(ys) - 1, len(xs) - 1

        # Union-find over grid cells: merge neighbours without a rule between them.
        cell_parent = list(range(rows * columns))

        def cfind(i: int) -> int:
            while cell_parent[i] != i:
                cell_parent[i] = cell_parent[cell_parent[i]]
                i = cell_parent[i]
            return i

        for r in range(rows):
            for c in range(columns):
                if c + 1 < columns and not _covered(group, False, xs[c + 1], ys[r], ys[r + 1]):
                    cell_parent[cfind(r * columns + c)] = cfind(r * columns + c + 1)
                if r + 1 < rows and not _covered(group, True, ys[r + 1], xs[c], xs[c + 1]):
                    cell_parent[cfind(r * columns + c)] = cfind((r + 1) * columns + c)

        spans: dict[int, list[tuple[int, int]]] = {}
        for r in range(rows):
            for c in range(columns):
                spans.setdefault(cfind(r * columns + c), []).append((r, c))

        cells: list[DetectedCell] = []
        for members in spans.values():
            r0 = min(r for r, _ in members)
            r1 = max(r for r, _ in members)
            c0 = min(c for _, c in members)
            c1 = max(c for _, c in members)
            cells.append(
                DetectedCell(r0, c0, r1 - r0 + 1, c1 - c0 + 1, BoundingBox(xs[c0], ys[r0], xs[c1 + 1], ys[r1 + 1]))
            )
        if len(cells) < 2:
            continue  # a framed box, not a table

        cells.sort(key=lambda cell: (cell.row, cell.column))
        tables.append(
            DetectedTable(
                page=page,
                bbox=BoundingBox(xs[0], ys[0], xs[-1], ys[-1]),
                rows=rows,
                columns=columns,
                cells=cells,
                column_edges=xs,
                used_graphic_ids={s.source for s in group},
            )
        )

    return tables


def assign_fragments(table: DetectedTable, fragments: list[TextFragment]) -> list[TextFragment]:
    """Put fragments into cells; return the fragments that are outside."""

    outside: list[TextFragment] = []
    for fragment in fragments:
        box = fragment.bbox
        if box is None or not table.bbox.contains_point(box.center_x, box.center_y, 1.0):
            outside.append(fragment)
            continue
        for cell in table.cells:
            if cell.bbox.contains_point(box.center_x, box.center_y, 0.5):
                cell.fragments.append(fragment)
                break
        else:
            outside.append(fragment)

    for cell in table.cells:
        cell.fragments.sort(key=lambda f: (round(f.bbox.center_y / 3), f.bbox.x0))  # type: ignore[union-attr]
    return outside


# ============================================================
# BORDERLESS TABLES
# ============================================================


def detect_borderless_tables(page: int, lines: list[Line], page_width: float) -> tuple[list[DetectedTable], list[Line]]:
    """Find runs of >= 3 rows with >= 2 aligned pieces each."""

    rows: list[list[Line]] = []
    for line in sorted(lines, key=lambda l: (l.center_y, l.x0)):
        if rows and abs(rows[-1][0].center_y - line.center_y) < 0.5 * max(line.height, 1):
            rows[-1].append(line)
        else:
            rows.append([line])

    tables: list[DetectedTable] = []
    consumed: set[int] = set()
    index = 0
    while index < len(rows):
        start_row = rows[index]
        if len(start_row) < 2:
            index += 1
            continue

        starts = [piece.x0 for piece in sorted(start_row, key=lambda l: l.x0)]
        run = [start_row]
        j = index + 1
        while j < len(rows):
            row = sorted(rows[j], key=lambda l: l.x0)
            previous = run[-1][0]
            gap = row[0].y0 - previous.y1
            if (
                len(row) == len(starts)
                and all(abs(p.x0 - s) <= 5 for p, s in zip(row, starts))
                and gap < 2.5 * max(previous.height, 1)
            ):
                run.append(row)
                j += 1
            else:
                break

        # Flowing text in a multi-column layout fills its column on almost
        # every line; table columns rarely do. Reject runs where >= 2
        # columns are "full".
        right_edge = max(p.x1 for r in run for p in r)
        bounds = starts[1:] + [right_edge]
        full_columns = 0
        for c in range(len(starts)):
            span = max(bounds[c] - starts[c], 1.0)
            fills = sorted(sorted(r, key=lambda l: l.x0)[c].width / span for r in run)
            if fills[len(fills) // 2] > 0.75 and span > 0.25 * page_width:
                full_columns += 1

        # Text that flows from row to row (next row starts in lower case)
        # is a paragraph in a column layout, not a table column.
        flowing = False
        if len(run) >= 2:
            for c in range(len(starts)):
                column = [sorted(r, key=lambda l: l.x0)[c].text for r in run]
                continued = sum(1 for nxt in column[1:] if nxt[:1].islower())
                if continued >= 0.6 * (len(column) - 1):
                    flowing = True

        if len(run) >= 3 and full_columns < 2 and not flowing:
            edges = starts + [max(p.x1 for r in run for p in r)]
            cells: list[DetectedCell] = []
            for r, row in enumerate(run):
                for c, piece in enumerate(sorted(row, key=lambda l: l.x0)):
                    cell = DetectedCell(r, c, 1, 1, BoundingBox(piece.x0, piece.y0, piece.x1, piece.y1))
                    cell.fragments.extend(piece.fragments)
                    cells.append(cell)
                    consumed.add(id(piece))
            pieces = [p for r in run for p in r]
            tables.append(
                DetectedTable(
                    page=page,
                    bbox=BoundingBox(
                        min(p.x0 for p in pieces), min(p.y0 for p in pieces),
                        max(p.x1 for p in pieces), max(p.y1 for p in pieces),
                    ),
                    rows=len(run),
                    columns=len(starts),
                    cells=cells,
                    column_edges=edges,
                    ruled=False,
                )
            )
            index = j
        else:
            index += 1

    remaining = [line for line in lines if id(line) not in consumed]
    return tables, remaining


# ============================================================
# TABLES LOCATED BY A LAYOUT MODEL
# ============================================================

_NUMBER = re.compile(r"^[(\-–+]?[£$€%]?\s?\d[\d,.]*\s?[%p)]?$|^n/?a$|^nil$|^[-–]$", re.I)


def _box(lines: list[Line]) -> BoundingBox:
    return BoundingBox(min(l.x0 for l in lines), min(l.y0 for l in lines),
                       max(l.x1 for l in lines), max(l.y1 for l in lines))


def table_in_placement(
    page: int,
    area: BoundingBox,
    pieces: list[Line],
    graphics: list[GraphicElement],
    *,
    min_gutter: float = 3.0,
) -> DetectedTable | None:
    """Build a table inside ``area`` (where a layout model saw a table).

    ``pieces`` are the text lines inside the area, already split at large
    gaps. Rules inside the area are used when they form a grid covering
    most of it; otherwise rows and columns come from the text:

    * rows: pieces whose vertical extents overlap form one row;
    * columns: the x-ranges of pieces in rows with at least two pieces are
      projected onto the x axis; empty strips (>= ``min_gutter`` pt) separate
      columns. Using the *extent* of the text rather than its left edge
      handles right-aligned numbers. Rows with a single piece (section
      labels like "Change in net assets per share") do not take part in the
      projection, so they cannot merge columns; they span the columns they
      overlap.

    Known weak spots (this is the baseline for a table-structure model):

    * cells whose text wraps onto several lines become several rows;
    * two columns closer than ``min_gutter`` merge;
    * text that sits between columns (e.g. a header over a gap) creates an
      extra column.
    """

    if not pieces:
        return None

    inside = [g for g in graphics if g.kind != "image" and _overlaps(g.bbox, area, 4.0)]
    for grid in sorted(detect_ruled_tables(page, inside), key=lambda t: -_overlap_area(t.bbox, area)):
        if _overlap_area(grid.bbox, area) >= 0.6 * max(area.width * area.height, 1.0):
            fragments = [f for line in pieces for f in line.fragments]
            outside = assign_fragments(grid, fragments)
            if any(cell.fragments for cell in grid.cells) and len(outside) <= 0.2 * max(len(fragments), 1):
                return grid
            break  # a grid that does not hold the text: fall back to the text

    # ---- rows -------------------------------------------------------------
    rows: list[list[Line]] = []
    for piece in sorted(pieces, key=lambda l: (l.center_y, l.x0)):
        if rows:
            last = rows[-1]
            top = min(l.y0 for l in last)
            bottom = max(l.y1 for l in last)
            overlap = min(bottom, piece.y1) - max(top, piece.y0)
            if overlap >= 0.5 * min(piece.height, bottom - top):
                last.append(piece)
                continue
        rows.append([piece])
    for row in rows:
        row.sort(key=lambda l: l.x0)

    # ---- columns (projection of multi-piece rows) -------------------------
    spans = sorted((p.x0, p.x1) for row in rows if len(row) >= 2 for p in row)
    if not spans:
        return None
    columns: list[list[float]] = [[spans[0][0], spans[0][1]]]
    for x0, x1 in spans[1:]:
        if x0 - columns[-1][1] >= min_gutter:
            columns.append([x0, x1])
        else:
            columns[-1][1] = max(columns[-1][1], x1)
    if len(columns) < 2:
        return None

    def column_range(piece: Line) -> tuple[int, int]:
        hit = [i for i, (c0, c1) in enumerate(columns) if min(c1, piece.x1) - max(c0, piece.x0) > 0]
        if not hit:  # in a gutter: nearest column
            centre = (piece.x0 + piece.x1) / 2
            nearest = min(range(len(columns)), key=lambda i: abs((columns[i][0] + columns[i][1]) / 2 - centre))
            return nearest, nearest
        return hit[0], hit[-1]

    cells: list[DetectedCell] = []
    for r, row in enumerate(rows):
        by_start: dict[int, DetectedCell] = {}
        for piece in row:
            c0, c1 = column_range(piece)
            cell = by_start.get(c0)
            if cell is None:
                cell = DetectedCell(r, c0, 1, c1 - c0 + 1, BoundingBox(piece.x0, piece.y0, piece.x1, piece.y1))
                by_start[c0] = cell
                cells.append(cell)
            else:
                cell.column_span = max(cell.column_span, c1 - c0 + 1)
                cell.bbox = BoundingBox(min(cell.bbox.x0, piece.x0), min(cell.bbox.y0, piece.y0),
                                        max(cell.bbox.x1, piece.x1), max(cell.bbox.y1, piece.y1))
            cell.fragments.extend(piece.fragments)

    # Header rows: leading rows without any numeric cell (at most 3).
    header_rows = 0
    for row in rows[:3]:
        if any(_NUMBER.match(p.text.strip()) for p in row):
            break
        header_rows += 1
    if header_rows == len(rows):
        header_rows = 0

    edges = [c[0] for c in columns] + [columns[-1][1]]
    return DetectedTable(
        page=page,
        bbox=_box(pieces),
        rows=len(rows),
        columns=len(columns),
        cells=cells,
        column_edges=edges,
        ruled=False,
        header_rows=header_rows,
    )


def _overlaps(a: BoundingBox, b: BoundingBox, tolerance: float) -> bool:
    return a.x0 <= b.x1 + tolerance and b.x0 <= a.x1 + tolerance and a.y0 <= b.y1 + tolerance and b.y0 <= a.y1 + tolerance


def _overlap_area(a: BoundingBox, b: BoundingBox) -> float:
    w = min(a.x1, b.x1) - max(a.x0, b.x0)
    h = min(a.y1, b.y1) - max(a.y0, b.y0)
    return w * h if w > 0 and h > 0 else 0.0


def style_header_rows(table: DetectedTable, styles: dict[str, TextStyle], *, max_rows: int = 5) -> int | None:
    """Header rows told apart by typography (colour, weight, font, size).

    Rows from the top are header rows while the text in their value columns
    (all but the first column) looks the same as in the first row, until a
    row with a number whose value text looks different. Rows with no text in
    the value columns (section labels such as "Income") count only if a
    header-styled row follows them. Returns None when typography does not
    tell (header and body look the same, e.g. Vanguard reports), so another
    rule can decide.

    "Coloured = header" would be wrong: totals are often coloured too.
    """

    def key(fragment: TextFragment) -> tuple[object, ...] | None:
        style = styles.get(fragment.style_id or "")
        if style is None:
            return None
        return (style.font_name, round(style.font_size or 0, 1), style.bold, style.italic, style.color)

    rows: dict[int, list[TextFragment]] = {}
    for cell in table.cells:
        if cell.column > 0:
            rows.setdefault(cell.row, []).extend(f for f in cell.fragments if f.text.strip())
    if not rows:
        return None

    reference: set[tuple[object, ...] | None] | None = None
    last_header = -1
    for row in range(min(table.rows, max_rows + 1)):
        fragments = rows.get(row)
        if not fragments:
            continue
        keys = {key(f) for f in fragments}
        if reference is None:
            reference = keys
            last_header = row
            continue
        if keys == reference:
            last_header = row
            continue
        has_number = any(_NUMBER.match(f.text.strip()) for f in fragments)
        if has_number and not keys & reference and last_header + 1 <= max_rows:
            return last_header + 1
        return None
    return None
