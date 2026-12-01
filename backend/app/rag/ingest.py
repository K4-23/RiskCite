# 文档入库：解析、切块、向量化
import hashlib
import logging
import re
import shutil
import uuid
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from langchain_text_splitters import RecursiveCharacterTextSplitter

from ..core.config import settings
from ..core.llm import HashEmbeddings, embedding_available, get_embeddings
from ..store.models import SourceRow, SessionLocal
from ..rules.evidence import split_law_chunks
from . import store

SPLITTER = RecursiveCharacterTextSplitter(chunk_size=1200, chunk_overlap=180)
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".txt", ".md", ".markdown", ".csv", ".json", ".log"}
LAW_FIELDS = ("version", "effective_date", "official_url")
_LAW_DATE = re.compile(r"自\s*(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日\s*(?:起)?施行")
_VERSION_IN_TITLE = re.compile(r"[（(](\d{4}(?:年)?(?:修正|修订|版))[）)]")
_logger = logging.getLogger(__name__)


def _parse_docx(path: Path) -> list[str]:
    from docx import Document
    doc = Document(str(path))
    parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" ｜ ".join(cells))
    return ["\n".join(parts)] if parts else [""]


def _parse_xlsx(path: Path) -> list[str]:
    from openpyxl import load_workbook
    sheets = []
    with path.open("rb") as stream:
        wb = load_workbook(stream, data_only=True, read_only=True)
        try:
            for ws in wb.worksheets:
                lines = []
                for row in ws.iter_rows(values_only=True):
                    cells = [str(v).strip() for v in row if v is not None and str(v).strip()]
                    if cells:
                        lines.append(" ｜ ".join(cells))
                body = "\n".join(lines)
                sheets.append(f"【工作表：{ws.title}】\n{body}" if body else f"【工作表：{ws.title}】")
        finally:
            wb.close()
    return sheets


def parse_file(path: Path, extension: str | None = None) -> list[str]:
    ext = extension or path.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        return [page.extract_text() or "" for page in reader.pages]
    if ext == ".docx":
        return _parse_docx(path)
    if ext in (".xlsx", ".xlsm"):
        return _parse_xlsx(path)
    return [path.read_text(encoding="utf-8", errors="ignore")]


def extract_text(path: Path, limit: int) -> str:
    return "\n\n".join(parse_file(path))[:limit]


# 案例入库时按全文识别风险域（案例可同时属于多个域）
ALL_DOMAINS = ["技术与研发", "算法与模型", "数据合规与隐私", "网络安全与系统", "知识产权",
               "商业化与市场", "融资与现金流", "供应链与地缘", "伦理与治理", "组织与人才"]


def collection_for(kb: str) -> str:
    # 历史数据里若还有旧库的 kb 值，向量都落在 regulations 集合
    return "cases" if kb == "cases" else "regulations"


def _enrich_case_metadata(full_text: str, domain: str, year: str, outcome: str):
    found = [d for d in ALL_DOMAINS if d in full_text]
    if found:
        domain = "、".join(found)
    if not year:
        m_year = re.search(r"(19|20)\d{2}", full_text)
        if m_year:
            year = m_year.group()
    if not outcome:
        m_out = re.search(r"结局[:：]?\s*(.+)", full_text)
        if m_out:
            outcome = m_out.group(1).strip()[:120]
    return domain, year, outcome, (found or [domain or ""])


def _date_from_chinese(parts: tuple[str, ...]) -> str:
    try:
        return date(*(int(part) for part in parts)).isoformat()
    except ValueError:
        return ""


def _law_metadata(full_text: str, original_name: str, version: str, effective_date: str, official_url: str) -> dict:
    head = full_text[:4000]

    def field(pattern: str) -> str:
        match = re.search(rf"^[^\S\r\n]*(?:>[^\S\r\n]*)?(?:{pattern})[：:][^\S\r\n]*([^\r\n]+)", head, re.MULTILINE)
        return match.group(1).strip() if match else ""

    version_fields = _VERSION_IN_TITLE.search(original_name) or _VERSION_IN_TITLE.search(head.split("\n", 1)[0])
    version = version.strip() or field("版本") or (version_fields.group(1) if version_fields else "")
    stated_date = effective_date.strip()
    effective_date = stated_date or field("生效日期|施行日期")
    if effective_date:
        try:
            effective_date = date.fromisoformat(effective_date).isoformat()
        except ValueError:
            chinese_date = re.fullmatch(r"(\d{4})年(\d{1,2})月(\d{1,2})日", effective_date)
            effective_date = _date_from_chinese(chinese_date.groups()) if chinese_date else ""
            if stated_date and not effective_date:
                raise ValueError("生效日期格式应为 YYYY-MM-DD") from None
    elif not re.search(r"修改.{0,30}决定|修正|修订", f"{version}\n{head[:2000]}"):
        dates = {_date_from_chinese(match.groups()) for match in _LAW_DATE.finditer(full_text)} - {""}
        if len(dates) == 1:
            effective_date = dates.pop()

    stated_url = official_url.strip()
    official_url = (stated_url or field("官方来源|来源|原文地址")).strip("<>")
    if official_url:
        try:
            parsed = urlsplit(official_url)
            valid_url = parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username and not re.search(r"\s", official_url)
        except ValueError:
            valid_url = False
        if not valid_url:
            if stated_url:
                raise ValueError("官方来源应为有效的 HTTP 或 HTTPS 链接")
            official_url = ""
    return {key: value for key, value in zip(LAW_FIELDS, (version, effective_date, official_url)) if value}


def law_source_metadata(source_id: str) -> dict:
    metadata = store.source_metadata("regulations", source_id)
    return {key: metadata[key] for key in LAW_FIELDS if metadata.get(key)}


async def _embed(coll_name: str, chunks: list[str]) -> tuple[list[list[float]], str]:
    dimensions = store.embedding_dimensions(coll_name)
    if embedding_available():
        try:
            vectors = await get_embeddings().aembed_documents(chunks)
            if vectors and (dimensions is None or len(vectors[0]) == dimensions):
                return vectors, "api"
            _logger.warning("Embedding dimension does not match %s; using local indexing", coll_name)
        except Exception as exc:
            _logger.warning("Embedding unavailable for %s (%s); using local indexing", coll_name, type(exc).__name__)
    return await HashEmbeddings(dimensions or 384).aembed_documents(chunks), "hash"


async def ingest_source(kb: str, original_name: str, tmp_path: Path,
                        domain: str = "", doc_type: str = "law",
                        industry: str = "", stage: str = "", year: str = "", outcome: str = "",
                        *, version: str = "", effective_date: str = "", official_url: str = "") -> dict:
    """文档入库。regulations 按条文切块；cases 另记行业/阶段/年份/结局。"""
    if kb not in ("regulations", "cases"):
        raise ValueError(f"未知知识库：{kb}")
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"不支持的文件类型：{ext}")

    pages = parse_file(tmp_path, extension=ext)
    full_text = "\n".join(p for p in pages if p.strip())
    law_meta = _law_metadata(full_text, original_name, version, effective_date, official_url) if kb == "regulations" else {}
    if kb == "cases":
        domain, year, outcome, case_domains = _enrich_case_metadata(full_text, domain, year, outcome)

    chunks: list[str] = []
    metadatas: list[dict] = []

    def _add(piece: str, section: str, article: str | None = None, domain_tag: str | None = None) -> None:
        meta = {
            "kb": kb, "domain": domain_tag or domain, "doc_type": doc_type,
            "source_name": original_name, "section": section,
            "chunk_index": len(chunks), **law_meta,
        }
        if article:
            meta["article"] = article
        if kb == "cases":
            meta.update({"industry": industry, "stage": stage, "year": year, "outcome": outcome})
        chunks.append(piece)
        metadatas.append(meta)

    # 法规按条文切分
    law_chunks = split_law_chunks(full_text) if kb == "regulations" else None
    if law_chunks:
        for label, piece in law_chunks:
            _add(piece, label, article=label.split("（续", 1)[0] if label != "文件头" else None)
    elif kb == "cases":
        # 案例涉及多个风险域时按域各存一份
        for d in case_domains:
            for i, page in enumerate(pages):
                if not page.strip():
                    continue
                for piece in SPLITTER.split_text(page):
                    _add(piece, f"page-{i + 1}", domain_tag=d)
    else:
        for i, page in enumerate(pages):
            if not page.strip():
                continue
            for piece in SPLITTER.split_text(page):
                _add(piece, f"page-{i + 1}")
    if not chunks:
        raise ValueError("切块结果为空")

    coll_name = collection_for(kb)
    embeddings, embed_by = await _embed(coll_name, chunks)
    for metadata in metadatas:
        metadata["embedded_by"] = embed_by

    source_id = uuid.uuid4().hex[:16]
    stored_dir = settings.uploads_path / kb
    stored_dir.mkdir(parents=True, exist_ok=True)
    stored_path = stored_dir / f"{source_id}{ext}"
    indexed = False
    try:
        shutil.copyfile(tmp_path, stored_path)
        store.upsert_chunks(coll_name, source_id, chunks, metadatas, embeddings)
        indexed = True
        sha256 = hashlib.sha256(stored_path.read_bytes()).hexdigest()
        with SessionLocal() as session:
            session.add(SourceRow(
                source_id=source_id, kb=kb, domain=domain, doc_type=doc_type,
                original_name=original_name, stored_path=str(stored_path),
                sha256=sha256, chunk_count=len(chunks),
                industry=industry, stage=stage, year=year, outcome=outcome,
            ))
            session.commit()
    except Exception:
        try:
            if indexed:
                store.delete_source(source_id, coll_names=(coll_name,))
        finally:
            stored_path.unlink(missing_ok=True)
        raise
    finally:
        _invalidate_bm25(kb)

    return {"source_id": source_id, "chunk_count": len(chunks), "embedded_by": embed_by, **law_meta}


def _invalidate_bm25(kb: str) -> None:
    from . import retriever
    retriever.invalidate_cache(collection_for(kb))


def delete_source(source_id: str) -> bool:
    with SessionLocal() as session:
        row = session.get(SourceRow, source_id)
        if not row:
            return False
        removed = store.delete_source(source_id, coll_names=(collection_for(row.kb),))
        _invalidate_bm25(row.kb)
        path = Path(row.stored_path)
        if path.exists():
            path.unlink()
        session.delete(row)
        session.commit()
    return True
