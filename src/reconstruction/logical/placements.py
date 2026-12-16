"""Helpers that connect layout placements with text fragments."""

from collections import Counter

from src.udm.geometry import BoundingBox
from src.udm.physical import LayoutPlacement, TextFragment
from src.udm.styles import StyleRegistry

# When two placements overlap this much they describe the same element.
_DUPLICATE_IOU = 0.6
# A placement mostly inside a table belongs to the table.
_INSIDE_TABLE = 0.8


def _area(box: BoundingBox) -> float:
    return max(box.width, 0.0) * max(box.height, 0.0)


def _intersection(a: BoundingBox, b: BoundingBox) -> float:
    w = min(a.x1, b.x1) - max(a.x0, b.x0)
    h = min(a.y1, b.y1) - max(a.y0, b.y0)
    return w * h if w > 0 and h > 0 else 0.0


def iou(a: BoundingBox, b: BoundingBox) -> float:
    inter = _intersection(a, b)
    union = _area(a) + _area(b) - inter
    return inter / union if union > 0 else 0.0


_HEADINGS = {"title", "section_header"}
_PLAIN = {"text", "list_item"}


def clean_placements(
    placements: list[LayoutPlacement],
    *,
    min_confidence: float = 0.5,
) -> tuple[list[LayoutPlacement], dict[str, str]]:
    """Remove weak and duplicate placements.

    * below ``min_confidence`` -> dropped
    * a placement lying inside a table -> dropped (the table owns its text)
    * two placements covering the same area (the model hesitates between
      two kinds):

      - table vs text: the table is kept (if no table can be built from it,
        its text is kept anyway);
      - title/section header vs text/list item: the heading is kept and the
        other kind is returned as an *alternative*, so the builder can check
        the typography before trusting the heading;
      - otherwise the more confident placement wins.

    Returns (placements in page order, {placement id: alternative kind}).
    """

    candidates = sorted(
        (p for p in placements if p.confidence >= min_confidence),
        key=lambda p: p.confidence,
        reverse=True,
    )
    kept: list[LayoutPlacement] = []
    alternatives: dict[str, str] = {}

    for placement in candidates:
        area = _area(placement.bbox)
        absorbed = False
        for index, other in enumerate(kept):
            if iou(placement.bbox, other.bbox) >= _DUPLICATE_IOU:
                absorbed = True
                if placement.kind == "table" and other.kind == "text":
                    kept[index] = placement  # prefer the table
                elif placement.kind in _HEADINGS and other.kind in _PLAIN:
                    kept[index] = placement
                    alternatives[placement.id] = other.kind
                elif other.kind in _HEADINGS and placement.kind in _PLAIN:
                    alternatives.setdefault(other.id, placement.kind)
                break
            if other.kind == "table" and placement.kind != "table" and area > 0:
                if _intersection(placement.bbox, other.bbox) / area >= _INSIDE_TABLE:
                    absorbed = True
                    break
        if not absorbed:
            kept.append(placement)

    kept.sort(key=lambda p: (p.bbox.y0, p.bbox.x0))
    return kept, alternatives


def assign_to_placements(
    fragments: list[TextFragment],
    placements: list[LayoutPlacement],
    *,
    tolerance: float = 2.0,
) -> tuple[dict[str, list[TextFragment]], list[TextFragment]]:
    """Assign every fragment to the smallest placement containing its centre.

    Returns ({placement id: fragments}, fragments outside every placement).
    """

    assigned: dict[str, list[TextFragment]] = {p.id: [] for p in placements}
    outside: list[TextFragment] = []
    by_size = sorted(placements, key=lambda p: _area(p.bbox))

    for fragment in fragments:
        box = fragment.bbox
        if box is None:
            outside.append(fragment)
            continue
        target = next(
            (p for p in by_size if p.bbox.contains_point(box.center_x, box.center_y, tolerance)),
            None,
        )
        if target is None:
            outside.append(fragment)
        else:
            assigned[target.id].append(fragment)
    return assigned, outside


def absorb_run_in_headings(
    assigned: dict[str, list[TextFragment]],
    placements: list[LayoutPlacement],
    outside: list[TextFragment],
) -> list[TextFragment]:
    """Undo headings that are only the start of a line.

    Layout models sometimes mark a bold lead-in ("Important: ...") as a
    section header. If the rest of the same line belongs to text (another
    placement or no placement), the "heading" fragments are moved to that
    text. Returns the updated list of fragments outside placements.
    """

    kinds = {p.id: p.kind for p in placements}
    for placement in placements:
        if placement.kind not in ("section_header", "title"):
            continue
        heading = assigned[placement.id]
        if not heading or any(f.bbox is None for f in heading):
            continue
        right = max(f.bbox.x1 for f in heading if f.bbox is not None)
        top = min(f.bbox.y0 for f in heading if f.bbox is not None)
        bottom = max(f.bbox.y1 for f in heading if f.bbox is not None)

        def continues(fragment: TextFragment) -> bool:
            box = fragment.bbox
            return (
                box is not None
                and top - 1 <= box.center_y <= bottom + 1
                and 0 <= box.x0 - right <= 20
            )

        target: str | None = None
        for pid, fragments in assigned.items():
            if pid != placement.id and kinds[pid] not in ("section_header", "title") and any(map(continues, fragments)):
                target = pid
                break
        if target is not None:
            assigned[target].extend(heading)
            assigned[placement.id] = []
        elif any(map(continues, outside)):
            outside = outside + heading
            assigned[placement.id] = []
    return outside


def remove_watermarks(fragments: list[TextFragment], styles: StyleRegistry) -> list[TextFragment]:
    """Drop text that is almost certainly a watermark.

    * diagonal text (not a multiple of 90°), or
    * very light text that is far larger than the page's usual text.

    Text rotated by 90° (e.g. vertical table headers) is kept.
    """

    sizes: Counter[float] = Counter()
    for fragment in fragments:
        style = styles.text_styles.get(fragment.style_id or "")
        if style and style.font_size:
            sizes[round(style.font_size)] += len(fragment.text)
    usual = sizes.most_common(1)[0][0] if sizes else 10.0

    kept: list[TextFragment] = []
    for fragment in fragments:
        off_axis = abs(((fragment.rotation + 45) % 90) - 45)
        if off_axis > 5:
            continue
        style = styles.text_styles.get(fragment.style_id or "")
        if style and style.font_size and style.font_size >= 2.5 * usual and _is_light(style.color):
            continue
        kept.append(fragment)
    return kept


def _is_light(color: str | None) -> bool:
    if not color or len(color) != 7:
        return False
    r, g, b = (int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b >= 0.75
