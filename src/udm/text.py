"""Helpers that resolve text of logical elements from the physical layer."""

from collections.abc import Iterable

from .physical import TextFragment


def _touching(left: TextFragment, right: TextFragment) -> bool:
    """True when ``right`` continues ``left`` on the same line without a gap
    (e.g. a style change in the middle of a word)."""

    if left.bbox is None or right.bbox is None:
        return False

    same_line = abs(left.bbox.center_y - right.bbox.center_y) < (
        max(left.bbox.height, right.bbox.height) * 0.5
    )

    return same_line and -0.5 < right.bbox.x0 - left.bbox.x1 < 0.8


def join_fragments(fragments: Iterable[TextFragment]) -> str:
    """Join fragments into one string with normalised whitespace."""

    parts: list[str] = []
    previous: TextFragment | None = None

    for fragment in fragments:
        if (
            previous is not None
            and not previous.text.endswith(" ")
            and not fragment.text.startswith(" ")
            and not _touching(previous, fragment)
        ):
            parts.append(" ")

        parts.append(fragment.text)
        previous = fragment

    return " ".join("".join(parts).split())


def resolve_text(
    references: Iterable[str],
    fragments: dict[str, TextFragment],
) -> str:
    return join_fragments(
        fragments[reference] for reference in references if reference in fragments
    )
