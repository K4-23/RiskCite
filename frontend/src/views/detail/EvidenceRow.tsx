import { GRADE_TEXT } from "../../lib/constants";
import { sourceUrl } from "../../lib/format";
import type { Evidence } from "../../lib/types";

export default function EvidenceRow({ evidence }: { evidence: Evidence }) {
  const { kind, source, article, locator, version, effective_date, official_url } = evidence;
  const sourceLabel = kind === "material" ? "企业材料" : kind === "law" ? "法规原文" : "来源";
  const reference = [...new Set([source, article, locator, version, effective_date && `生效 ${effective_date}`].filter(Boolean))].join(" · ");
  const url = sourceUrl(official_url);
  const grade = evidence.gap_check ? "L3" : evidence.grade || "L3";

  return (
    <div className="evidence-row">
      <div className="evidence-head">
        <span className={"grade-badge grade-" + grade}>
          {evidence.gap_check ? "材料核对 · 未见相关描述" : GRADE_TEXT[grade] || grade}
        </span>
        {!evidence.gap_check && (reference || url) ? (
          <span className="evidence-source">
            {reference ? `${sourceLabel}：${reference}` : null}
            {url ? <a href={url} target="_blank" rel="noreferrer">官方出处</a> : null}
          </span>
        ) : null}
        {evidence.demoted_from ? <span className="tag warn">自报 L1 已降级</span> : null}
      </div>
      <div className="evidence-text">{evidence.text}</div>
    </div>
  );
}
