"""Turn a flat sequence of blocks into nested sections."""

from src.udm.logical import LogicalDocument, Paragraph, Section


def nest_sections(logical: LogicalDocument, block_ids: list[str]) -> None:
    """Fill ``logical.content_ids`` with a section tree built from headings.

    A heading of level L closes every open section of level >= L and opens
    a new one. Content before the first heading stays at the top level.
    The title (level 0) becomes the root section.
    """

    stack: list[Section] = []
    counter = 0

    for block_id in block_ids:
        element = logical.elements[block_id]
        is_heading = isinstance(element, Paragraph) and element.kind in ("heading", "title")

        if is_heading:
            assert isinstance(element, Paragraph)
            level = element.heading_level if element.heading_level is not None else 1
            while stack and stack[-1].level >= level:
                stack.pop()

            counter += 1
            section = Section(id=f"logical.section_{counter}", level=level, heading_id=block_id)
            logical.add(section)

            if stack:
                stack[-1].content_ids.append(section.id)
            else:
                logical.content_ids.append(section.id)
            stack.append(section)

        elif stack:
            stack[-1].content_ids.append(block_id)

        else:
            logical.content_ids.append(block_id)
