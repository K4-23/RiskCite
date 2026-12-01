# 报告持久化与台账 diff
import json
import uuid
from datetime import datetime

from sqlalchemy import delete, select

from .models import FindingRow, LedgerDiffRow, Report, SessionLocal


def _finding_key(f: dict) -> tuple[str, str]:
    return (f.get("domain", ""), (f.get("title") or "").strip())


def compute_diff(new_findings: list[dict], old_findings: list[dict],
                 resolved_findings: list[dict] | None = None) -> dict:
    """新报告以可定位的整改证据确认解除；旧报告保留原有台账口径。"""
    new_map = {_finding_key(f): f for f in new_findings}
    old_map = {_finding_key(f): f for f in old_findings}
    added, resolved, changed, unreviewed = [], [], [], []
    resolutions = {item["finding_id"]: item["evidence"] for item in (resolved_findings or [])}
    for key, f in new_map.items():
        if key not in old_map:
            added.append({"domain": key[0], "title": key[1], "severity": f["severity"]})
        else:
            old = old_map[key]
            if old["severity"] != f["severity"] or set(old.get("obligations", [])) != set(f.get("obligations", [])):
                changed.append({"domain": key[0], "title": key[1],
                                "severity": f"{old['severity']} → {f['severity']}",
                                "obligations": f"{old.get('obligations', [])} → {f.get('obligations', [])}"})
    for key, f in old_map.items():
        if key not in new_map:
            entry = {"domain": key[0], "title": key[1], "severity": f["severity"]}
            evidence = resolutions.get(f.get("id"))
            if resolved_findings is None:
                resolved.append(entry)
            elif evidence:
                resolved.append({**entry, "evidence": evidence})
            else:
                unreviewed.append(entry)
    diff = {"added": added, "resolved": resolved, "changed": changed}
    if resolved_findings is not None:
        diff["unreviewed"] = unreviewed
    return diff


def _diff_section(diff: dict) -> str:
    lines = ["", "## 附录 C：与上次评估对比（台账）", ""]
    if not any(diff.values()):
        lines.append("- 与上次评估无变化")
        return "\n".join(lines)
    if diff["added"]:
        lines.append("**新增发现**：")
        lines += [f"- [{f['domain']}] {f['title']}（{f['severity']}）" for f in diff["added"]]
    if diff["changed"]:
        lines.append("**变化**：")
        lines += [f"- [{f['domain']}] {f['title']}：{f['severity']}｜违法情形：{f['obligations']}" for f in diff["changed"]]
    if diff["resolved"]:
        lines.append("**解除**：")
        for item in diff["resolved"]:
            lines.append(f"- [{item['domain']}] {item['title']}")
            for evidence in item.get("evidence", []):
                lines.append(f"  - {evidence['source']} · {evidence['locator']}：{evidence['text']}")
    if diff.get("unreviewed"):
        lines.append("**未复查**：")
        lines += [f"- [{f['domain']}] {f['title']}" for f in diff["unreviewed"]]
    return "\n".join(lines)


def _latest_report(session, company: str) -> Report | None:
    return session.scalars(
        select(Report).where(Report.company_name == company).order_by(Report.created_at.desc()).limit(1)
    ).first()


def _read_findings(session, report_id: str) -> list[dict]:
    rows = session.scalars(select(FindingRow).where(FindingRow.report_id == report_id))
    return [json.loads(row.finding_json) for row in rows]


def _comparison_findings(session, report: Report) -> list[dict]:
    return _read_findings(session, report.report_id) + json.loads(report.summary_json).get("unreviewedFindings", [])


def latest_findings(company: str) -> tuple[str | None, list[dict]]:
    with SessionLocal() as session:
        report = _latest_report(session, company)
        return (report.report_id, _comparison_findings(session, report)) if report else (None, [])


def save_report(result: dict) -> dict:
    """管线最终状态落库：报告 + 发现明细 + 与该企业上一次评估的台账差异。
    返回供接口响应的 {report_id, summary, diff, report_md, findings, followups}。"""
    report_id = f"R-{datetime.utcnow().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    company = result["profile"].get("companyName") or result["company_name"]
    resolved_findings = result.get("resolved_findings")

    with SessionLocal() as session:
        base_id = result.get("base_report_id")
        previous = session.get(Report, base_id) if base_id else None
        if "base_report_id" not in result:
            previous = _latest_report(session, company)
        old_findings = _comparison_findings(session, previous) if previous else []

        diff = compute_diff(result["findings"], old_findings, resolved_findings)
        report_md = result["report_md"]
        if previous and any(diff.values()):
            report_md += "\n" + _diff_section(diff)

        summary = {
            "companyName": company, "industry": result["profile"].get("industry", ""),
            "lifeStage": result["profile"].get("lifeStage", ""),
            "llmMode": result["llm_mode"], "channels": result.get("channels", []),
            "obligationViolations": sum(1 for r in result.get("compliance_results", []) if r.get("verdict") == "violation"),
            "obligationResults": result.get("compliance_results", []),
            "severityCounts": {
                "high": sum(1 for f in result["findings"] if f["severity"] == "high"),
                "medium": sum(1 for f in result["findings"] if f["severity"] == "medium"),
                "low": sum(1 for f in result["findings"] if f["severity"] == "low"),
            },
            "followupCount": len(result.get("followups", [])),
            "followups": result.get("followups", []),
            "degradation": result.get("degradation", []),
        }
        if "coverage" in result:
            unreviewed_keys = {_finding_key(f) for f in diff.get("unreviewed", [])}
            summary.update(architecture="multi-agent", coverage=result["coverage"],
                           resolvedFindings=resolved_findings or [],
                           unreviewedFindings=[{key: f.get(key, "") for key in
                                                ("id", "domain", "title", "statement", "severity")}
                                               for f in old_findings if _finding_key(f) in unreviewed_keys])
        session.add(Report(report_id=report_id, company_name=company,
                           life_stage=result["profile"].get("lifeStage", ""), llm_mode=result["llm_mode"],
                           summary_json=json.dumps(summary, ensure_ascii=False),
                           report_md=report_md))
        for f in result["findings"]:
            session.add(FindingRow(report_id=report_id, finding_json=json.dumps(f, ensure_ascii=False)))
        if previous:
            session.add(LedgerDiffRow(report_id=report_id, base_report_id=previous.report_id,
                                      diff_json=json.dumps(diff, ensure_ascii=False)))
        session.commit()

    return {"report_id": report_id, "summary": summary, "diff": diff,
            "report_md": report_md, "findings": result["findings"], "followups": result.get("followups", [])}


def list_reports() -> list[dict]:
    heavy = ("obligationResults", "followups", "degradation", "resolvedFindings", "unreviewedFindings")
    with SessionLocal() as session:
        rows = session.execute(select(Report).order_by(Report.created_at.desc())).scalars().all()
        summaries = []
        for row in rows:
            summary = {k: v for k, v in json.loads(row.summary_json).items() if k not in heavy}
            if "coverage" in summary:
                summary["coverage"] = [{"domain": item["domain"], "status": item["status"]}
                                       for item in summary["coverage"]]
            summaries.append({**summary, "report_id": row.report_id, "created_at": row.created_at.isoformat()})
        return summaries


def get_report(report_id: str) -> dict | None:
    with SessionLocal() as session:
        report = session.get(Report, report_id)
        if not report:
            return None
        findings = _read_findings(session, report_id)
        diff_row = session.get(LedgerDiffRow, report_id)
        return {
            "report_id": report_id,
            **json.loads(report.summary_json),
            "created_at": report.created_at.isoformat(),
            "findings": findings,
            "diff": json.loads(diff_row.diff_json) if diff_row else None,
        }


def get_report_markdown(report_id: str) -> str | None:
    with SessionLocal() as session:
        report = session.get(Report, report_id)
        return report.report_md if report else None


def delete_report(report_id: str) -> bool:
    with SessionLocal() as session:
        report = session.get(Report, report_id)
        if not report:
            return False
        session.execute(delete(FindingRow).where(FindingRow.report_id == report_id))
        session.execute(delete(LedgerDiffRow).where(LedgerDiffRow.report_id == report_id))
        session.execute(delete(LedgerDiffRow).where(LedgerDiffRow.base_report_id == report_id))
        session.delete(report)
        session.commit()
    return True
