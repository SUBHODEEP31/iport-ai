from pydantic import BaseModel, Field


class AgentContext(BaseModel):
    job_id: str | None = None
    source_type: str | None = None
    target: str | None = None
    ai_mode: str | None = None
    available_artifacts: list[str] = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)
    notes: str | None = None
