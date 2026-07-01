from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, HttpUrl

ProjectStatus = Literal[
    "draft",
    "intake",
    "awaiting_research_approval",
    "research_scope_approved",
    "researching",
    "awaiting_experiment_approval",
    "experimenting",
    "awaiting_final_approval",
    "reporting",
    "completed",
    "archived",
    "cancelled",
    "failed"
]

class IdeaSubmission(BaseModel):
    idea_name: str = Field(min_length=3, max_length=160)
    problem_statement: str = Field(min_length=20)
    proposed_solution: str = Field(min_length=20)
    target_users: list[str] = Field(min_length=1)
    geography: str = "unspecified"
    current_alternatives: list[str] = Field(default_factory=list)
    revenue_hypothesis: str = "unknown"
    constraints: list[str] = Field(default_factory=list)
    owner_id: str | None = None

class ApprovalDecision(BaseModel):
    checkpoint_id: str
    decision: Literal["approved", "rejected", "changes_requested"]
    reviewer_id: str = Field(min_length=1)
    notes: str = ""
    decision_payload: dict[str, Any] = Field(default_factory=dict)

class SourceItem(BaseModel):
    title: str
    url: HttpUrl
    content: str = ""
    score: float | None = None
    published_date: str | None = None

class ResearchFindingItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim: str
    evidence: list[str] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)
    implication: str = ""
    evidence_strength: Literal[
        "strong",
        "moderate",
        "weak",
        "insufficient"
    ] = "insufficient"
    limitations: list[str] = Field(default_factory=list)


class AgentFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: str
    status: Literal["completed", "blocked", "failed", "escalated"]
    summary: str
    findings: list[ResearchFindingItem] = Field(default_factory=list)
    evidence_gaps: list[str] = Field(default_factory=list)
    counterevidence: list[str] = Field(default_factory=list)
    confidence: int = Field(ge=0, le=100)
    citations: list[str] = Field(default_factory=list)

class ProjectResponse(BaseModel):
    project_id: str
    idea_name: str
    status: ProjectStatus
    stage: str
    created_at: datetime | None = None
