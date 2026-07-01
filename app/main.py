from fastapi import FastAPI, HTTPException
from .schemas import IdeaSubmission, ApprovalDecision, ProjectResponse
from . import repository
from .orchestrator import execute

app = FastAPI(title="Agentic Research & Validation API", version="1.0.0")

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/v1/projects", response_model=ProjectResponse, status_code=201)
def create_project(idea: IdeaSubmission):
    project = repository.create_project(idea.model_dump())
    repository.insert_event(project["project_id"], "idea.submitted", "intake_agent", idea.model_dump(), f"idea.submitted:{project['project_id']}")
    return project

@app.get("/v1/projects/{project_id}")
def get_project(project_id: str):
    project = repository.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    project["agent_runs"] = repository.list_agent_runs(project_id)
    return project

@app.post("/v1/projects/{project_id}/run")
async def run_research(project_id: str):
    project = repository.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    repository.set_project_status(project_id, "researching", "research")
    result = await execute(project_id, project["idea_payload"])
    for agent_id, output in result.get("findings", {}).items():
        repository.save_agent_run(project_id, agent_id, output.get("status", "completed"), project["idea_payload"], output)
    audit = result.get("audit", {})
    decision = result.get("decision", {})
    status = "awaiting_research_approval" if audit.get("evidence_audit", {}).get("status") == "blocked" else "awaiting_final_approval"
    repository.set_project_status(project_id, status, "human_review", {"audit": audit, "decision": decision})
    repository.create_approval(project_id, "research_scope_approval" if status == "awaiting_research_approval" else "final_recommendation_approval")
    repository.insert_event(project_id, "research.completed", "orchestrator_agent", result, f"research.completed:{project_id}")
    return {"project_id": project_id, "status": status, "result": result}

@app.post("/v1/projects/{project_id}/approvals")
def submit_approval(project_id: str, decision: ApprovalDecision):
    project = repository.get_project(project_id)

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    current_status = project["status"]

    expected_checkpoint_by_status = {
        "awaiting_research_approval": "research_scope_approval",
        "awaiting_final_approval": "final_recommendation_approval",
    }

    expected_checkpoint = expected_checkpoint_by_status.get(current_status)

    if not expected_checkpoint:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Project cannot accept an approval while status is "
                f"'{current_status}'."
            ),
        )

    if decision.checkpoint_id != expected_checkpoint:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Expected checkpoint '{expected_checkpoint}', but received "
                f"'{decision.checkpoint_id}'."
            ),
        )

    approval = repository.latest_approval(project_id, decision.checkpoint_id)

    if not approval:
        raise HTTPException(
            status_code=409,
            detail="No pending approval checkpoint exists for this project.",
        )

    if approval["status"] != "pending":
        raise HTTPException(
            status_code=409,
            detail=f"This approval has already been decided as '{approval['status']}'.",
        )

    repository.decide_approval(
        project_id,
        decision.checkpoint_id,
        decision.decision,
        decision.reviewer_id,
        decision.notes,
        decision.decision_payload,
    )

    approval_state = {
        "approval": {
            "checkpoint_id": decision.checkpoint_id,
            "decision": decision.decision,
            "reviewer_id": decision.reviewer_id,
            "notes": decision.notes,
            "decision_payload": decision.decision_payload,
        }
    }

    if decision.checkpoint_id == "research_scope_approval":
        if decision.decision == "approved":
            next_status = "research_scope_approved"
            next_stage = "research_scope_approved"
            next_action = (
                "Configure live research providers, then run "
                "POST /v1/projects/{project_id}/run."
            )

        elif decision.decision == "changes_requested":
            next_status = "intake"
            next_stage = "research_scope_revisions_requested"
            next_action = "Revise the idea brief, assumptions, or research scope."

        else:
            next_status = "cancelled"
            next_stage = "research_scope_rejected"
            next_action = "Project was stopped by the reviewer."

    else:  # final_recommendation_approval
        if decision.decision == "approved":
            next_status = "reporting"
            next_stage = "documentation"
            next_action = "Generate and approve the final research documents."

        elif decision.decision == "changes_requested":
            next_status = "researching"
            next_stage = "final_recommendation_revisions_requested"
            next_action = "Address requested evidence gaps and rerun validation."

        else:
            next_status = "archived"
            next_stage = "final_recommendation_rejected"
            next_action = "Archive the decision and preserve lessons learned."

    repository.set_project_status(
        project_id,
        next_status,
        next_stage,
        approval_state,
    )

    repository.insert_event(
        project_id,
        "human.approval_received",
        "human",
        decision.model_dump(),
        (
            f"approval:{project_id}:{decision.checkpoint_id}:"
            f"{decision.reviewer_id}:{decision.decision}"
        ),
    )

    return {
        "project_id": project_id,
        "status": next_status,
        "stage": next_stage,
        "next_action": next_action,
    }