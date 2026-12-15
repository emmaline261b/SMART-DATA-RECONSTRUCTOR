"""Table detection.

1. Ruled tables: horizontal and vertical rules (lines, thin rectangles and
   the edges of cell-shading rectangles) are snapped into a grid; missing
   inner rules mean merged cells.
2. Borderless tables: consecutive rows of text pieces whose left edges line
   up in the same column positions.
"""

from dataclasses import dataclass, field

from src.udm.geometry import BoundingBox
from src.udm.physical import GraphicElement, TextFragment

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
