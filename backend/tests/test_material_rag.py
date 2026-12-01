import asyncio
from types import SimpleNamespace

from app.pipeline.evidence_gateway import EvidenceGateway
from app.rag import ingest, retriever
from app.rag.materials import MaterialIndex, extract_material
from app.rules.evidence import split_law_chunks
from app.store.models import init_db


def test_material_lookup_preserves_origin_and_isolates_runs(tmp_path):
    path = tmp_path / "bp.txt"
    path.write_text("项目介绍。\n\n生产服务通过境外接口向新加坡传输用户记录。\n", encoding="utf-8")
    index = MaterialIndex(extract_material(path, "架构.txt", 60000))
    logger = SimpleNamespace(log=lambda *args, **kwargs: None)
    first = EvidenceGateway("first", logger, index)
    second = EvidenceGateway("second", logger, index)

    preview = first.preview_material()
    citation = first.search_material("data", "数据合规与隐私", "新加坡")[0]
    assert citation["id"] == preview[1]["id"]
    assert citation["source"] == "架构.txt" and citation["locator"] == "第 3 行"
    assert first.get(citation["id"]) == citation
    assert second.get(citation["id"]) is None
    assert second.search_material("data", "数据合规与隐私", "无关测试标记") == []


def test_spreadsheet_material_has_sheet_and_actual_row(tmp_path):
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = "传输清单"
    sheet["A5"] = "新加坡处理节点"
    path = tmp_path / "inventory.xlsx"
    book.save(path)
    book.close()
    chunks = extract_material(path, "传输清单.xlsx", 60000)
    assert chunks == [{"text": "新加坡处理节点", "source": "传输清单.xlsx", "locator": "传输清单 · 第 5 行"}]


def test_law_headings_keep_inline_references_in_their_article():
    law = "# 示例法\n\n## 第一条\n依据本法第九条处理。\n\n**第二条之一** 本办法适用于指定活动。"
    chunks = split_law_chunks(law)
    assert chunks and [label for label, _ in chunks] == ["第一条", "第二条之一"]
    assert "本法第九条" in chunks[0][1]


def test_law_search_returns_citable_article_metadata(tmp_path):
    init_db()
    path = tmp_path / "law.md"
    path.write_text("# 示例规则\n\n第一条 跨境传输须做好评估。", encoding="utf-8")
    saved = asyncio.run(ingest.ingest_source(
        "regulations", "核查示例规则.md", path, "数据合规与隐私",
        version="示例初版", effective_date="2026-01-01", official_url="https://example.org/law",
    ))
    source_id = saved["source_id"]
    logger = SimpleNamespace(log=lambda *args, **kwargs: None)
    gateway = EvidenceGateway("regulations-run", logger)
    try:
        assert ingest.law_source_metadata(source_id) == {
            "version": "示例初版", "effective_date": "2026-01-01", "official_url": "https://example.org/law",
        }
        hits = asyncio.run(gateway.search_law("data", "数据合规与隐私", "跨境传输"))
        citation = next(hit for hit in hits if hit["source"] == "核查示例规则.md")
        assert citation["article"] == "第一条" and gateway.get(citation["id"]) == citation
        assert citation["version"] == "示例初版" and citation["effective_date"] == "2026-01-01"
    finally:
        ingest.delete_source(source_id)


def test_vector_failure_keeps_existing_lexical_results(monkeypatch):
    class UnavailableEmbedding:
        async def aembed_query(self, query):
            raise RuntimeError("embedding service disabled")

    monkeypatch.setattr(retriever, "_bm25_for", lambda collection: (
        1, SimpleNamespace(get_scores=lambda terms: [1]), ["existing-id"], ["existing text"], [{}],
    ))
    monkeypatch.setattr(retriever, "embedding_available", lambda: True)
    monkeypatch.setattr(retriever, "get_embeddings", UnavailableEmbedding)
    ranked_lists = asyncio.run(retriever.hybrid_ranked_lists("regulations", "text", {"existing-id"}))
    assert ranked_lists == [["existing-id"]]
