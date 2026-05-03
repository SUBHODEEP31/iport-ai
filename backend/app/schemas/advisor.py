from pydantic import BaseModel, Field


class MigrationAdvisorItem(BaseModel):
    title: str
    status: str
    severity: str = "low"
    source_evidence: list[str] = Field(default_factory=list)
    generated_evidence: list[str] = Field(default_factory=list)
    reason: str = ""
    suggested_fix: str = ""
    related_files: list[str] = Field(default_factory=list)


class MigrationAdvisorReport(BaseModel):
    completed_items: list[MigrationAdvisorItem] = Field(default_factory=list)
    incomplete_items: list[MigrationAdvisorItem] = Field(default_factory=list)
    failed_items: list[MigrationAdvisorItem] = Field(default_factory=list)
    manual_intervention_items: list[MigrationAdvisorItem] = Field(default_factory=list)
    suggested_next_actions: list[str] = Field(default_factory=list)
    confidence_summary: str = ""
    mode_specific_guidance: str = ""
    evidence: list[str] = Field(default_factory=list)
