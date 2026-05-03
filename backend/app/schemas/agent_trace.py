from typing import Literal, Optional

from pydantic import BaseModel, Field


AgentStepStatus = Literal["pending", "running", "success", "failed", "fallback"]


class AgentStepEvent(BaseModel):
    step_name: str
    agent_name: str
    status: AgentStepStatus = "pending"
    started_at: Optional[str] = None
    ended_at: Optional[str] = None
    duration_ms: Optional[int] = None
    input_summary: Optional[str] = None
    output_summary: Optional[str] = None
    error_summary: Optional[str] = None
    provider_used: Optional[str] = None
    model_used: Optional[str] = None


class AgentTrace(BaseModel):
    job_id: str
    events: list[AgentStepEvent] = Field(default_factory=list)
    started_at: Optional[str] = None
    updated_at: Optional[str] = None
    total_duration_ms: int = 0


class OptimizationMetrics(BaseModel):
    files_scanned: int = 0
    screens_detected: int = 0
    models_detected: int = 0
    endpoints_detected: int = 0
    dependencies_detected: int = 0
    kmp_candidates_count: int = 0
    generated_files_count: int = 0
    unsupported_features_count: int = 0
    human_intervention_count: int = 0
    screen_coverage_score: float = 0.0
    model_coverage_score: float = 0.0
    api_coverage_score: float = 0.0
    parity_score: float = 0.0
    total_runtime_ms: int = 0
    build_checks_count: int = 0
    build_failures_count: int = 0
    repair_attempts_count: int = 0
