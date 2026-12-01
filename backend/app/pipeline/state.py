# 管线状态字段声明
from typing import TypedDict


class PipelineState(TypedDict, total=False):
    # 评估输入
    run_id: str
    company_name: str
    material_text: str
    llm_mode: str            # "llm" | "rule-fallback"
    degradation: list[str]   # 降级原因
    required_domains: list[str]

    # 入口分析产出
    profile: dict            # 企业画像

    # 各节点产出
    historical_findings: list[dict] # 上次评估中供复查的发现
    base_report_id: str | None      # 本次复查的基准报告
    channels: list[str]             # 实际分派的风险域 ID
    tasks: list[dict]               # 专项核查任务与结果
    coverage: list[dict]            # 各风险域的实际核查状态
    resolved_findings: list[dict]   # 有整改证据的历史发现
    findings: list[dict]            # 发现单
    cases: list[dict]               # 案例对照
    followups: list[dict]           # 追问清单
    report_md: str                  # 报告 Markdown
