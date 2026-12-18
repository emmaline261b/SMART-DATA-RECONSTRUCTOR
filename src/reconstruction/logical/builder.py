"""Builder of the logical UDM layer from the physical layer.

Pipeline (per document):

0. watermarks  – diagonal or very light, oversized text is dropped
1. placements  – if a layout model located elements on the page (see
                 ``src.reconstruction.layout``), text inside each placement
                 is handled according to its kind: page header/footer,
                 table, section header, title, list item, footnote,
                 caption, table of contents, text
2. tables      – (text outside placements) ruled tables from vector
                 graphics, then borderless tables
3. lines       – remaining fragments grouped into lines
4. furniture   – repeated lines in the top/bottom margin and page numbers
5. order       – reading order per page (column-aware band/gutter cutting)
6. blocks      – lines grouped into paragraphs / list items
7. classify    – headings (+ levels), captions, lists, paragraphs
8. hierarchy   – sections nested by heading level

Without placements the builder is purely heuristic (steps 0, 2-8). With
placements the model decides *what* an element is; typography still
decides heading levels, and reading order, sections and tables spanning
pages are always computed here (the model sees one page at a time).
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from statistics import median
from typing import TYPE_CHECKING

from src.udm.logical import (
    DocumentList,
    ListItem,
    LogicalDocument,
    Note,
    PageDecoration,
    Paragraph,
    ParagraphKind,
    Table,
    TableCell,
    TableOfContents,
    TableOfContentsEntry,
)
from src.udm.geometry import BoundingBox
from src.udm.physical import GraphicElement, LayoutPlacement, PhysicalDocument, PhysicalPage, TextFragment
from src.udm.text import join_fragments

if TYPE_CHECKING:
    from src.reconstruction.tables.structure import TableStructure

from .context import attach_table_context
from .hierarchy import nest_sections
from .lines import Line, build_lines, list_marker
from .placements import absorb_run_in_headings, assign_to_placements, clean_placements, remove_watermarks
from .tables import (
    DetectedTable,
    assign_fragments,
    detect_borderless_tables,
    detect_ruled_tables,
    style_header_rows,
    table_in_placement,
)

_PAGE_NUMBER = re.compile(
    r"^\s*(?:page|p\.|strona|seite)?\s*[\divxlc]+\s*(?:(?:of|/|z|von)\s*\d+)?\s*$", re.I
)
_CAPTION = re.compile(r"^(?:table|figure|fig\.|chart|tabela|rysunek)\s*\d+[.:]?\s", re.I)
_NUMBERING = re.compile(r"^\s*(\d+(?:\.\d+)*)\.?\s+\S")
_SENTENCE_END = re.compile(r"[.!?;:][\"'”’)]*$")
_TOC_PAGE = re.compile(r"(?:\.{2,}|\s)\s*([0-9ivxlc]+)\s*$", re.I)

# Placement kinds whose text is read as ordinary paragraphs.
_TEXT_KINDS = {"text", "key_value_region", "form", "code", "formula", "checkbox", "other"}
# Placement kinds that become exactly one block.
_SINGLE_BLOCK_KINDS = {"title", "section_header", "list_item", "footnote", "caption", "document_index"}


@dataclass(slots=True)
class _Placed:
    """Text inside one layout placement, kept together in reading order."""

    kind: str
    placement: LayoutPlacement
    lines: list[Line]
    alternative: str | None = None  # second kind the model hesitated about

    @property
    def page(self) -> int:
        return self.lines[0].page

    @property
    def x0(self) -> float:
        return min(line.x0 for line in self.lines)

    @property
    def y0(self) -> float:
        return min(line.y0 for line in self.lines)

    @property
    def x1(self) -> float:
        return max(line.x1 for line in self.lines)

    @property
    def y1(self) -> float:
        return max(line.y1 for line in self.lines)


type Item = Line | DetectedTable | _Placed


@dataclass(slots=True)
class _Block:
    kind: str  # "text" | "table"
    lines: list[Line] = field(default_factory=list[Line])
    table: DetectedTable | None = None
    marker: str | None = None
    # Kind decided by a layout model (None = decide heuristically).
    forced: str | None = None
    placement_id: str | None = None
    alternative: str | None = None

    @property
    def text(self) -> str:
        return " ".join(line.text for line in self.lines)

    @property
    def first(self) -> Line:
        return self.lines[0]


class StructureBuilder:
    def __init__(
        self,
        physical: PhysicalDocument,
        *,
        margin_band: float = 0.09,
        use_placements: bool = True,
        min_placement_confidence: float = 0.5,
        table_structures: "dict[int, list[TableStructure]] | None" = None,
        style_headers: bool = False,
        prefer_rules: bool = False,
    ) -> None:
        self.physical = physical
        self.prefer_rules = prefer_rules  # a full grid of drawn lines beats the table-structure model
        self.table_structures = table_structures
        self.style_headers = style_headers
        self.margin_band = margin_band
        self.use_placements = use_placements
        self.min_placement_confidence = min_placement_confidence
        self.logical = LogicalDocument()
        self._counter = 0

    # ========================================================

    def build(self) -> LogicalDocument:
        pages: list[tuple[PhysicalPage, list[Line], list[DetectedTable]]] = []
        placed_by_page: dict[int, list[_Placed]] = {}
        styles = self.physical.styles

        for page in self.physical.pages:
            fragments = remove_watermarks(list(page.text_fragments), styles)
            tables: list[DetectedTable] = []
            placed: list[_Placed] = []

            placements, alternatives = (
                clean_placements(page.layout_placements, min_confidence=self.min_placement_confidence)
                if self.use_placements else ([], {})
            )
            if placements:
                assigned, fragments = assign_to_placements(fragments, placements)
                fragments = absorb_run_in_headings(assigned, placements, fragments)
                for placement in placements:
                    item = self._from_placement(page, placement, assigned[placement.id])
                    if isinstance(item, DetectedTable):
                        tables.append(item)
                    elif item is not None:
                        item.alternative = alternatives.get(placement.id)
                        placed.append(item)

            ruled = detect_ruled_tables(page.page_number, page.graphic_elements)
            for table in ruled:
                if any(_inside(table.bbox, t.bbox) for t in tables):
                    continue
                fragments = assign_fragments(table, fragments)
                if any(cell.fragments for cell in table.cells):
                    tables.append(table)

            lines = build_lines(page, fragments, styles)
            borderless, lines = detect_borderless_tables(page.page_number, lines, page.geometry.width)
            tables.extend(borderless)

            used: set[str] = set()
            for table in tables:
                used |= table.used_graphic_ids
            free_graphics = [g for g in page.graphic_elements if g.id not in used]
            self._mark_underlines(lines + [l for p in placed for l in p.lines], free_graphics)
            pages.append((page, lines, tables))
            placed_by_page[page.page_number] = placed

        body_pages = self._extract_furniture(pages)

        ordered: list[Item] = []
        for page, lines, tables in body_pages:
            ordered.extend(self._reading_order([*lines, *tables, *placed_by_page.get(page.page_number, [])]))
        ordered = self._merge_continued_tables(ordered)

        body_lines = [item for item in ordered if isinstance(item, Line)] + [
            line for item in ordered if isinstance(item, _Placed) and item.kind in _TEXT_KINDS for line in item.lines
        ]
        body_lines.sort(key=lambda l: (l.page, l.y0, l.x0))
        self._body_size, self._body_color = self._body_style(body_lines)
        self._gap_threshold = self._paragraph_gap(body_lines)

        blocks = self._group(ordered)
        block_ids = self._emit(blocks)
        nest_sections(self.logical, block_ids)
        attach_table_context(self.logical, self.physical.fragment_index())
        return self.logical

    def _id(self, prefix: str) -> str:
        self._counter += 1
        return f"logical.{prefix}_{self._counter}"

    # ========================================================
    # PLACEMENTS
    # ========================================================

    def _from_placement(
        self,
        page: PhysicalPage,
        placement: LayoutPlacement,
        fragments: list[TextFragment],
    ) -> "_Placed | DetectedTable | None":
        """Turn the text inside one placement into a table, a page
        decoration (stored immediately) or a ``_Placed`` block."""

        if not fragments:
            return None
        styles = self.physical.styles

        if placement.kind in ("page_header", "page_footer"):
            lines = sorted(build_lines(page, fragments, styles), key=lambda l: (l.y0, l.x0))
            text = " ".join(line.text for line in lines)
            kind = "page_number" if _PAGE_NUMBER.match(text) else placement.kind
            decoration = PageDecoration(
                self._id("decoration"),
                "page_number" if kind == "page_number" else ("page_header" if kind == "page_header" else "page_footer"),
                [fid for line in lines for fid in line.fragment_ids],
                page.page_number,
                placement.id,
            )
            self.logical.page_decoration_ids.append(self.logical.add(decoration))
            return None

        if placement.kind == "picture":
            return None  # labels inside charts and logos are not body text

        if placement.kind == "table":
            pieces = build_lines(page, fragments, styles, split_gap=0.8)
            table = table_in_placement(page.page_number, placement.bbox, pieces, page.graphic_elements)
            structure = self._structure_for(page.page_number, placement.bbox)
            if structure is not None and not (self.prefer_rules and table is not None and table.ruled):
                from src.reconstruction.tables.grid import table_from_structure

                modelled = table_from_structure(page.page_number, structure, fragments)
                if modelled is not None:
                    modelled.placement_id = placement.id
                    return modelled
            if table is not None:
                table.placement_id = placement.id
                return table
            kind = "text"  # no usable structure: keep the text
        else:
            kind = placement.kind

        # In a table of contents the title and its page number are far apart
        # on one row: keep the whole row as one line.
        split_gap = 1000.0 if kind == "document_index" else 1.5
        lines = build_lines(page, fragments, styles, split_gap=split_gap)
        if not lines:
            return None

        if kind in _TEXT_KINDS:
            # A borderless table (e.g. key-value pairs) can sit inside one
            # "text" placement: use the table if it holds most of the text.
            tables, rest = detect_borderless_tables(page.page_number, lines, page.geometry.width)
            if len(tables) == 1 and len(rest) <= 0.2 * len(lines):
                tables[0].placement_id = placement.id
                return tables[0]

        lines.sort(key=lambda l: (round(l.y0), l.x0))
        return _Placed(kind, placement, lines)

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

            if isinstance(item, _Placed):
                for index, block in enumerate(self._placed_blocks(item)):
                    previous = blocks[-1] if blocks else None
                    if (
                        index == 0
                        and block.forced == "text"
                        and previous is not None
                        and previous.kind == "text"
                        and previous.forced in (None, "text")
                        and previous.marker is None
                        and self._continues(previous.lines[-1], block.first)
                    ):
                        previous.lines.extend(block.lines)  # paragraph across a page/column break
                        continue
                    blocks.append(block)
                current = blocks[-1] if blocks and blocks[-1].forced == "text" else None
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

    def _placed_blocks(self, item: _Placed) -> list[_Block]:
        placement_id = item.placement.id
        if item.kind in _SINGLE_BLOCK_KINDS:
            marker = list_marker(item.lines[0].text) if item.kind == "list_item" else None
            if item.kind == "list_item" and marker is None:
                marker = ""  # bullet drawn as a picture: still a list item
            return [_Block("text", list(item.lines), marker=marker, forced=item.kind, placement_id=placement_id,
                           alternative=item.alternative)]

        # Text-like placements may hold several paragraphs or list items.
        blocks = self._group(list(item.lines))
        for block in blocks:
            block.forced = "list_item" if block.marker is not None else "text"
            block.placement_id = placement_id
        return blocks

    def _continues(self, last: Line, line: Line) -> bool:
        """``line`` continues the paragraph ending with ``last`` across a
        page or column break."""

        jumped = line.page != last.page or line.y0 < last.y0 - 1
        return (
            jumped
            and self._same_style(last, line)
            and not _SENTENCE_END.search(last.text)
            and list_marker(line.text) is None
        )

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
        """Style of a heading, used to rank heading levels.

        Upper case only counts for headings the heuristics found (there it
        is often the only signal); for headings from the layout model it is
        a property of the text, not of the style. An unnumbered heading
        ranks like a first-level numbered one ("Contents" vs "1. Intro").
        """

        line = block.first
        coloured = line.color not in (None, self._body_color, "#000000")
        numbering = _NUMBERING.match(block.text)
        depth = numbering.group(1).count(".") + 1 if numbering else 1
        caps = line.caps and block.forced is None
        return (round(line.size * 2) / 2, line.bold, caps, coloured, line.underline, line.italic, depth)

    @staticmethod
    def _prominence(key: tuple[float, bool, bool, bool, bool, bool, int]) -> tuple[float, int]:
        size, bold, caps, coloured, underline, italic, depth = key
        score = size * 10 + bold * 4 + caps * 3 + coloured * 2 + underline * 1 - italic * 1
        return (score, -depth)

    def _resolve_uncertain_headings(self, blocks: list[_Block]) -> None:
        """Check headings proposed by the model.

        * A heading ending like a sentence ("." or "!", possibly followed by
          a closing quote) is a sentence set in large type, e.g. a pull
          quote: it becomes a paragraph. "?" is allowed: question headings
          are common ("What are the charges?").
        * A heading the model was unsure about (it also saw text or a list
          item there) is kept only if its typography looks like a heading.
        """

        for block in blocks:
            if block.forced not in ("title", "section_header"):
                continue
            text = block.text.strip()
            if re.search(r"[.!][\"'”’)]*$", text) and not _NUMBERING.match(text):
                block.forced = "text"  # numbered headings ("4. Charges.") are kept
                continue
            if block.alternative is None:
                continue
            first = block.first
            text = block.text.strip()
            coloured = first.color not in (None, self._body_color, "#000000")
            looks_like_heading = (
                len(block.lines) <= 2
                and not re.search(r"[.!?:;,][\"'”’)]*$", text)
                and (first.size >= self._body_size + 1.0 or first.bold or first.caps or coloured)
            )
            if not looks_like_heading:
                block.forced = block.alternative
                if block.forced == "list_item" and block.marker is None:
                    block.marker = list_marker(text) or ""

    def _emit(self, blocks: list[_Block]) -> list[str]:
        self._resolve_uncertain_headings(blocks)
        headings = {
            index
            for index, block in enumerate(blocks)
            if block.forced in ("title", "section_header")
            or (
                block.forced is None
                and self._heading_candidate(block, blocks[index + 1] if index + 1 < len(blocks) else None)
            )
        }

        # Title: the first placement the model calls a title; otherwise the
        # most prominent heading on page 1 if it is clearly larger.
        title_index: int | None = next((i for i, b in enumerate(blocks) if b.forced == "title"), None)
        first_page = (
            [i for i in headings if blocks[i].kind == "text" and blocks[i].first.page == blocks[0].first.page]
            if blocks and title_index is None and blocks[0].kind == "text" else []
        )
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
                    placement_id=block.placement_id,
                )
                block_ids.append(self.logical.add(paragraph))
                continue

            if block.forced == "footnote":
                note = Note(self._id("note"), "footnote", refs, placement_id=block.placement_id)
                self.logical.note_ids.append(self.logical.add(note))
                continue

            if block.forced == "document_index":
                close_list()
                block_ids.append(self.logical.add(self._table_of_contents(block)))
                continue

            if block.forced == "caption":
                close_list()
                block_ids.append(self.logical.add(
                    Paragraph(self._id("caption"), "caption", refs, page_number=page, placement_id=block.placement_id)
                ))
                continue

            if block.marker is not None:
                if pending_list is None:
                    ordered = bool(block.marker) and block.marker.rstrip(".)").lstrip("(").isalnum()
                    pending_list = DocumentList(self._id("list"), "ordered" if ordered else "unordered")
                x = block.first.x0
                level = next((n for n, known in enumerate(list_x) if abs(known - x) <= 6), None)
                if level is None:
                    list_x.append(x)
                    list_x.sort()
                    level = list_x.index(x)
                pending_list.items.append(
                    ListItem(self._id("item"), refs, marker=block.marker or None, level=level,
                             placement_id=block.placement_id)
                )
                continue

            close_list()
            kind: ParagraphKind = "caption" if _CAPTION.match(block.text) else "paragraph"
            block_ids.append(self.logical.add(
                Paragraph(self._id("paragraph"), kind, refs, page_number=page, placement_id=block.placement_id)
            ))

        close_list()
        return block_ids

    def _table_of_contents(self, block: _Block) -> TableOfContents:
        """Entries of a table of contents.

        When most lines end with a page number, a line without one is the
        first part of a wrapped title and continues into the next line.
        When few lines carry page numbers (e.g. a TOC of links), every line
        is an entry.
        """

        toc = TableOfContents(self._id("toc"), page_number=block.first.page, placement_id=block.placement_id)
        lines = sorted(block.lines, key=lambda l: (round(l.y0), l.x0))
        numbered = sum(1 for line in lines if _TOC_PAGE.search(line.text))
        wraps = numbered >= 0.5 * len(lines)

        pending: list[str] = []
        for index, line in enumerate(lines):
            pending.extend(line.fragment_ids)
            match = _TOC_PAGE.search(line.text)
            following = lines[index + 1] if index + 1 < len(lines) else None
            # A line without a page number styled differently from the next
            # one (e.g. the "Contents" title) does not wrap into it.
            standalone = following is not None and not self._same_style(line, following)
            if match or not wraps or standalone:
                toc.entries.append(TableOfContentsEntry(self._id("toc_entry"), pending, match.group(1) if match else None))
                pending = []
        if pending:
            toc.entries.append(TableOfContentsEntry(self._id("toc_entry"), pending, None))
        return toc

    def _style_headers(self, table: DetectedTable) -> DetectedTable:
        """With ``style_headers``, typography decides the header rows when it can
        (every table: in placements and found by the heuristics)."""

        if self.style_headers:
            rows = style_header_rows(table, self.physical.styles.text_styles)
            if rows is not None:
                table.header_rows = rows
        return table

    def _structure_for(self, page_number: int, area: BoundingBox) -> "TableStructure | None":
        """The model output stored for this table placement (matched by overlap)."""

        best: "TableStructure | None" = None
        best_iou = 0.7
        for structure in (self.table_structures or {}).get(page_number, []):
            a = structure.area
            w = min(a.x1, area.x1) - max(a.x0, area.x0)
            h = min(a.y1, area.y1) - max(a.y0, area.y0)
            if w <= 0 or h <= 0:
                continue
            inter = w * h
            iou = inter / (a.width * a.height + area.width * area.height - inter)
            if iou >= best_iou:
                best, best_iou = structure, iou
        return best

    def _table(self, detected: DetectedTable) -> Table:
        self._style_headers(detected)
        table = Table(
            self._id("table"),
            row_count=detected.rows,
            column_count=detected.columns,
            page_numbers=sorted(set(detected.pages or [detected.page])),
            placement_id=detected.placement_id,
            structure_source="tatr" if detected.source == "tatr" else "rules" if detected.ruled else "alignment",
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
        if detected.header_rows is not None:
            table.header_rows = list(range(detected.header_rows))
            return table
        styles = self.physical.styles.text_styles
        first_row = [c for c in detected.cells if c.row == 0 and c.fragments]
        if first_row and all(
            all(styles.get(f.style_id or "") and styles[f.style_id or ""].bold for f in c.fragments) for c in first_row
        ):
            table.header_rows = [0]
        return table


def _inside(inner: BoundingBox, outer: BoundingBox, tolerance: float = 3.0) -> bool:
    return (
        inner.x0 >= outer.x0 - tolerance
        and inner.y0 >= outer.y0 - tolerance
        and inner.x1 <= outer.x1 + tolerance
        and inner.y1 <= outer.y1 + tolerance
    )


def build_logical(
    physical: PhysicalDocument,
    *,
    use_placements: bool = True,
    table_structures: "dict[int, list[TableStructure]] | None" = None,
    style_headers: bool = False,
    prefer_rules: bool = False,
) -> LogicalDocument:
    """Build the logical layer. Placements on the pages are used unless
    ``use_placements`` is False (pure heuristics, the baseline).

    ``table_structures`` (output of a table-structure model, by page) are
    used for the table placements they match; other tables keep the
    alignment-based grid. ``style_headers`` lets typography decide the
    header rows of tables where it can (see ``style_header_rows``).
    ``prefer_rules`` keeps the grid read from drawn lines when a table has
    a full grid of them, and uses the table-structure model only for the
    others."""

    return StructureBuilder(physical, use_placements=use_placements, table_structures=table_structures,
                            style_headers=style_headers, prefer_rules=prefer_rules).build()
