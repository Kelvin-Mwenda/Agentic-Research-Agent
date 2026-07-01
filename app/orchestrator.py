from typing import Any, TypedDict
from langgraph.graph import StateGraph, START, END
from .agents import run_parallel_research

class ResearchState(TypedDict, total=False):
    project_id: str
    idea: dict[str, Any]
    findings: dict[str, Any]
    audit: dict[str, Any]
    decision: dict[str, Any]

def intake_node(state: ResearchState) -> dict[str, Any]:
    idea = state["idea"]
    assumptions = [
        "The target user experiences the stated problem frequently.",
        "The target user will switch from current alternatives.",
        "The target user will pay enough for a sustainable business model."
    ]
    return {"findings": {"intake_agent": {"idea_brief": idea, "assumptions": assumptions}}}

async def research_node(state: ResearchState) -> dict[str, Any]:
    findings = await run_parallel_research(state["idea"])
    out = dict(state.get("findings", {}))
    out.update({f.agent_id: f.model_dump() for f in findings})
    return {"findings": out}

def devil_advocate_node(state: ResearchState) -> dict[str, Any]:
    gaps = []
    for finding in state.get("findings", {}).values():
        gaps.extend(finding.get("evidence_gaps", []))
    return {"audit": {"devils_advocate": {
        "status": "needs_human_or_live_model_review" if gaps else "complete",
        "fatal_questions": [
            "What evidence would prove the problem is too weak or infrequent?",
            "What if the current alternative is already good enough?",
            "What if users say they like it but do not pay?"
        ],
        "evidence_gaps": sorted(set(gaps))
    }}}

def audit_node(state: ResearchState) -> dict[str, Any]:
    findings = state.get("findings", {})
    blocked = [aid for aid, f in findings.items() if f.get("status") != "completed"]
    cited = sum(len(f.get("citations", [])) for f in findings.values())
    return {"audit": {**state.get("audit", {}), "evidence_audit": {
        "status": "blocked" if blocked else "complete",
        "blocked_agents": blocked,
        "citation_count": cited,
        "hard_gate": "all core research agents must be completed with citations"
    }}}

def decision_node(state: ResearchState) -> dict[str, Any]:
    audit = state.get("audit", {}).get("evidence_audit", {})
    if audit.get("status") != "complete":
        decision = {"recommendation": "further_research_required", "reason": "Evidence gate failed.", "confidence": 0}
    else:
        decision = {"recommendation": "requires_human_scoring", "reason": "Evidence package is ready for scorecard and human review.", "confidence": 50}
    return {"decision": decision}

def build_graph():
    graph = StateGraph(ResearchState)
    graph.add_node("intake", intake_node)
    graph.add_node("research", research_node)
    graph.add_node("devils_advocate", devil_advocate_node)
    graph.add_node("audit", audit_node)
    graph.add_node("decision", decision_node)
    graph.add_edge(START, "intake")
    graph.add_edge("intake", "research")
    graph.add_edge("research", "devils_advocate")
    graph.add_edge("devils_advocate", "audit")
    graph.add_edge("audit", "decision")
    graph.add_edge("decision", END)
    return graph.compile()

GRAPH = build_graph()

async def execute(project_id: str, idea: dict[str, Any]) -> dict[str, Any]:
    return await GRAPH.ainvoke(
    {
        "project_id": project_id,
        "idea": idea,
    }
)