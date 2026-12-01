// 后端数据结构

export interface Evidence {
  id?: string;
  text: string;
  grade?: string;
  source?: string | null;
  article?: string | null;
  kind?: "material" | "law";
  locator?: string;
  version?: string;
  effective_date?: string;
  official_url?: string;
  demoted_from?: string;
  gap_check?: boolean;
}

export interface Finding {
  id: string;
  domain: string;
  title: string;
  statement?: string;
  severity: string;
  severity_reason?: string;
  evidence: Evidence[];
  obligations?: string[];
  /** 违法情形核查结论：violation（确认违法）| suspect（疑似）——决定列表徽标与报告标签 */
  obligation_verdict?: string;
  recommendation?: string;
  review?: { verdict?: string; comment?: string };
  fallback?: boolean;
}

export interface ObligationResult {
  id: string;
  domain?: string;
  obligation: string;
  question?: string;
  document?: string;
  article?: string;
  verdict: string;
  evidence?: string;
}

export type CoverageStatus = "completed" | "needs_evidence" | "not_checked" | "failed";

export interface Coverage {
  domain: string;
  status: CoverageStatus;
  tasks?: { id: string; question: string; status: CoverageStatus; evidence?: Evidence[] }[];
}

interface ReportChange {
  domain: string;
  title: string;
  severity: string;
  evidence?: Evidence[];
}

export interface ReportDiff {
  added?: ReportChange[];
  changed?: ReportChange[];
  resolved?: ReportChange[];
  unreviewed?: ReportChange[];
}

export interface ReportSummary {
  report_id: string;
  companyName?: string;
  created_at: string;
  lifeStage?: string;
  severityCounts?: Record<string, number>;
  obligationViolations?: number;
  llmMode?: "llm" | "rule-fallback";
  coverage?: Coverage[];
}

export interface ReportDetail extends ReportSummary {
  findings: Finding[];
  followups: { question: string; target?: string; importance?: number }[];
  obligationResults?: ObligationResult[];
  channels?: string[];
  degradation?: string[];
}

export interface Job {
  job_id: string;
  status: string;
  stage: string;
  progress: number;
  error?: string;
  report_id?: string;
  /** 已分派的风险域与实时状态，未分派的风险域省略。 */
  channels?: Record<string, { status: string; evidence?: number }>;
}

export interface Health {
  llm?: { model?: string; configured?: boolean };
  embedding?: { model?: string; available?: boolean };
  reranker?: { model?: string; configured?: boolean };
}

export interface KbSource {
  source_id: string;
  kb: string;
  domain?: string;
  original_name: string;
  chunk_count?: number;
  year?: string;
  outcome?: string;
  created_at?: string;
  version?: string;
  effective_date?: string;
  official_url?: string;
}
