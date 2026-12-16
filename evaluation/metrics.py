"""Structure metrics: compare a predicted Outline with the ground truth.

All metrics are in [0, 1] (higher is better) or ``None`` when the document
has nothing to measure (e.g. no tables).

| metric          | question it answers                                             |
| --------------- | --------------------------------------------------------------- |
| text_f1         | Is the body text complete and correct? (bag of words)           |
| reading_order   | Are matched blocks in the right order? (LIS / matched)          |
| heading_f1      | Are headings (incl. title) found, and nothing else promoted?    |
| heading_level   | Do matched headings have the right (rank-normalised) level?     |
| hierarchy       | Does each matched heading have the right parent heading?        |
| paragraph_f1    | Are paragraphs split exactly like in the source?                |
| list_f1         | Are list items found (and split) correctly?                     |
| list_level      | Do matched list items have the right nesting level?             |
| table_f1        | Are tables found?                                               |
| table_cells     | Share of ground-truth cells reproduced at the same (row, col)   |
| furniture_f1    | Are headers/footers/page numbers separated from the body?       |
| toc_f1          | Are table-of-contents entries found (not mistaken for headings)? |
"""

import re
import unicodedata
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .outline import Block, Outline

_MARKER = re.compile(
    r"^\s*(?:[•◦▪▫‣⁃●○■□–—\-·∙➢➤►▶✓✔-]|\(?(?:\d{1,3}|[a-z]|[ivxlc]{1,5})[.)])\s+",
    re.I,
)
_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " ", "­": ""})

HEADING_KINDS = ("title", "heading")
TEXT_KINDS = ("title", "heading", "paragraph", "list_item", "caption", "note", "toc_entry")
_DOT_LEADER = re.compile(r"\s*(?:\.\s*){3,}")


def normalize(text: str, *, strip_marker: bool = False) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_QUOTES).lower()
    text = _DOT_LEADER.sub(" ", text)  # "Contents ....... 12" -> "contents 12"
    text = " ".join(text.split())
    if strip_marker:
        text = _MARKER.sub("", text, count=1)
    return text.strip()


def similarity(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    if matcher.real_quick_ratio() < 0.5 or matcher.quick_ratio() < 0.5:
        return 0.0
    return matcher.ratio()


def f1(tp: int, fp: int, fn: int) -> float | None:
    if tp + fp + fn == 0:
        return None
    return 2 * tp / (2 * tp + fp + fn) if tp else 0.0


@dataclass(slots=True)
class DocumentScore:
    document: str
    metrics: dict[str, float | None] = field(default_factory=dict[str, float | None])
    counts: dict[str, int] = field(default_factory=dict[str, int])

    @property
    def overall(self) -> float:
        values = [v for v in self.metrics.values() if v is not None]
        return sum(values) / len(values) if values else 0.0


# ============================================================
# ALIGNMENT
# ============================================================


def _block_text(block: Block) -> str:
    return normalize(block.text, strip_marker=True)


def align_text_blocks(gt: list[Block], pred: list[Block], threshold: float = 0.85) -> dict[int, int]:
    """Greedy one-to-one alignment of text blocks by text similarity.

    Returns {gt_index: pred_index}. Exact matches are paired first (in
    order), then the remaining blocks by best similarity.
    """

    gt_texts = [_block_text(b) for b in gt]
    pred_texts = [_block_text(b) for b in pred]

    pairs: dict[int, int] = {}
    used: set[int] = set()

    by_text: dict[str, list[int]] = {}
    for j, text in enumerate(pred_texts):
        by_text.setdefault(text, []).append(j)

    # 1) exact matches, closest position first (texts may repeat)
    for i, text in enumerate(gt_texts):
        candidates = [j for j in by_text.get(text, []) if j not in used]
        if text and candidates:
            j = min(candidates, key=lambda c: abs(c / max(len(pred), 1) - i / max(len(gt), 1)))
            pairs[i] = j
            used.add(j)

    # 2) fuzzy matches
    scored: list[tuple[float, int, int]] = []
    for i, text in enumerate(gt_texts):
        if i in pairs or not text:
            continue
        for j, other in enumerate(pred_texts):
            if j in used or not other:
                continue
            score = similarity(text, other)
            if score >= threshold:
                scored.append((score, i, j))
    for score, i, j in sorted(scored, reverse=True):
        if i not in pairs and j not in used:
            pairs[i] = j
            used.add(j)

    return pairs


def _longest_increasing(values: list[int]) -> int:
    tails: list[int] = []
    for value in values:
        k = bisect_left(tails, value)
        if k == len(tails):
            tails.append(value)
        else:
            tails[k] = value
    return len(tails)


def _rank_levels(levels: list[int]) -> dict[int, int]:
    return {level: rank for rank, level in enumerate(sorted(set(levels)))}


def _parents(blocks: list[Block], heading_indices: list[int]) -> dict[int, int | None]:
    """Parent heading (block index) of every heading."""

    parents: dict[int, int | None] = {}
    stack: list[tuple[int, int]] = []  # (level, index)
    for index in heading_indices:
        level = blocks[index].level or 0
        while stack and stack[-1][0] >= level:
            stack.pop()
        parents[index] = stack[-1][1] if stack else None
        stack.append((level, index))
    return parents


# ============================================================
# TABLES
# ============================================================


def _table_tokens(block: Block) -> Counter[str]:
    return Counter(normalize(c.text) for c in block.cells or [] if c.text.strip())


def _table_cells_score(gt: Block, pred: Block) -> float:
    gt_cells = [c for c in gt.cells or [] if c.text.strip()]
    if not gt_cells:
        return 1.0
    pred_at = {(c.row, c.column): normalize(c.text) for c in pred.cells or []}
    hits = 0
    for cell in gt_cells:
        found = pred_at.get((cell.row, cell.column))
        if found is not None and similarity(normalize(cell.text), found) >= 0.9:
            hits += 1
    return hits / len(gt_cells)


def _match_tables(gt: list[Block], pred: list[Block]) -> list[tuple[int, int]]:
    scored: list[tuple[float, int, int]] = []
    for i, a in enumerate(gt):
        ta = _table_tokens(a)
        for j, b in enumerate(pred):
            tb = _table_tokens(b)
            union = sum((ta | tb).values())
            overlap = sum((ta & tb).values()) / union if union else 0.0
            if overlap >= 0.4:
                scored.append((overlap, i, j))
    pairs: list[tuple[int, int]] = []
    used_i: set[int] = set()
    used_j: set[int] = set()
    for _, i, j in sorted(scored, reverse=True):
        if i not in used_i and j not in used_j:
            pairs.append((i, j))
            used_i.add(i)
            used_j.add(j)
    return pairs


# ============================================================
# SCORE
# ============================================================


def _words(texts: list[str]) -> Counter[str]:
    words: Counter[str] = Counter()
    for text in texts:
        words.update(re.findall(r"\w+", normalize(text, strip_marker=True)))
    return words


def score_document(gt: Outline, pred: Outline) -> DocumentScore:
    result = DocumentScore(gt.source)
    m = result.metrics

    gt_text = [b for b in gt.blocks if b.kind in TEXT_KINDS]
    pred_text = [b for b in pred.blocks if b.kind in TEXT_KINDS]
    pairs = align_text_blocks(gt_text, pred_text)

    # --- text completeness (body text incl. tables) -------------------
    def body_strings(outline: Outline) -> list[str]:
        strings: list[str] = []
        for block in outline.blocks:
            if block.kind == "table":
                strings.extend(c.text for c in block.cells or [])
            else:
                strings.append(block.text)
        return strings

    gw, pw = _words(body_strings(gt)), _words(body_strings(pred))
    common = sum((gw & pw).values())
    m["text_f1"] = f1(common, sum(pw.values()) - common, sum(gw.values()) - common)

    # --- reading order --------------------------------------------------
    ordered = [pairs[i] for i in sorted(pairs)]
    m["reading_order"] = _longest_increasing(ordered) / len(ordered) if ordered else None

    # --- headings ---------------------------------------------------------
    gt_h = [i for i, b in enumerate(gt_text) if b.kind in HEADING_KINDS]
    pred_h = {j for j, b in enumerate(pred_text) if b.kind in HEADING_KINDS}
    tp_pairs = [(i, pairs[i]) for i in gt_h if i in pairs and pairs[i] in pred_h]
    tp = len(tp_pairs)
    m["heading_f1"] = f1(tp, len(pred_h) - tp, len(gt_h) - tp)
    result.counts.update(headings_gt=len(gt_h), headings_pred=len(pred_h), headings_tp=tp)

    if tp_pairs:
        gt_rank = _rank_levels([gt_text[i].level or 0 for i in gt_h])
        pred_rank = _rank_levels([pred_text[j].level or 0 for j in pred_h])
        m["heading_level"] = sum(
            gt_rank[gt_text[i].level or 0] == pred_rank[pred_text[j].level or 0] for i, j in tp_pairs
        ) / tp

        gt_parent = _parents(gt_text, gt_h)
        pred_parent = _parents(pred_text, sorted(pred_h))
        correct = 0
        for i, j in tp_pairs:
            expected = gt_parent[i]
            actual = pred_parent[j]
            if expected is None:
                correct += actual is None
            else:
                correct += pairs.get(expected) == actual
        m["hierarchy"] = correct / tp
    else:
        m["heading_level"] = None if not gt_h else 0.0
        m["hierarchy"] = None if not gt_h else 0.0

    # --- paragraphs and lists -------------------------------------------------
    for kind, name in (("paragraph", "paragraph_f1"), ("list_item", "list_f1"), ("toc_entry", "toc_f1")):
        gt_k = [i for i, b in enumerate(gt_text) if b.kind == kind]
        pred_k = {j for j, b in enumerate(pred_text) if b.kind == kind}
        hits = [(i, pairs[i]) for i in gt_k if i in pairs and pairs[i] in pred_k]
        m[name] = f1(len(hits), len(pred_k) - len(hits), len(gt_k) - len(hits))
        if kind == "list_item":
            m["list_level"] = (
                sum((gt_text[i].level or 0) == (pred_text[j].level or 0) for i, j in hits) / len(hits)
                if hits else (None if not gt_k else 0.0)
            )

    # --- tables -----------------------------------------------------------
    gt_tables = [b for b in gt.blocks if b.kind == "table"]
    pred_tables = [b for b in pred.blocks if b.kind == "table"]
    table_pairs = _match_tables(gt_tables, pred_tables)
    m["table_f1"] = f1(len(table_pairs), len(pred_tables) - len(table_pairs), len(gt_tables) - len(table_pairs))
    m["table_cells"] = (
        sum(_table_cells_score(gt_tables[i], pred_tables[j]) for i, j in table_pairs) / len(gt_tables)
        if gt_tables else None
    )

    # --- page furniture ---------------------------------------------------
    def furniture_words(texts: list[str]) -> set[str]:
        return {re.sub(r"\d+", "#", w) for w in _words(texts)}

    gt_f = furniture_words([f.text.replace("#", "0") for f in gt.furniture])
    pred_f = furniture_words([f.text for f in pred.furniture])
    if gt_f or pred_f:
        hit = len(gt_f & pred_f)
        m["furniture_f1"] = f1(hit, len(pred_f) - hit, len(gt_f) - hit)
    else:
        m["furniture_f1"] = None

    result.counts.update(
        blocks_gt=len(gt_text), blocks_pred=len(pred_text), blocks_matched=len(pairs),
        tables_gt=len(gt_tables), tables_pred=len(pred_tables),
    )
    return result
