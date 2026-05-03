from datetime import UTC, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


BuildCheckStatus = Literal[
    "passed",
    "failed",
    "skipped",
    "structural_only",
    "skipped_platform_unavailable",
    "requires_manual_action",
]


class ToolchainStatus(BaseModel):
    os_name: str = "unknown"
    os_raw: str = ""
    architecture: str = ""
    python_version: str = ""
    is_windows: bool = False
    is_macos: bool = False
    is_linux: bool = False
    git_available: bool = False
    java_available: bool = False
    gradle_available: bool = False
    xcodebuild_available: bool = False
    xcrun_available: bool = False
    ios_simulator_available: bool = False
    android_build_possible: bool = False
    ios_build_possible: bool = False
    kmp_build_possible: bool = False
    warnings: list[str] = Field(default_factory=list)
    detected_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class BuildCheck(BaseModel):
    name: str
    target: str
    status: BuildCheckStatus
    message: str
    file_path: Optional[str] = None
    command: Optional[str] = None
    stdout_tail: Optional[str] = None
    stderr_tail: Optional[str] = None
    duration_ms: Optional[int] = None


class RepairAttempt(BaseModel):
    attempt_number: int
    status: Literal["success", "failed", "skipped"]
    error_summary: Optional[str] = None
    files_modified: list[str] = Field(default_factory=list)
    errors_fixed: list[str] = Field(default_factory=list)
    model_provider: Optional[str] = None
    model_used: Optional[str] = None
    message: str = ""


class RepairReport(BaseModel):
    enabled: bool = False
    attempts: list[RepairAttempt] = Field(default_factory=list)
    final_status: Literal["success", "failed", "skipped"] = "skipped"
    remaining_errors: list[str] = Field(default_factory=list)
    human_intervention_required: list[str] = Field(default_factory=list)


class BuildVerificationReport(BaseModel):
    job_id: str
    overall_status: Literal["passed", "failed", "partial", "skipped", "structural_only"]
    artifact_status: Literal["BUILDABLE", "PREVIEW_ONLY", "FAILED", "MAPPING_ONLY"] = "PREVIEW_ONLY"
    artifact_status_reason: str = ""
    os_name: str
    target_platforms_checked: list[str] = Field(default_factory=list)
    swiftui_status: str = "skipped"
    kotlin_status: str = "skipped"
    kmp_status: str = "skipped"
    checks: list[BuildCheck] = Field(default_factory=list)
    xcode_available: bool = False
    simulator_available: bool = False
    build_commands_enabled: bool = False
    self_repair_enabled: bool = False
    repair_attempts_used: int = 0
    human_message: str = ""
    requires_human_action: bool = False
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    screenshot_path: Optional[str] = None
