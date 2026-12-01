import asyncio

from app.pipeline.graph import PipelineContext
from app.pipeline.nodes.finalize import finalize_assessment
from app.pipeline.trace import RunTracer
from app.rag.materials import MaterialIndex


def test_only_verified_quotes_publish_and_supplemental_evidence_is_saved(tmp_path):
    index = MaterialIndex([{"text": "生产服务部署在新加坡，接口传输境内订单号。", "source": "架构.txt", "locator": "第 1 段"}])
    ctx = PipelineContext(RunTracer("test-finalize", tmp_path), material_index=index)
    evidence = ctx.gateway.preview_material()[0]

    task = {"id": "T001", "domain": "dataCompliance", "question": "核查生产服务的数据传输",
            "status": "needs_evidence", "findings": [
                {"title": "待核查传输内容", "statement": "附属材料只提供了部署地点。",
                 "citations": [{"evidence_id": evidence["id"], "quote": "生产服务部署在新加坡"}]},
            ], "followups": ["请提供接口字段。"]}
    supplemental = {"id": "T002", "parent_task_id": "T001", "domain": task["domain"],
                    "question": "核对接口传输字段", "status": "completed", "findings": [
                        {"title": "传输境内订单号", "statement": "接口发送境内订单号到境外生产服务。",
                         "citations": [{"evidence_id": evidence["id"], "quote": "接口传输境内订单号"}]},
                        {"title": "传输身份证号", "statement": "另一条发现的引用未通过。",
                         "citations": [{"evidence_id": evidence["id"], "quote": "接口传输身份证号"}]},
                    ]}
    result = asyncio.run(finalize_assessment({"tasks": [task, supplemental]}, ctx))

    assert [finding["title"] for finding in result["findings"]] == ["传输境内订单号"]
    assert result["findings"][0]["evidence"][0]["source"] == "架构.txt"
    assert result["findings"][0]["severity"] == "medium"
    assert len(result["followups"]) == 1 and "身份证号" in result["followups"][0]["question"]
    coverage = {row["domain"]: row for row in result["coverage"]}
    assert coverage[task["domain"]]["status"] == "needs_evidence"
    assert coverage["finance"]["status"] == "not_checked"


def test_unmatched_task_quote_leaves_the_check_pending(tmp_path):
    index = MaterialIndex([{"text": "本地处理测试数据。", "source": "测试.txt", "locator": "第 1 段"}])
    ctx = PipelineContext(RunTracer("test-coverage", tmp_path), material_index=index)
    evidence = ctx.gateway.preview_material()[0]
    task = {"id": "T001", "domain": "algorithm", "question": "核查训练数据范围", "status": "completed",
            "citations": [{"evidence_id": evidence["id"], "quote": "在外部系统处理实际用户数据"}]}
    result = asyncio.run(finalize_assessment({"tasks": [task]}, ctx))

    coverage = {row["domain"]: row for row in result["coverage"]}
    assert coverage["algorithm"]["status"] == "needs_evidence"
    assert result["followups"][0]["target"] == task["id"]
