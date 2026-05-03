from enum import StrEnum
from typing import Optional

from pydantic import BaseModel, Field


class SourceInputType(StrEnum):
    github_url = "github_url"
    zip_path = "zip_path"
    local_path = "local_path"


class MigrationTarget(StrEnum):
    android_to_swiftui = "android_to_swiftui"
    ios_to_compose = "ios_to_compose"
    flutter_to_swiftui = "flutter_to_swiftui"
    flutter_to_compose = "flutter_to_compose"
    kmp_helper_only = "kmp_helper_only"
    hybrid_swiftui_kmp = "hybrid_swiftui_kmp"
    # Legacy API values kept for saved jobs and older clients.
    ios_swiftui = "ios_swiftui"
    android_kotlin = "android_kotlin"
    flutter_to_ios = "flutter_to_ios"
    flutter_to_android = "flutter_to_android"
    kmp_helper = "kmp_helper"


class JobStatus(StrEnum):
    created = "created"
    analyzed = "analyzed"
    planned = "planned"
    generated = "generated"
    failed = "failed"


class JobInput(BaseModel):
    source_type: SourceInputType
    source_location: str = Field(min_length=1)
    screenshots: list[str] = Field(default_factory=list)
    target: MigrationTarget
    notes: Optional[str] = None
    force_refresh: bool = False


class JobActionInput(JobInput):
    job_id: Optional[str] = None


class JobRecord(BaseModel):
    job_id: str
    status: JobStatus
    input: JobInput
    output_dir: str
    message: str = ""
    original_source_location: Optional[str] = None
    resolved_source_path: Optional[str] = None
    ingestion_method: Optional[str] = None
    clone_status: Optional[str] = None
    clone_error: Optional[str] = None
    ai_mode_used: str = "deterministic"
    ai_status: str = "not_requested"
    ai_error: Optional[str] = None
    ai_mode_requested: str = "off"
    ai_provider_primary: str = "deterministic"
    ai_provider_used: str = "deterministic"
    ai_model_used: str = "deterministic"
    ai_planner_status: str = "skipped"
    ai_kmp_status: str = "skipped"
    ai_report_status: str = "skipped"
    ai_fallback_chain: list[str] = Field(default_factory=list)
    ai_error_summary: Optional[str] = None
    build_verification_status: str = "skipped"
    ios_build_status: str = "skipped"
    android_build_status: str = "skipped"
    kmp_build_status: str = "skipped"
    self_repair_status: str = "skipped"
    repair_attempts_used: int = 0
