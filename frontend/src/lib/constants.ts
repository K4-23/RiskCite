// 展示常量：严重度、证据等级、风险域与核查状态
import type { CoverageStatus } from "./types";

export const SEVERITY_TEXT: Record<string, string> = { high: "高风险", medium: "中风险", low: "低风险" };
export const SEVERITY_COLOR: Record<string, string> = { high: "red", medium: "yellow", low: "green" };

export const GRADE_TEXT: Record<string, string> = { L1: "L1 原文核验", L2: "L2 间接佐证", L3: "L3 待核查" };
export const VERDICT_TEXT: Record<string, string> = { pass: "通过", needEvidence: "证据不足", misjudged: "判断不当" };

export const CHANNELS = [
  { id: "tech", name: "技术与研发" },
  { id: "algorithm", name: "算法与模型" },
  { id: "dataCompliance", name: "数据合规与隐私" },
  { id: "cyber", name: "网络安全与系统" },
  { id: "ip", name: "知识产权" },
  { id: "commercial", name: "商业化与市场" },
  { id: "finance", name: "融资与现金流" },
  { id: "supplyChain", name: "供应链与地缘" },
  { id: "ethics", name: "伦理与治理" },
  { id: "talent", name: "组织与人才" },
];

// 风险域选项
export const RISK_DOMAIN_OPTIONS = CHANNELS.map((c) => c.name);

export function riskDomainName(id: string) {
  return CHANNELS.find((channel) => channel.id === id)?.name || id;
}

export const COVERAGE_STATUS: Record<CoverageStatus, { label: string; color: string }> = {
  completed: { label: "已核查", color: "green" },
  needs_evidence: { label: "待补材料", color: "yellow" },
  not_checked: { label: "未核查", color: "" },
  failed: { label: "核查失败", color: "red" },
};
