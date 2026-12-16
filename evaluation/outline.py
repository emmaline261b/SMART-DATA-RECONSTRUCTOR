"""A flat, engine-independent outline of a document's structure.

Both the ground truth (read from DOCX) and every engine's result (read
from the logical UDM layer) are converted into this format, so they can
be compared block by block.
"""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from src.udm.logical import (
    DocumentList,
    LogicalDocument,
    Note,
    PageDecoration,
    Paragraph,
    Section,
    Table,
    TableOfContents,
)
from src.udm.physical import PhysicalDocument
from src.udm.text import resolve_text

type BlockKind = Literal["title", "heading", "paragraph", "list_item", "table", "caption", "note", "toc_entry"]
type FurnitureKind = Literal["page_header", "page_footer", "page_number"]


@dataclass(slots=True)
class Cell:
    row: int
    column: int
    text: str
    row_span: int = 1
    column_span: int = 1


@dataclass(slots=True)
class Block:
    kind: BlockKind
    text: str = ""
    level: int | None = None  # heading level (title = 0) or list nesting level
    cells: list[Cell] | None = None  # tables only
    rows: int = 0
    columns: int = 0
    header_rows: int = 0


@dataclass(slots=True)
class Furniture:
    kind: FurnitureKind
    text: str
    page: int | None = None


@dataclass(slots=True)
class Outline:
    source: str
    blocks: list[Block] = field(default_factory=list[Block])
    furniture: list[Furniture] = field(default_factory=list[Furniture])

    # ---------------------------------------------------------

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=1)

    def save(self, path: Path) -> None:
        path.write_text(self.to_json(), encoding="utf-8")

    @staticmethod
    def load(path: Path) -> "Outline":
        data = json.loads(path.read_text(encoding="utf-8"))
        blocks = [
            Block(
                kind=b["kind"],
                text=b["text"],
                level=b["level"],
                cells=[Cell(**c) for c in b["cells"]] if b["cells"] is not None else None,
                rows=b["rows"],
                columns=b["columns"],
                header_rows=b["header_rows"],
            )
            for b in data["blocks"]
        ]
        furniture = [Furniture(**f) for f in data["furniture"]]
        return Outline(data["source"], blocks, furniture)

    def to_markdown(self) -> str:
        """Human-readable rendering, handy for eyeballing results."""

        lines: list[str] = []
        for block in self.blocks:
            match block.kind:
                case "title":
                    lines.append(f"# {block.text}\n")
                case "heading":
                    lines.append(f"{'#' * min((block.level or 1) + 1, 6)} {block.text}\n")
                case "list_item":
                    lines.append(f"{'  ' * (block.level or 0)}- {block.text}")
                case "table":
                    grid = [["" for _ in range(block.columns)] for _ in range(block.rows)]
                    for cell in block.cells or []:
                        if cell.row < block.rows and cell.column < block.columns:
                            grid[cell.row][cell.column] = cell.text.replace("|", "\\|")
                    if grid:
                        lines.append("")
                        lines.append("| " + " | ".join(grid[0]) + " |")
                        lines.append("|" + "---|" * block.columns)
                        lines.extend("| " + " | ".join(row) + " |" for row in grid[1:])
                        lines.append("")
                case "caption":
                    lines.append(f"*{block.text}*\n")
                case "note":
                    lines.append(f"> [note] {block.text}\n")
                case "toc_entry":
                    lines.append(f"[toc] {block.text}")
                case _:
                    lines.append(f"{block.text}\n")
        if self.furniture:
            lines.append("\n---\n**Page furniture**\n")
            seen: set[tuple[str, str]] = set()
            for item in self.furniture:
                key = (item.kind, item.text)
                if key not in seen:
                    seen.add(key)
                    lines.append(f"- {item.kind}: {item.text}")
        return "\n".join(lines) + "\n"


# ============================================================
# UDM -> OUTLINE
# ============================================================


def outline_from_udm(source: str, physical: PhysicalDocument, logical: LogicalDocument) -> Outline:
    fragments = physical.fragment_index()
    outline = Outline(source)

    def text_of(references: list[str]) -> str:
        return resolve_text(references, fragments)

    def visit(element_id: str) -> None:
        element = logical.elements[element_id]

        if isinstance(element, Section):
            if element.heading_id:
                visit(element.heading_id)
            for child in element.content_ids:
                visit(child)

        elif isinstance(element, Paragraph):
            kind: BlockKind = element.kind
            outline.blocks.append(Block(kind, text_of(element.source_references), element.heading_level))

        elif isinstance(element, DocumentList):
            for item in element.items:
                outline.blocks.append(Block("list_item", text_of(item.source_references), item.level))

        elif isinstance(element, Table):
            outline.blocks.append(
                Block(
                    "table",
                    cells=[
                        Cell(c.row_index, c.column_index, text_of(c.source_references), c.row_span, c.column_span)
                        for c in element.cells
                    ],
                    rows=element.row_count,
                    columns=element.column_count,
                    header_rows=len(element.header_rows),
                )
            )
            if element.caption_id:
                visit(element.caption_id)

        elif isinstance(element, Note):
            outline.blocks.append(Block("note", text_of(element.source_references)))

        elif isinstance(element, TableOfContents):
            for entry in element.entries:
                outline.blocks.append(Block("toc_entry", text_of(entry.source_references)))

    for element_id in logical.content_ids:
        visit(element_id)

    for note_id in logical.note_ids:
        visit(note_id)

    for decoration_id in logical.page_decoration_ids:
        decoration = logical.elements[decoration_id]
        if isinstance(decoration, PageDecoration):
            outline.furniture.append(
                Furniture(decoration.kind, text_of(decoration.source_references), decoration.page_number)
            )

    return outline
