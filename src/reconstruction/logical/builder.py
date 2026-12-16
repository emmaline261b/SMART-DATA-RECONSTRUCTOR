"""Heuristic builder of the logical UDM layer from the physical layer.

Pipeline (per document):

1. tables      – ruled tables from vector graphics, then borderless tables
2. lines       – remaining fragments grouped into lines
3. furniture   – repeated lines in the top/bottom margin and page numbers
4. order       – reading order per page (column-aware band/gutter cutting)
5. blocks      – lines grouped into paragraphs / list items
6. classify    – headings (+ levels), captions, lists, paragraphs
7. hierarchy   – sections nested by heading level

The builder only uses signals every engine can provide (text, boxes,
font size/weight/slant/colour and rules), so it works the same for every
physical engine.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from statistics import median

from src.udm.logical import (
    DocumentList,
    ListItem,
    LogicalDocument,
    PageDecoration,
    Paragraph,
    ParagraphKind,
    Table,
    TableCell,
)
from src.udm.physical import GraphicElement, PhysicalDocument, PhysicalPage
from src.udm.text import join_fragments

from .hierarchy import nest_sections
from .lines import Line, build_lines, list_marker
from .tables import DetectedTable, assign_fragments, detect_borderless_tables, detect_ruled_tables

_PAGE_NUMBER = re.compile(
    r"^\s*(?:page|p\.|strona|seite)?\s*[\divxlc]+\s*(?:(?:of|/|z|von)\s*\d+)?\s*$", re.I
)
_CAPTION = re.compile(r"^(?:table|figure|fig\.|chart|tabela|rysunek)\s*\d+[.:]?\s", re.I)
_NUMBERING = re.compile(r"^\s*(\d+(?:\.\d+)*)\.?\s+\S")
_SENTENCE_END = re.compile(r"[.!?;:][\"'”’)]*$")

type Item = Line | DetectedTable


@dataclass(slots=True)
class _Block:
    kind: str  # "text" | "table"
    lines: list[Line] = field(default_factory=list[Line])
    table: DetectedTable | None = None
    marker: str | None = None

    @property
    def text(self) -> str:
        return " ".join(line.text for line in self.lines)

    @property
    def first(self) -> Line:
        return self.lines[0]


class StructureBuilder:
    def __init__(self, physical: PhysicalDocument, *, margin_band: float = 0.09) -> None:
        self.physical = physical
        self.margin_band = margin_band
        self.logical = LogicalDocument()
        self._counter = 0

    # ========================================================

    def build(self) -> LogicalDocument:
        pages: list[tuple[PhysicalPage, list[Line], list[DetectedTable]]] = []

        for page in self.physical.pages:
            fragments = list(page.text_fragments)
            tables = detect_ruled_tables(page.page_number, page.graphic_elements)
            for table in tables:
                fragments = assign_fragments(table, fragments)
            tables = [t for t in tables if any(cell.fragments for cell in t.cells)]

            lines = build_lines(page, fragments, self.physical.styles)
            borderless, lines = detect_borderless_tables(page.page_number, lines, page.geometry.width)
            tables.extend(borderless)

            used: set[str] = set()
            for table in tables:
                used |= table.used_graphic_ids
            self._mark_underlines(lines, [g for g in page.graphic_elements if g.id not in used])
            pages.append((page, lines, tables))

        body_pages = self._extract_furniture(pages)

        ordered: list[Item] = []
        for page, lines, tables in body_pages:
            ordered.extend(self._reading_order([*lines, *tables]))
        ordered = self._merge_continued_tables(ordered)

        body_lines = [item for item in ordered if isinstance(item, Line)]
        self._body_size, self._body_color = self._body_style(body_lines)
        self._gap_threshold = self._paragraph_gap(body_lines)

        blocks = self._group(ordered)
        block_ids = self._emit(blocks)
        nest_sections(self.logical, block_ids)
        return self.logical

    def _id(self, prefix: str) -> str:
        self._counter += 1
        return f"logical.{prefix}_{self._counter}"

    # ========================================================
    # UNDERLINES
    # ========================================================

    @staticmethod
    def _mark_underlines(lines: list[Line], graphics: list[GraphicElement]) -> None:
        rules = [g.bbox for g in graphics if g.kind != "image" and g.bbox.height <= 2.0]
        for line in lines:
            for rule in rules:
                if (
                    line.y1 - 3 <= rule.center_y <= line.y1 + 3
                    and rule.x0 <= line.x0 + 2
                    and rule.x1 >= line.x1 - 2
                    and rule.width <= line.width * 1.3 + 4
                ):
                    line.underline = True
                    break

    # ========================================================
    # PAGE FURNITURE
    # ========================================================

    def _extract_furniture(
        self, pages: list[tuple[PhysicalPage, list[Line], list[DetectedTable]]]
    ) -> list[tuple[PhysicalPage, list[Line], list[DetectedTable]]]:

        def band(page: PhysicalPage, line: Line) -> str | None:
            height = page.geometry.height
            if line.y1 <= height * self.margin_band:
                return "top"
            if line.y0 >= height * (1 - self.margin_band):
                return "bottom"
            return None

        def key(text: str) -> str:
            return re.sub(r"\d+", "#", text.lower()).strip()

        occurrences: Counter[tuple[str, str]] = Counter()
        for page, lines, _ in pages:
            seen: set[tuple[str, str]] = set()
            for line in lines:
                position = band(page, line)
                if position:
                    seen.add((position, key(line.text)))
            occurrences.update(seen)

        repeat_threshold = 2 if len(pages) <= 3 else max(2, round(len(pages) * 0.4))
        result: list[tuple[PhysicalPage, list[Line], list[DetectedTable]]] = []

        for page, lines, tables in pages:
            body: list[Line] = []
            for line in lines:
                position = band(page, line)
                is_number = bool(_PAGE_NUMBER.match(line.text))
                repeated = position is not None and occurrences[(position, key(line.text))] >= repeat_threshold
                if position and (repeated or is_number) and len(pages) > 1 or (position and is_number):
                    kind = "page_number" if is_number else ("page_header" if position == "top" else "page_footer")
                    decoration = PageDecoration(self._id("decoration"), kind, line.fragment_ids, page.page_number)  # type: ignore[arg-type]
                    self.logical.page_decoration_ids.append(self.logical.add(decoration))
                else:
                    body.append(line)
            result.append((page, body, tables))
        return result

    # ========================================================
    # READING ORDER
    # ========================================================

    def _reading_order(self, items: list[Item]) -> list[Item]:
        """Order items top-to-bottom, reading multi-column regions column by
        column. Items are cut into horizontal bands; consecutive bands that
        share a vertical gutter form a column region."""

        if len(items) <= 1:
            return list(items)

        items = sorted(items, key=lambda i: (i.y0, i.x0))
        bands: list[list[Item]] = []
        bottom = float("-inf")
        for item in items:
            if bands and item.y0 < bottom - 1.0:
                bands[-1].append(item)
                bottom = max(bottom, item.y1)
            else:
                bands.append([item])
                bottom = item.y1

        def gutter(band_items: list[Item]) -> tuple[float, float] | None:
            """Widest empty vertical strip (>= 8 pt) with items on both sides."""
            spans = sorted((i.x0, i.x1) for i in band_items)
            best: tuple[float, float] | None = None
            reach = spans[0][1]
            for x0, x1 in spans[1:]:
                if x0 - reach >= 8 and (best is None or x0 - reach > best[1] - best[0]):
                    best = (reach, x0)
                reach = max(reach, x1)
            return best

        ordered: list[Item] = []
        region: list[Item] = []
        region_gutter: tuple[float, float] | None = None

        def flush_region() -> None:
            nonlocal region, region_gutter
            if region_gutter is None:
                ordered.extend(sorted(region, key=lambda i: (i.y0, i.x0)))
            else:
                middle = (region_gutter[0] + region_gutter[1]) / 2
                left = [i for i in region if (i.x0 + i.x1) / 2 <= middle]
                right = [i for i in region if (i.x0 + i.x1) / 2 > middle]
                ordered.extend(self._reading_order(left))
                ordered.extend(self._reading_order(right))
            region, region_gutter = [], None

        for band_items in bands:
            g = gutter(band_items) if len(band_items) > 1 else None
            if region_gutter is not None:
                lo, hi = region_gutter
                if g is not None and max(lo, g[0]) < min(hi, g[1]):
                    region_gutter = (max(lo, g[0]), min(hi, g[1]))
                    region.extend(band_items)
                    continue
                if g is None and all(i.x1 <= hi + 1 or i.x0 >= lo - 1 for i in band_items):
                    region.extend(band_items)  # only one column has content here
                    continue
                flush_region()
            if g is not None:
                flush_region()
                region_gutter = g
            region.extend(band_items)
            if g is None:
                flush_region()
        flush_region()
        return ordered

    # ========================================================
    # TABLES ACROSS PAGES
    # ========================================================

    @staticmethod
    def _merge_continued_tables(items: list[Item]) -> list[Item]:
        result: list[Item] = []
        for item in items:
            previous = result[-1] if result else None
            if (
                isinstance(item, DetectedTable)
                and isinstance(previous, DetectedTable)
                and item.page == previous.page + 1
                and item.columns == previous.columns
                and all(abs(a - b) <= 3 for a, b in zip(item.column_edges, previous.column_edges))
            ):
                first_row = [c for c in item.cells if c.row == 0]
                header = [c for c in previous.cells if c.row == 0]
                repeated = [join_fragments(c.fragments) for c in first_row] == [join_fragments(c.fragments) for c in header]
                offset = previous.rows - (1 if repeated else 0)
                for cell in item.cells:
                    if repeated and cell.row == 0:
                        continue
                    cell.row += offset
                    previous.cells.append(cell)
                previous.rows += item.rows - (1 if repeated else 0)
                previous.pages.append(item.page)
                previous.page = item.page
                continue
            result.append(item)
        return result

    # ========================================================
    # STATISTICS
    # ========================================================

    @staticmethod
    def _body_style(lines: list[Line]) -> tuple[float, str | None]:
        sizes: Counter[float] = Counter()
        colors: Counter[str | None] = Counter()
        for line in lines:
            sizes[round(line.size * 2) / 2] += len(line.text)
            colors[line.color] += len(line.text)
        if not sizes:
            return 10.0, None
        return sizes.most_common(1)[0][0], colors.most_common(1)[0][0]

    def _paragraph_gap(self, lines: list[Line]) -> dict[float, float]:
        gaps: dict[float, list[float]] = {}
        for a, b in zip(lines, lines[1:]):
            if a.page == b.page and abs(a.size - b.size) < 0.3 and abs(a.x0 - b.x0) < 3:
                gap = b.y0 - a.y1
                if -2 <= gap <= 3 * a.size:
                    gaps.setdefault(round(a.size * 2) / 2, []).append(gap)
        thresholds: dict[float, float] = {}
        for size, values in gaps.items():
            values.sort()
            low = values[: max(1, len(values) // 3)]
            thresholds[size] = median(low) + max(2.0, 0.3 * size)
        return thresholds

    def _gap_limit(self, line: Line) -> float:
        size = round(line.size * 2) / 2
        return self._gap_threshold.get(size, 0.25 * line.size + 2.5)

    # ========================================================
    # BLOCKS
    # ========================================================

    @staticmethod
    def _same_style(a: Line, b: Line) -> bool:
        return (
            abs(a.size - b.size) <= 0.5
            and a.bold == b.bold
            and a.italic == b.italic
            and a.caps == b.caps
            and a.color == b.color
        )

    def _group(self, items: list[Item]) -> list[_Block]:
        blocks: list[_Block] = []
        current: _Block | None = None

        for item in items:
            if isinstance(item, DetectedTable):
                current = None
                blocks.append(_Block("table", table=item))
                continue

            line = item
            marker = list_marker(line.text)

            if current is not None:
                last = current.lines[-1]
                jumped = line.page != last.page or line.y0 < last.y0 - 1
                gap = line.y0 - last.y1

                if marker is not None:
                    start_new = True
                elif jumped:
                    # Column or page break: continue only an unfinished sentence.
                    start_new = not (
                        self._same_style(last, line)
                        and not _SENTENCE_END.search(last.text)
                        and not self._looks_like_heading_line(last)
                    )
                elif current.marker is not None:
                    # Continuation of a list item: indented to the text, small gap.
                    start_new = gap > self._gap_limit(last) or line.x0 < current.first.x0 - 2 or not self._same_style(last, line)
                else:
                    start_new = (
                        gap > self._gap_limit(last)
                        or not self._same_style(last, line)
                        or last.underline != line.underline
                    )

                if not start_new:
                    current.lines.append(line)
                    continue

            current = _Block("text", [line], marker=marker)
            blocks.append(current)

        return blocks

    def _looks_like_heading_line(self, line: Line) -> bool:
        return line.size >= self._body_size + 1 or (line.bold and len(line.text) < 120)

    # ========================================================
    # CLASSIFICATION
    # ========================================================

    def _heading_candidate(self, block: _Block, following: _Block | None) -> bool:
        if block.kind != "text" or (block.marker is not None and not _NUMBERING.match(block.text)):
            return False
        text = block.text.strip()
        if len(block.lines) > 3 or len(text) > 160 or len(text) < 2:
            return False
        if re.search(r"[.!?:;,][\"'”’)]*$", text):
            return False
        if _CAPTION.match(text):
            return False
        if following is None:
            return False  # a heading is followed by content

        first = block.first
        size = first.size
        bigger = size >= self._body_size + 1.0
        same_or_bigger = size >= self._body_size - 0.6
        coloured = first.color not in (None, self._body_color, "#000000") and first.color != self._body_color
        emphasised = first.bold or first.caps or first.underline or coloured or first.italic

        if bigger:
            return True
        if same_or_bigger and emphasised:
            # Short, standalone, emphasised line followed by different text.
            if first.italic and not (first.bold or first.caps or first.underline or coloured):
                return len(block.lines) == 1 and following.kind == "text" and not following.first.italic
            return True
        return False

    def _style_key(self, block: _Block) -> tuple[float, bool, bool, bool, bool, bool, int]:
        line = block.first
        coloured = line.color not in (None, self._body_color, "#000000")
        numbering = _NUMBERING.match(block.text)
        depth = numbering.group(1).count(".") + 1 if numbering else 0
        return (round(line.size * 2) / 2, line.bold, line.caps, coloured, line.underline, line.italic, depth)

    @staticmethod
    def _prominence(key: tuple[float, bool, bool, bool, bool, bool, int]) -> tuple[float, int]:
        size, bold, caps, coloured, underline, italic, depth = key
        score = size * 10 + bold * 4 + caps * 3 + coloured * 2 + underline * 1 - italic * 1
        return (score, -depth)

    def _emit(self, blocks: list[_Block]) -> list[str]:
        headings = {
            index
            for index, block in enumerate(blocks)
            if self._heading_candidate(block, blocks[index + 1] if index + 1 < len(blocks) else None)
        }

        # Title: the most prominent heading on page 1 if it is clearly larger.
        title_index: int | None = None
        first_page = [i for i in headings if blocks[i].first.page == blocks[0].first.page] if blocks else []
        if first_page:
            candidate = max(first_page, key=lambda i: blocks[i].first.size)
            others = [blocks[i].first.size for i in headings if i != candidate]
            if blocks[candidate].first.size >= self._body_size * 1.5 and all(
                blocks[candidate].first.size > s + 1 for s in others
            ):
                title_index = candidate

        keys = sorted(
            {self._style_key(blocks[i]) for i in headings if i != title_index},
            key=self._prominence,
            reverse=True,
        )
        levels = {key: rank + 1 for rank, key in enumerate(keys)}

        block_ids: list[str] = []
        pending_list: DocumentList | None = None
        list_x: list[float] = []

        def close_list() -> None:
            nonlocal pending_list, list_x
            if pending_list is not None and pending_list.items:
                block_ids.append(self.logical.add(pending_list))
            pending_list, list_x = None, []

        for index, block in enumerate(blocks):
            if block.kind == "table":
                close_list()
                assert block.table is not None
                block_ids.append(self.logical.add(self._table(block.table)))
                continue

            refs = [fid for line in block.lines for fid in line.fragment_ids]
            page = block.first.page

            if index == title_index or index in headings:
                close_list()
                is_title = index == title_index
                paragraph = Paragraph(
                    self._id("heading"),
                    "title" if is_title else "heading",
                    refs,
                    heading_level=0 if is_title else levels[self._style_key(block)],
                    page_number=page,
                )
                block_ids.append(self.logical.add(paragraph))
                continue

            if block.marker is not None:
                if pending_list is None:
                    ordered = block.marker.rstrip(".)").lstrip("(").isalnum()
                    pending_list = DocumentList(self._id("list"), "ordered" if ordered else "unordered")
                x = block.first.x0
                level = next((n for n, known in enumerate(list_x) if abs(known - x) <= 6), None)
                if level is None:
                    list_x.append(x)
                    list_x.sort()
                    level = list_x.index(x)
                pending_list.items.append(ListItem(self._id("item"), refs, marker=block.marker, level=level))
                continue

            close_list()
            kind: ParagraphKind = "caption" if _CAPTION.match(block.text) else "paragraph"
            block_ids.append(self.logical.add(Paragraph(self._id("paragraph"), kind, refs, page_number=page)))

        close_list()
        return block_ids

    def _table(self, detected: DetectedTable) -> Table:
        table = Table(
            self._id("table"),
            row_count=detected.rows,
            column_count=detected.columns,
            page_numbers=sorted(set(detected.pages or [detected.page])),
        )
        for cell in detected.cells:
            table.cells.append(
                TableCell(
                    self._id("cell"),
                    cell.row,
                    cell.column,
                    cell.row_span,
                    cell.column_span,
                    [f.id for f in cell.fragments],
                )
            )
        styles = self.physical.styles.text_styles
        first_row = [c for c in detected.cells if c.row == 0 and c.fragments]
        if first_row and all(
            all(styles.get(f.style_id or "") and styles[f.style_id or ""].bold for f in c.fragments) for c in first_row
        ):
            table.header_rows = [0]
        return table


def build_logical(physical: PhysicalDocument) -> LogicalDocument:
    return StructureBuilder(physical).build()
