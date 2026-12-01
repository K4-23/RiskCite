"""本次评估的企业材料片段与本地词法检索。"""

import re
import unicodedata
from collections.abc import Iterator
from pathlib import Path

import jieba
from rank_bm25 import BM25Okapi

CHUNK_SIZE = 1100
CHUNK_OVERLAP = 140


def _plain_sections(path: Path) -> Iterator[tuple[str, str]]:
    start = 0
    lines: list[str] = []
    with path.open(encoding="utf-8-sig", errors="ignore") as stream:
        for line_no, line in enumerate(stream, 1):
            if line.strip():
                if not lines:
                    start = line_no
                lines.append(line.rstrip("\r\n"))
            elif lines:
                yield _line_locator(start, line_no - 1), "\n".join(lines)
                lines = []
    if lines:
        yield _line_locator(start, start + len(lines) - 1), "\n".join(lines)


def _line_locator(start: int, end: int) -> str:
    return f"第 {start} 行" if start == end else f"第 {start}–{end} 行"


def _sections(path: Path) -> Iterator[tuple[str, str]]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        with path.open("rb") as stream:
            for page_no, page in enumerate(PdfReader(stream).pages, 1):
                yield f"第 {page_no} 页", page.extract_text() or ""
    elif suffix == ".docx":
        from docx import Document

        document = Document(str(path))
        for index, paragraph in enumerate(document.paragraphs, 1):
            yield f"第 {index} 段", paragraph.text
        for table_no, table in enumerate(document.tables, 1):
            for row_no, row in enumerate(table.rows, 1):
                yield f"表格 {table_no} · 第 {row_no} 行", " ｜ ".join(cell.text for cell in row.cells)
    elif suffix in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook

        workbook = load_workbook(str(path), data_only=True, read_only=True)
        try:
            for sheet in workbook.worksheets:
                for row_no, row in enumerate(sheet.iter_rows(values_only=True), 1):
                    cells = [str(value) for value in row if value is not None and str(value).strip()]
                    if cells:
                        yield f"{sheet.title} · 第 {row_no} 行", " ｜ ".join(cells)
        finally:
            workbook.close()
    else:
        yield from _plain_sections(path)


def extract_material(path: Path, original_name: str, limit: int) -> list[dict]:
    """提取定位片段，按源文本字符数控制每个文件的处理范围。"""
    source = Path(original_name.replace("\\", "/")).name or "企业材料"
    fragments: list[dict] = []
    sections = _sections(path)
    try:
        for locator, raw in sections:
            if limit <= 0:
                break
            content = raw.strip()[:limit]
            limit -= len(content)
            for start in range(0, len(content), CHUNK_SIZE - CHUNK_OVERLAP):
                end = start + CHUNK_SIZE
                piece = content[start:end].strip()
                if piece:
                    fragments.append({"text": piece, "source": source, "locator": locator})
                if end >= len(content):
                    break
    finally:
        sections.close()
    return fragments


def _tokens(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return [token for token in jieba.lcut(normalized) if re.search(r"\w", token)]


class MaterialIndex:
    """每次评估独立构建，避免跨企业召回，无需外部模型。"""

    def __init__(self, chunks: list[dict]):
        self._chunks = [
            {"text": chunk["text"], "source": chunk["source"], "locator": chunk["locator"], "_key": str(index)}
            for index, chunk in enumerate(chunks)
            if chunk.get("text", "").strip()
        ]
        self.text = "\n\n".join(chunk["text"] for chunk in self._chunks)
        self._tokens: list[set[str]] = []
        self._bm25: BM25Okapi | None = None

    def preview(self, limit: int = 8) -> list[dict]:
        """优先呈现各文件的首片段，再用剩余名额补齐。"""
        first_by_source: dict[str, dict] = {}
        rest = []
        for chunk in self._chunks:
            source = chunk["source"]
            if source in first_by_source:
                rest.append(chunk)
            else:
                first_by_source[source] = chunk
        return (list(first_by_source.values()) + rest)[:limit]

    def search(self, query: str, top_n: int) -> list[dict]:
        terms = set(_tokens(query))
        if not terms or not self._chunks or top_n <= 0:
            return []
        if self._bm25 is None:
            corpus = [_tokens(f"{chunk['source']} {chunk['locator']} {chunk['text']}") for chunk in self._chunks]
            self._tokens = [set(tokens) for tokens in corpus]
            self._bm25 = BM25Okapi(corpus)
        scores = self._bm25.get_scores(sorted(terms))
        overlaps = [len(terms & tokens) for tokens in self._tokens]
        # 高频词的 BM25 可能为负数，先过滤零重合项，再以词项覆盖处理并列。
        hits = sorted(
            (index for index, overlap in enumerate(overlaps) if overlap),
            key=lambda index: (max(0, scores[index]), overlaps[index]),
            reverse=True,
        )
        return [self._chunks[index] for index in hits[:top_n]]
