# LangGraph 管线装配
import uuid

from langgraph.graph import END, START, StateGraph

from ..core.config import settings
from .trace import RunTracer
from .agents import run_assessment_agents
from .compose import compose_report
from .nodes.cases import case_analysis
from .nodes.entry import entry_analysis
from .nodes.finalize import finalize_assessment
from .state import PipelineState

STAGES = {
    "entry_analysis": ("画像分析", 20),
    "run_assessment_agents": ("专项核查", 35),
    "finalize_assessment": ("证据核验", 80),
    "case_analysis": ("案例对照", 90),
    "compose_report": ("报告成文", 95),
}


class PipelineContext:
    """贯穿整个管线的运行期上下文：轨迹记录器、证据网关与进度回调（经 RunnableConfig 传入各节点）。"""

    def __init__(self, tracer: RunTracer, on_stage=None, on_channel=None, material_index=None):
        from .evidence_gateway import EvidenceGateway
        self.tracer = tracer
        self.settings = settings
        self.on_stage = on_stage
        self.on_channel = on_channel
        self.gateway = EvidenceGateway(tracer.run_id, tracer, material_index)

    def stage(self, node: str) -> None:
        if self.on_stage and node in STAGES:
            self.on_stage(STAGES[node][0], STAGES[node][1])

    def channel(self, channel_id: str, status: str, evidence: int = 0) -> None:
        if self.on_channel:
            self.on_channel(channel_id, status, evidence)


async def _compose_report(state, config):
    config["configurable"]["ctx"].stage("compose_report")
    return {"report_md": compose_report(state)}


async def _prepare_assessment(state, ctx):
    from ..store.reports import latest_findings

    result = await entry_analysis(state, ctx)
    company_name = result["profile"]["companyName"]
    if company_name == "未命名企业":
        return result
    report_id, findings = latest_findings(company_name)
    return {**result, "base_report_id": report_id, "historical_findings": findings}


def build_graph():
    graph = StateGraph(PipelineState)

    def wrapped(node_fn, node_name):
        async def runner(state, config):
            config["configurable"]["ctx"].stage(node_name)
            return await node_fn(state, config["configurable"]["ctx"])
        return runner

    graph.add_node("entry_analysis", wrapped(_prepare_assessment, "entry_analysis"))
    graph.add_node("run_assessment_agents", wrapped(run_assessment_agents, "run_assessment_agents"))
    graph.add_node("finalize_assessment", wrapped(finalize_assessment, "finalize_assessment"))
    graph.add_node("case_analysis", wrapped(case_analysis, "case_analysis"))
    graph.add_node("compose_report", _compose_report)
    graph.add_edge(START, "entry_analysis")
    graph.add_edge("entry_analysis", "run_assessment_agents")
    graph.add_edge("run_assessment_agents", "finalize_assessment")
    graph.add_edge("finalize_assessment", "case_analysis")
    graph.add_edge("case_analysis", "compose_report")
    graph.add_edge("compose_report", END)
    return graph.compile()


_GRAPH = build_graph()


async def run_pipeline(company_name: str, material_text: str, on_stage=None, on_channel=None,
                       *, material_index=None, required_domains: list[str] | None = None) -> dict:
    """执行一次评估，返回最终状态（含 report_md / findings / followups）。"""
    from ..core.llm import llm_configured
    from ..rag.materials import MaterialIndex

    run_id = uuid.uuid4().hex[:16]
    llm_mode = "llm" if llm_configured() else "rule-fallback"
    tracer = RunTracer(run_id, settings.logs_path, llm_mode)
    if material_index is None:
        material_index = MaterialIndex([{"text": material_text, "source": "企业材料", "locator": "提取文本"}])
    ctx = PipelineContext(tracer, on_stage, on_channel, material_index)

    initial = {
        "run_id": run_id, "company_name": company_name,
        "material_text": material_text,
        "required_domains": required_domains or [],
        "llm_mode": llm_mode, "degradation": [], "base_report_id": None,
    }
    result = await _GRAPH.ainvoke(initial, config={"configurable": {"ctx": ctx}})
    return result
