"""Build a table grid from the objects a table-structure model detected.

Rows and columns come from the model; text comes from the PDF. Every text
fragment goes to the row and column that hold it, so a label that wraps
onto two lines stays in one cell when the model sees one row.

Steps:

1. keep rows and columns above ``min_confidence`` and drop duplicates
   (boxes that overlap a stronger box of the same kind by more than half);
2. put each fragment into the row and column it overlaps most (nearest one
   if it overlaps none);
3. drop rows and columns without text;
4. header rows: leading rows that lie inside a "table column header" box;
5. merge cells covered by a "table spanning cell" only if at most one of
   them has text, so two values (or two periods) are never glued together.
"""

from src.reconstruction.logical.tables import DetectedCell, DetectedTable
from src.udm.geometry import BoundingBox
from src.udm.physical import TextFragment

from .structure import StructureObject, TableStructure

ROW = "table row"
COLUMN = "table column"
HEADER = "table column header"
SPANNING = "table spanning cell"


def _overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def _dedupe(objects: list[StructureObject], vertical: bool) -> list[StructureObject]:
    kept: list[StructureObject] = []
    for obj in sorted(objects, key=lambda o: -o.confidence):
        a0, a1 = (obj.bbox.y0, obj.bbox.y1) if vertical else (obj.bbox.x0, obj.bbox.x1)
        duplicate = False
        for other in kept:
            b0, b1 = (other.bbox.y0, other.bbox.y1) if vertical else (other.bbox.x0, other.bbox.x1)
            if _overlap(a0, a1, b0, b1) > 0.5 * max(min(a1 - a0, b1 - b0), 1e-6):
                duplicate = True
                break
        if not duplicate:
            kept.append(obj)
    return sorted(kept, key=lambda o: (o.bbox.y0 + o.bbox.y1) if vertical else (o.bbox.x0 + o.bbox.x1))


def _pick(lo: float, hi: float, bands: list[tuple[float, float]]) -> int:
    best = max(range(len(bands)), key=lambda i: _overlap(lo, hi, *bands[i]))
    if _overlap(lo, hi, *bands[best]) > 0:
        return best
    centre = (lo + hi) / 2
    return min(range(len(bands)), key=lambda i: abs((bands[i][0] + bands[i][1]) / 2 - centre))


def _reading_order(fragments: list[TextFragment]) -> list[TextFragment]:
    """Lines top to bottom, left to right within a line.

    A fragment joins a line when it overlaps it vertically by at least half
    of its own height, so a superscript footnote marker (small, set higher)
    stays after the word it belongs to instead of starting the cell.
    """

    lines: list[tuple[float, float, list[TextFragment]]] = []
    for fragment in sorted(fragments, key=lambda f: f.bbox.y0 if f.bbox else 0.0):
        box = fragment.bbox
        assert box is not None
        for index, (y0, y1, members) in enumerate(lines):
            if _overlap(box.y0, box.y1, y0, y1) >= 0.5 * max(box.y1 - box.y0, 1e-6):
                members.append(fragment)
                lines[index] = (min(y0, box.y0), max(y1, box.y1), members)
                break
        else:
            lines.append((box.y0, box.y1, [fragment]))
    return [f for _, _, members in lines for f in sorted(members, key=lambda f: f.bbox.x0 if f.bbox else 0.0)]


def _union(boxes: list[BoundingBox]) -> BoundingBox:
    return BoundingBox(min(b.x0 for b in boxes), min(b.y0 for b in boxes),
                       max(b.x1 for b in boxes), max(b.y1 for b in boxes))


def table_from_structure(
    page: int,
    structure: TableStructure,
    fragments: list[TextFragment],
    *,
    min_confidence: float = 0.5,
) -> DetectedTable | None:
    placed = [f for f in fragments if f.bbox is not None and f.text.strip()]
    rows = _dedupe(structure.of(ROW, min_confidence), vertical=True)
    columns = _dedupe(structure.of(COLUMN, min_confidence), vertical=False)
    if not placed or len(rows) < 1 or len(columns) < 2:
        return None

    row_bands = [(r.bbox.y0, r.bbox.y1) for r in rows]
    column_bands = [(c.bbox.x0, c.bbox.x1) for c in columns]

    grid: dict[tuple[int, int], list[TextFragment]] = {}
    for fragment in placed:
        box = fragment.bbox
        assert box is not None
        r = _pick(box.y0, box.y1, row_bands)
        c = _pick(box.x0, box.x1, column_bands)
        grid.setdefault((r, c), []).append(fragment)

    used_rows = sorted({r for r, _ in grid})
    used_columns = sorted({c for _, c in grid})
    if len(used_columns) < 2:
        return None
    row_index = {r: i for i, r in enumerate(used_rows)}
    column_index = {c: i for i, c in enumerate(used_columns)}
    cells_text: dict[tuple[int, int], list[TextFragment]] = {
        (row_index[r], column_index[c]): _reading_order(items) for (r, c), items in grid.items()
    }
    row_boxes = [row_bands[r] for r in used_rows]
    column_boxes = [column_bands[c] for c in used_columns]

    # ---- header rows --------------------------------------------------------
    headers = structure.of(HEADER, min_confidence)
    header_rows: int | None = None
    if headers:
        header_rows = 0
        for y0, y1 in row_boxes:
            if any(_overlap(y0, y1, h.bbox.y0, h.bbox.y1) >= 0.5 * max(y1 - y0, 1e-6) for h in headers):
                header_rows += 1
            else:
                break
        if header_rows == len(row_boxes):
            header_rows = 0

    # ---- spanning cells -------------------------------------------------------
    covered: set[tuple[int, int]] = set()
    cells: list[DetectedCell] = []
    for span in sorted(structure.of(SPANNING, min_confidence), key=lambda o: -o.confidence):
        rs = [i for i, (y0, y1) in enumerate(row_boxes)
              if _overlap(y0, y1, span.bbox.y0, span.bbox.y1) >= 0.5 * max(y1 - y0, 1e-6)]
        cs = [i for i, (x0, x1) in enumerate(column_boxes)
              if _overlap(x0, x1, span.bbox.x0, span.bbox.x1) >= 0.5 * max(x1 - x0, 1e-6)]
        if not rs or not cs or len(rs) * len(cs) < 2:
            continue
        rs = list(range(rs[0], rs[-1] + 1))
        cs = list(range(cs[0], cs[-1] + 1))
        keys = [(r, c) for r in rs for c in cs]
        if any(k in covered for k in keys):
            continue
        filled = [k for k in keys if k in cells_text]
        if len(filled) != 1:
            continue
        texts = [f for k in keys for f in cells_text.get(k, [])]
        covered.update(keys)
        cells.append(DetectedCell(rs[0], cs[0], len(rs), len(cs),
                                  _union([f.bbox for f in texts if f.bbox is not None]), texts))

    for (r, c), texts in sorted(cells_text.items()):
        if (r, c) in covered:
            continue
        cells.append(DetectedCell(r, c, 1, 1, _union([f.bbox for f in texts if f.bbox is not None]), texts))

    edges = [x0 for x0, _ in column_boxes] + [column_boxes[-1][1]]
    return DetectedTable(
        page=page,
        bbox=_union([f.bbox for f in placed if f.bbox is not None]),
        rows=len(row_boxes),
        columns=len(column_boxes),
        cells=sorted(cells, key=lambda c: (c.row, c.column)),
        column_edges=edges,
        ruled=False,
        header_rows=header_rows,
        source="tatr",
    )
