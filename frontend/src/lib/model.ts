// 报告数据整理：排序、证据映射、台账统计
import { SEVERITY_COLOR } from "./constants";
import type { Finding, ReportSummary } from "./types";

/** 严重度 → CSS 色系（red/yellow/green），未知按低风险处理。 */
export function severityColor(severity: string): string {
  return SEVERITY_COLOR[severity] || "green";
}

/** 各严重度发现条数统计（只认 high/medium/low）。 */
export function findingCounts(findings: Finding[]) {
  const counts = { high: 0, medium: 0, low: 0 };
  for (const finding of findings || []) {
    if (counts[finding.severity] != null) counts[finding.severity] += 1;
  }
  return counts;
}

/** 记录的最高严重度。没有发现的报告不显示风险等级。 */
export function topSeverity(summary: ReportSummary): string | null {
  const counts = summary.severityCounts || {};
  if ((counts.high || 0) > 0) return "high";
  if ((counts.medium || 0) > 0) return "medium";
  return (counts.low || 0) > 0 ? "low" : null;
}

export function emptyFindingLabel(report: ReportSummary): string {
  if (!report.coverage) return "无发现";
  if (report.coverage.some((item) => item.status === "needs_evidence")) return "待补材料";
  if (report.coverage.some((item) => item.status === "failed")) return "核查未完成";
  if (report.coverage.some((item) => item.status === "completed")) return "已核查范围无发现";
  return "未核查";
}

/** 发现按严重度降序排序（高→中→低），返回新数组不改动原列表。 */
export function sortFindings(findings: Finding[]): Finding[] {
  const order: Record<string, number> = { high: 0, medium: 1, low: 2 };
  return [...(findings || [])].sort((a, b) => (order[a.severity] ?? 3) - (order[b.severity] ?? 3));
}

/** 报告的最高严重度发现（排序后第一条），无发现返回 null。 */
export function topFinding(report: { findings: Finding[] }): Finding | null {
  return sortFindings(report.findings)[0] || null;
}
