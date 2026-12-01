"""把专项结果转换成有可核验引文的发现和补证事项。"""

import unicodedata
import uuid
from typing import TYPE_CHECKING

from ...rules.severity import classify
from ..channels import CHANNELS
from ..state import PipelineState

if TYPE_CHECKING:
    from ..graph import PipelineContext


COVERAGE_LABELS = {
    "completed": "已核查",
    "needs_evidence": "待补材料",
    "not_checked": "未核查",
    "failed": "核查失败",
}


def _normalized(text: str) -> str:
    return "".join(unicodedata.normalize("NFKC", text).split())


def _verified_citations(citations: list[dict], ctx: "PipelineContext") -> list[dict]:
    verified = []
    for citation in citations:
        quote = citation["quote"].strip()
        evidence = ctx.gateway.get(citation["evidence_id"])
        if not evidence or not _normalized(quote) or _normalized(quote) not in _normalized(evidence["text"]):
            return []
        verified.append({**evidence, "text": quote, "grade": "L1", "verified": True})
    return verified


async def finalize_assessment(state: PipelineState, ctx: "PipelineContext") -> dict:
    started = ctx.tracer.node_start("finalize_assessment")
    findings, followups = [], []
    resolutions = []
    old_findings = {f.get("id"): f for f in state.get("historical_findings", [])}
    by_domain: dict[str, list[dict]] = {domain: [] for domain in CHANNELS}
    task_questions: dict[str, list[str]] = {}
    parents_with_results = set()

    for task in state.get("tasks", []):
        task_id, domain = task["id"], task["domain"]
        questions = list(task.get("followups", []))
        status = task["status"]
        for draft in task.get("findings", []):
            evidence = _verified_citations(draft["citations"], ctx)
            if not any(item["kind"] == "material" for item in evidence):
                status = "needs_evidence"
                questions.append(f"请补充可核验的材料原文及出处，以核查「{draft['title']}」。")
                continue
            finding = {"id": f"F-{uuid.uuid4().hex[:10].upper()}", "task_id": task_id,
                       "domain": domain, "title": draft["title"], "statement": draft["statement"],
                       "evidence": evidence, "recommendation": draft.get("recommendation", "")}
            finding["severity"], finding["severity_reason"] = classify(finding)
            findings.append(finding)

        for item in task.get("resolved_findings", []):
            old_finding = old_findings.get(item["finding_id"])
            if old_finding is None or old_finding.get("domain") != domain:
                continue
            evidence = _verified_citations(item["citations"], ctx)
            if any(citation["kind"] == "material" for citation in evidence):
                resolutions.append((task_id, {"finding_id": item["finding_id"], "evidence": evidence}))
            else:
                status = "needs_evidence"
                questions.append(f"请补充「{old_finding['title']}」的整改凭证及出处。")

        task_citations = task.get("citations", [])
        task_evidence = _verified_citations(task_citations, ctx)
        if task_citations and not task_evidence and status != "failed":
            status = "needs_evidence"
            questions.append(f"请补充可核验的原文和出处，以核查「{task['question']}」。")
        if status == "completed" and questions:
            status = "needs_evidence"
        if status == "needs_evidence" and not questions:
            questions.append(f"请提供说明或支持材料，以核查「{task['question']}」。")
        task_summary = {"id": task_id, "question": task["question"], "status": status}
        if task_evidence:
            task_summary["evidence"] = task_evidence
        by_domain[domain].append(task_summary)
        task_questions[task_id] = questions
        if task.get("parent_task_id") and status != "failed":
            parents_with_results.add(task["parent_task_id"])

    published = {}
    for finding in findings:
        if finding["task_id"] not in parents_with_results:
            key = (finding["domain"], finding["title"], finding["statement"])
            published.setdefault(key, finding)
    findings = list(published.values())
    resolved = {item["finding_id"]: item for task_id, item in resolutions if task_id not in parents_with_results}

    coverage = []
    seen_questions = set()
    for domain, tasks in by_domain.items():
        current_tasks = [task for task in tasks if task["id"] not in parents_with_results]
        statuses = {task["status"] for task in current_tasks}
        status = next((value for value in ("failed", "needs_evidence", "completed") if value in statuses),
                      "not_checked")
        coverage.append({"domain": domain, "status": status, "tasks": tasks})
        if tasks:
            evidence_ids = {e["id"] for f in findings if f["domain"] == domain for e in f["evidence"]}
            evidence_ids.update(e["id"] for task in current_tasks for e in task.get("evidence", []))
            ctx.channel(domain, "done" if status == "completed" else status, len(evidence_ids))
        for task in current_tasks:
            for question in task_questions[task["id"]]:
                if question not in seen_questions:
                    seen_questions.add(question)
                    followups.append({"question": question, "target": task["id"], "importance": 1})

    ctx.tracer.node_end("finalize_assessment", started, {"findings": len(findings), "followups": len(followups)})
    return {"findings": findings, "followups": followups, "coverage": coverage,
            "resolved_findings": list(resolved.values())}
