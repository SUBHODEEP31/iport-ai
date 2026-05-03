from pydantic import BaseModel, Field


class HallucinationRiskItem(BaseModel):
    item_type: str
    name: str
    reason: str
    severity: str = "warning"


class HallucinationGuardReport(BaseModel):
    risk_items: list[HallucinationRiskItem] = Field(default_factory=list)
    evidence_backed_items: list[str] = Field(default_factory=list)
    unsupported_features_covered: list[str] = Field(default_factory=list)
    unsupported_features_missing: list[str] = Field(default_factory=list)
    hallucination_risk_score: float = Field(default=0.0, ge=0.0, le=1.0)
    summary: str = ""


class MigrationQualityScore(BaseModel):
    feature_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    screen_coverage: float = Field(ge=0.0, le=1.0)
    model_coverage: float = Field(ge=0.0, le=1.0)
    api_coverage: float = Field(ge=0.0, le=1.0)
    ui_parity_estimate: float = Field(default=0.0, ge=0.0, le=1.0)
    kmp_candidate_quality: float = Field(ge=0.0, le=1.0)
    generated_file_coverage: float = Field(ge=0.0, le=1.0)
    build_readiness: float = Field(default=0.0, ge=0.0, le=1.0)
    build_readiness_score: float = Field(ge=0.0, le=1.0)
    hallucination_risk_score: float = Field(ge=0.0, le=1.0)
    human_intervention_count: int = Field(ge=0)
    overall_score: float = Field(ge=0.0, le=1.0)
