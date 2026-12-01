// 新建评估弹窗：表单、管线进度、完成面板
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { Job } from "../lib/types";
import { CHANNELS } from "../lib/constants";

type Stage = "form" | "running" | "done";

const ROLE_STATUS: Record<string, string> = {
  pending: "已分派",
  running: "核查中",
  done: "已核查",
  needs_evidence: "待补材料",
  failed: "核查失败",
};

export default function NewAssessmentModal({
  onClose,
  onFinished,
  toast,
}: {
  onClose: () => void;
  onFinished: (reportId: string) => void;
  toast: (msg: string) => void;
}) {
  const [stage, setStage] = useState<Stage>("form");
  const [file, setFile] = useState<File | null>(null);
  const [companyName, setCompanyName] = useState("");
  const [jobId, setJobId] = useState<string | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [progressError, setProgressError] = useState("");

  useEffect(() => {
    if (!jobId) return;
    const request = new AbortController();
    let timer: number | undefined;
    const poll = async () => {
      try {
        const payload: Job = await api(`/api/jobs/${jobId}`, { signal: request.signal });
        if (request.signal.aborted) return;
        setJob(payload);
        setProgressError("");
        if (payload.status === "done") {
          setStage("done");
          return;
        }
        if (payload.status === "failed" || payload.status === "interrupted") {
          setJobId(null);
          setStage("form");
          toast(payload.error || "评估失败，请重试");
          return;
        }
      } catch (error: unknown) {
        if (request.signal.aborted) return;
        if (error instanceof Error && "status" in error && error.status === 404) {
          setJobId(null);
          setStage("form");
          toast(error.message);
          return;
        }
        setProgressError("暂时无法获取进度，正在重试");
      }
      timer = window.setTimeout(poll, 700);
    };
    void poll();
    return () => {
      request.abort();
      window.clearTimeout(timer);
    };
  }, [jobId, toast]);

  const startAnalysis = async () => {
    if (!file) {
      toast("请先选择企业材料文件");
      return;
    }
    const form = new FormData();
    form.append("company_name", companyName.trim());
    form.append("sync", "0");
    form.append("files", file);
    setStage("running");
    setJob(null);
    setProgressError("");
    try {
      const payload = await api("/api/analyze", { method: "POST", body: form });
      setJobId(payload.job_id);
    } catch (error: any) {
      setStage("form");
      toast(error.message);
    }
  };

  return (
    <div className="modal-backdrop">
      <div className="modal">
        <div className="modal-head">
          <div>
            <h2>{stage === "running" ? "评估进行中" : stage === "done" ? "评估完成" : "新建评估"}</h2>
          </div>
          <button className="icon-btn" aria-label="关闭" onClick={onClose}>×</button>
        </div>

        {stage === "form" && (
          <div>
            <div className="form-section">
              <div className="form-label">企业名称 <em>（选填）</em></div>
              <input value={companyName} onChange={(e) => setCompanyName(e.target.value)} type="text" placeholder="例：某某科技有限公司" />
            </div>
            <div className="form-section">
              <div className="form-label">企业材料</div>
              <label className={"drop-zone" + (file ? " has-file" : "")}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => { e.preventDefault(); const dropped = e.dataTransfer.files?.[0]; if (dropped) setFile(dropped); }}>
                <input type="file" accept=".pdf,.docx,.xlsx,.txt,.md,.markdown,.csv,.json,.log" hidden
                  onChange={(e) => setFile(e.target.files?.[0] || null)} />
                <div className="drop-inner">
                  <svg viewBox="0 0 24 24" width="28" height="28"><path d="M12 16V4M7 9l5-5 5 5" /><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" /></svg>
                  <div className="drop-title">{file ? file.name : "拖入文件，或点击选择"}</div>
                  <div className="drop-hint">Word / Excel / PDF / TXT / MD / CSV，≤ 50MB</div>
                </div>
              </label>
            </div>
            <div className="modal-actions">
              <button className="btn btn-primary btn-lg" onClick={startAnalysis}>开始评估</button>
            </div>
          </div>
        )}

        {stage === "running" && (
          <div id="analysisStageRunning">
            <div className="analysis-progress-head" aria-live="polite">
              <div className="analysis-progress-state">{job?.stage || "正在提交企业材料"}</div>
              {job ? <span className="analysis-progress-sub">{job.progress}%</span> : null}
            </div>
            <progress className="analysis-progress-track" max={100} value={job?.progress} aria-label="评估进度" />
            {progressError ? <p className="analysis-progress-sub" role="status">{progressError}</p> : null}
            <div className="role-grid">
              {CHANNELS.map((channel) => {
                const status = job?.channels?.[channel.id]?.status;
                const label = status ? ROLE_STATUS[status] || "已分派" : "未选中";
                return (
                  <div className={"role-row " + (status || "")} key={channel.id}>
                    <div className="role-name">{channel.name}</div>
                    <div className="role-state"><span className="state-dot" aria-hidden="true"></span>{label}</div>
                  </div>
                );
              })}
            </div>
            <div className="modal-actions">
              <button className="btn" onClick={onClose}>返回工作台</button>
            </div>
          </div>
        )}

        {stage === "done" && (
          <div id="analysisStageDone">
            <div className="done-box">
              <div className="done-icon">✓</div>
              <div className="done-title">评估完成</div>
              <div className="done-sub">报告已生成，可以查看了</div>
              <div className="done-actions">
                <button className="btn" onClick={onClose}>稍后查看</button>
                <button className="btn btn-primary" onClick={() => {
                  if (job?.report_id) onFinished(job.report_id);
                  else onClose();
                }}>查看报告</button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
