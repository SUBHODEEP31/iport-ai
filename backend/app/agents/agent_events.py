from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field


class AgentToolStep(BaseModel):
    order: int
    step_name: str
    tool_name: str
    reason: str
    risk_level: Literal["safe", "medium", "high"]
    requires_human_approval: bool = False
    category: str | None = None


class AgentExecutionPlan(BaseModel):
    plan_name: str = "analyze_plan_generate_verify_report"
    steps: list[AgentToolStep] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
