import asyncio
import json
from types import SimpleNamespace

from langchain_core.messages import AIMessage, ToolMessage

from app.pipeline import agents
from app.pipeline.channels import CHANNELS


def _text_reply(**fields):
    return AIMessage(content=json.dumps(fields, ensure_ascii=False))


def _call(name, args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": "call-1"}])


class _Gateway:
    def __init__(self):
        self.evidence = {
            "preview": {"id": "preview", "kind": "material", "text": "生产服务部署在新加坡。",
                        "source": "架构.pdf", "locator": "第 4 页"},
        }

    def preview_material(self):
        return [self.evidence["preview"]]

    def search_material(self, agent, domain, query, top_n=None):
        evidence_id = f"material-{agent}"
        self.evidence[evidence_id] = {"id": evidence_id, "kind": "material", "text": f"{query}已经复核。",
                                      "source": "整改说明.md", "locator": "第 2 段"}
        return [self.evidence[evidence_id]]

    async def search_law(self, agent, domain, query, top_n=None):
        evidence_id = f"law-{agent}"
        self.evidence[evidence_id] = {"id": evidence_id, "kind": "law", "text": query,
                                      "source": "测试法规.md", "locator": "第六条"}
        return [self.evidence[evidence_id]]

    def get(self, evidence_id):
        return self.evidence.get(evidence_id)


def _context(tool_calling=True):
    return SimpleNamespace(
        gateway=_Gateway(),
        settings=SimpleNamespace(tool_calling=tool_calling),
        tracer=SimpleNamespace(node_start=lambda *_: 0, node_end=lambda *_: None, log=lambda *_, **__: None),
        channel=lambda *_: None,
    )


def test_all_domains_parallel_and_parent_citations_reach_followup(monkeypatch):
    active = 0
    peak = 0

    class Model:
        def bind_tools(self, _):
            return self

        async def ainvoke(self, messages):
            nonlocal active, peak
            data = json.loads(messages[1].content)
            observations = [json.loads(msg.content) for msg in messages if isinstance(msg, ToolMessage)]
            if "task" not in data:
                if not observations:
                    assert set(data["risk_domains"]) == set(CHANNELS)
                    return _call("delegate", {"tasks": [
                        {"domain": cid, "question": f"{cid}初查"} for cid in CHANNELS
                    ]})
                if len(observations) == 1:
                    first = observations[0]["tasks"][0]
                    assert first["citations"][0]["evidence_id"] == "material-T001"
                    return _call("delegate", {"tasks": [
                        {"domain": first["domain"], "question": "核对已完成的整改", "parent_task_id": first["id"]}
                    ]})
                return _text_reply(decision="finish")

            task = data["task"]
            if task.get("parent_task_id"):
                assert [item["id"] for item in data["available_evidence"]] == ["material-T001"]
                assert [item["id"] for item in data["historical_findings"]] == ["old-tech"]
                cite = {"evidence_id": "material-T001", "quote": "tech初查已经复核。"}
                return _text_reply(status="completed", resolved_findings=[
                    {"finding_id": "old-tech", "citations": [cite]},
                    {"finding_id": "old-algo", "citations": [cite]},
                ])

            if not observations:
                active += 1
                peak = max(peak, active)
                await asyncio.sleep(0)
                active -= 1
                return _call("search_material", {"query": task["question"]})
            evidence = observations[0]["results"][0]
            return _text_reply(status="needs_evidence", followups=["请补充接口字段清单"],
                               citations=[{"evidence_id": evidence["id"], "quote": evidence["text"]}])

    monkeypatch.setattr(agents, "get_chat_model", lambda **_: Model())
    report = asyncio.run(agents.run_assessment_agents({
        "llm_mode": "llm", "historical_findings": [
            {"id": "old-tech", "domain": "tech", "title": "历史技术发现"},
            {"id": "old-algo", "domain": "algorithm", "title": "历史算法发现"},
        ],
    }, _context()))
    assert peak > 1
    assert report["channels"] == list(CHANNELS)
    assert len(report["tasks"]) == 11
    followup = report["tasks"][-1]
    assert followup["parent_task_id"] == "T001"
    assert followup["status"] == "completed"
    assert [item["finding_id"] for item in followup["resolved_findings"]] == ["old-tech"]


def test_json_tool_fallback_rejects_evidence_outside_worker_context(monkeypatch):
    class Model:
        def bind_tools(self, _):
            raise NotImplementedError

        async def ainvoke(self, messages):
            data = json.loads(messages[1].content)
            if "task" not in data:
                if len(messages) == 2:
                    return _text_reply(tool_calls=[{"name": "delegate", "args": {
                        "domain": "dataCompliance", "question": "核对服务部署地",
                    }}])
                return _text_reply(decision="finish")
            if len(messages) == 2:
                return _text_reply(tool_calls=[{"name": "search_material", "args": {"query": "服务部署地"}}])
            verified = {"evidence_id": "material-T001", "quote": "服务部署地已经复核。"}
            return _text_reply(status="completed", findings=[
                {"title": "从未提供给本任务的素材", "statement": "证据来源不在本任务范围内",
                 "citations": [{"evidence_id": "preview", "quote": "生产服务部署在新加坡。"}]},
                {"title": "材料真实但法条无效", "statement": "引用必须全部可以核验",
                 "citations": [verified, {"evidence_id": "law-unknown", "quote": "并未取得的法条"}]},
                {"title": "独立有效的材料发现", "statement": "可追溯至本任务实际检索的材料", "citations": [verified]},
            ])

    monkeypatch.setattr(agents, "get_chat_model", lambda **_: Model())
    updates = []
    ctx = _context()
    ctx.channel = lambda *status: updates.append(status)
    report = asyncio.run(agents.run_assessment_agents({"llm_mode": "llm"}, ctx))
    task = report["tasks"][0]
    assert task["status"] == "needs_evidence"
    assert [item["title"] for item in task["findings"]] == ["独立有效的材料发现"]
    assert updates[-1][1] == "needs_evidence"
    assert "核对服务部署地" in task["followups"][0]


def test_offline_does_not_start_specialists(monkeypatch):
    def unexpected_model(**_):
        raise AssertionError("离线评估不应创建模型客户端")

    monkeypatch.setattr(agents, "get_chat_model", unexpected_model)
    report = asyncio.run(agents.run_assessment_agents({"llm_mode": "rule-fallback"}, _context()))
    assert report["tasks"] == report["channels"] == []
    assert report["degradation"]
