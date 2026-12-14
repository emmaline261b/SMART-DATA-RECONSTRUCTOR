from math import isfinite
from typing import Literal

from src.udm.geometry import (
    BoundingBox,
    PageGeometry,
    Point,
)

type PageRotation = Literal[0, 90, 180, 270]


def normalize_rotation(rotation: int) -> PageRotation:
    """Normalize a PDF page rotation."""

    normalized = rotation % 360

    if normalized == 0:
        return 0

    if normalized == 90:
        return 90

    if normalized == 180:
        return 180

    if normalized == 270:
        return 270

    raise ValueError(f"Unsupported page rotation: {rotation}")


def make_bbox(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
) -> BoundingBox:
    """Create an ordered bounding box."""

    if not all(isfinite(value) for value in (x0, y0, x1, y1)):
        raise ValueError("Bounding box contains non-finite coordinates.")

    return BoundingBox(
        x0=min(x0, x1),
        y0=min(y0, y1),
        x1=max(x0, x1),
        y1=max(y0, y1),
    )


def make_page_geometry(
    crop_box: BoundingBox,
    rotation: PageRotation,
) -> PageGeometry:
    """Return displayed page dimensions."""

    width = crop_box.width
    height = crop_box.height

    if width <= 0 or height <= 0:
        raise ValueError("Invalid page dimensions.")

    if rotation in (90, 270):
        width, height = height, width

    return PageGeometry(
        width=width,
        height=height,
        rotation=rotation,
    )


def pdf_point_to_udm(
    x: float,
    y: float,
    crop_box: BoundingBox,
    rotation: PageRotation,
) -> Point:
    """Convert native PDF coordinates to displayed UDM coordinates."""

    local_x = x - crop_box.x0
    local_y = y - crop_box.y0

    width = crop_box.width
    height = crop_box.height

    match rotation:

        case 0:
            return Point(
                x=local_x,
                y=height - local_y,
            )

        case 90:
            return Point(
                x=local_y,
                y=local_x,
            )

        case 180:
            return Point(
                x=width - local_x,
                y=local_y,
            )

        case 270:
            return Point(
                x=height - local_y,
                y=width - local_x,
            )


def pdf_bbox_to_udm(
    bbox: BoundingBox,
    crop_box: BoundingBox,
    rotation: PageRotation,
) -> BoundingBox:
    """Transform all four corners of a native PDF bounding box."""

    corners = (
        (bbox.x0, bbox.y0),
        (bbox.x0, bbox.y1),
        (bbox.x1, bbox.y0),
        (bbox.x1, bbox.y1),
    )

    points = tuple(
        pdf_point_to_udm(
            x,
            y,
            crop_box,
            rotation,
        )
        for x, y in corners
    )

    return make_bbox(
        x0=min(point.x for point in points),
        y0=min(point.y for point in points),
        x1=max(point.x for point in points),
        y1=max(point.y for point in points),
    )


def union_bboxes(
    boxes: tuple[BoundingBox, ...],
) -> BoundingBox:
    """Return the smallest rectangle containing all supplied boxes."""

    if not boxes:
        raise ValueError("Cannot combine an empty collection of bounding boxes.")

    return make_bbox(
        x0=min(box.x0 for box in boxes),
        y0=min(box.y0 for box in boxes),
        x1=max(box.x1 for box in boxes),
        y1=max(box.y1 for box in boxes),
    )
