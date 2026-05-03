from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
import re
from time import perf_counter
from typing import Iterator

from app.schemas.agent_trace import AgentStepEvent, AgentTrace, OptimizationMetrics
from app.schemas.app_ir import AppIR, ScreenRole
from app.schemas.build_verification import BuildVerificationReport, RepairReport
from app.schemas.job import JobRecord
from app.schemas.migration_plan import MigrationPlan
from app.schemas.reports import GeneratedRepoManifest, ParityReport
from app.services.filesystem import read_json, relative_file_list, write_json


TRACE_FILE = "agent_trace.json"
METRICS_FILE = "optimization_metrics.json"


def load_trace(output_dir: Path, job_id: str) -> AgentTrace:
    path = output_dir / TRACE_FILE
    if path.exists():
        return AgentTrace.model_validate(read_json(path))
    now = _now_iso()
    return AgentTrace(job_id=job_id, started_at=now, updated_at=now)


def save_trace(output_dir: Path, trace: AgentTrace) -> AgentTrace:
    trace.updated_at = _now_iso()
    trace.total_duration_ms = _trace_total_duration_ms(trace)
    write_json(output_dir / TRACE_FILE, trace)
    return trace


def load_metrics(output_dir: Path) -> OptimizationMetrics:
    path = output_dir / METRICS_FILE
    if path.exists():
        return OptimizationMetrics.model_validate(read_json(path))
    return OptimizationMetrics()


def save_metrics(output_dir: Path, metrics: OptimizationMetrics) -> OptimizationMetrics:
    write_json(output_dir / METRICS_FILE, metrics)
    return metrics


@contextmanager
def record_step(
    output_dir: Path,
    job_id: str,
    *,
    step_name: str,
    agent_name: str,
    input_summary: str | None = None,
    provider_used: str | None = None,
    model_used: str | None = None,
) -> Iterator[AgentStepEvent]:
    trace = load_trace(output_dir, job_id)
    event = AgentStepEvent(
        step_name=step_name,
        agent_name=agent_name,
        status="running",
        started_at=_now_iso(),
        input_summary=_safe_summary(input_summary),
        provider_used=provider_used,
        model_used=model_used,
    )
    trace.events.append(event)
    save_trace(output_dir, trace)
    started = perf_counter()
    try:
        yield event
        if event.status == "running":
            event.status = "success"
    except Exception as exc:
        event.status = "failed"
        event.error_summary = _safe_summary(str(exc))
        raise
    finally:
        event.ended_at = _now_iso()
        event.duration_ms = int((perf_counter() - started) * 1000)
        event.input_summary = _safe_summary(event.input_summary)
        event.output_summary = _safe_summary(event.output_summary)
        event.error_summary = _safe_summary(event.error_summary)
        save_trace(output_dir, trace)


def record_ai_step(
    output_dir: Path,
    job_id: str,
    *,
    step_name: str,
    agent_name: str,
    ai_result,
    input_summary: str | None = None,
    output_summary: str | None = None,
) -> AgentStepEvent:
    trace = load_trace(output_dir, job_id)
    status = ai_result.stage_status
    if status not in {"success", "failed", "fallback", "skipped", "pending", "running"}:
        status = "success" if ai_result.used_ai else "fallback" if ai_result.fallback_used else "pending"
    if status == "skipped":
        status = "pending"
    event = AgentStepEvent(
        step_name=step_name,
        agent_name=agent_name,
        status=status,
        started_at=_now_iso(),
        ended_at=_now_iso(),
        duration_ms=0,
        input_summary=_safe_summary(input_summary),
        output_summary=_safe_summary(output_summary),
        error_summary=_safe_summary(ai_result.error),
        provider_used=ai_result.provider_used,
        model_used=ai_result.model_used,
    )
    trace.events.append(event)
    save_trace(output_dir, trace)
    return event


def build_metrics(
    *,
    output_dir: Path,
    trace: AgentTrace,
    app_ir: AppIR | None = None,
    plan: MigrationPlan | None = None,
    parity: ParityReport | None = None,
    manifests: list[GeneratedRepoManifest] | None = None,
    source_root: Path | None = None,
) -> OptimizationMetrics:
    if app_ir is None and (output_dir / "app_ir.json").exists():
        app_ir = AppIR.model_validate(read_json(output_dir / "app_ir.json"))
    if plan is None and (output_dir / "migration_plan.json").exists():
        plan = MigrationPlan.model_validate(read_json(output_dir / "migration_plan.json"))
    if parity is None and (output_dir / "PARITY_REPORT.json").exists():
        parity = ParityReport.model_validate(read_json(output_dir / "PARITY_REPORT.json"))
    build_report = None
    if (output_dir / "build_verification_report.json").exists():
        build_report = BuildVerificationReport.model_validate(read_json(output_dir / "build_verification_report.json"))
    repair_report = None
    if (output_dir / "repair_report.json").exists():
        repair_report = RepairReport.model_validate(read_json(output_dir / "repair_report.json"))

    generated_count = 0
    if manifests is not None:
        generated_count = sum(len(manifest.files) for manifest in manifests)
    elif (output_dir / "generated_repo_manifest.json").exists():
        manifest_data = read_json(output_dir / "generated_repo_manifest.json")
        generated_count = len(manifest_data.get("files", []))

    files_scanned = len(relative_file_list(source_root)) if source_root and source_root.exists() else 0
    screen_coverage = parity.screen_coverage if parity else 0.0
    model_coverage = parity.model_coverage if parity else 0.0
    api_coverage = parity.api_stub_coverage if parity else 0.0
    navigation_coverage = parity.navigation_coverage if parity else 0.0
    parity_score = round((screen_coverage + model_coverage + api_coverage + navigation_coverage) / 4, 4)

    real_screen_count = len([screen for screen in app_ir.screens if screen.role == ScreenRole.screen]) if app_ir else 0
    return OptimizationMetrics(
        files_scanned=files_scanned,
        screens_detected=real_screen_count,
        models_detected=len(app_ir.models) if app_ir else 0,
        endpoints_detected=len(app_ir.api_endpoints) if app_ir else 0,
        dependencies_detected=len(app_ir.dependencies) if app_ir else 0,
        kmp_candidates_count=len(app_ir.kmp_candidates) if app_ir else 0,
        generated_files_count=generated_count,
        unsupported_features_count=len(plan.unsupported_features) if plan else 0,
        human_intervention_count=len(plan.human_intervention_items) if plan else 0,
        screen_coverage_score=screen_coverage,
        model_coverage_score=model_coverage,
        api_coverage_score=api_coverage,
        parity_score=parity_score,
        total_runtime_ms=trace.total_duration_ms,
        build_checks_count=len(build_report.checks) if build_report else 0,
        build_failures_count=sum(1 for check in build_report.checks if check.status == "failed") if build_report else 0,
        repair_attempts_count=len(repair_report.attempts) if repair_report else 0,
    )


def safe_ai_metadata(record: JobRecord) -> dict:
    return {
        "ai_mode_requested": record.ai_mode_requested,
        "ai_provider_primary": record.ai_provider_primary,
        "ai_provider_used": record.ai_provider_used,
        "ai_model_used": record.ai_model_used,
        "ai_planner_status": record.ai_planner_status,
        "ai_kmp_status": record.ai_kmp_status,
        "ai_report_status": record.ai_report_status,
        "ai_fallback_chain": record.ai_fallback_chain,
        "ai_error_summary": record.ai_error_summary,
    }


def append_agent_summary_to_report(
    output_dir: Path,
    trace: AgentTrace,
    metrics: OptimizationMetrics,
    ai_metadata: dict,
) -> None:
    report_path = output_dir / "MIGRATION_REPORT.md"
    if not report_path.exists():
        return
    base = report_path.read_text(encoding="utf-8").split("## Agent Execution Summary")[0].rstrip()
    successful = sum(1 for event in trace.events if event.status == "success")
    fallback = sum(1 for event in trace.events if event.status == "fallback")
    failed = sum(1 for event in trace.events if event.status == "failed")
    chain = ai_metadata.get("ai_fallback_chain") or []
    fallback_text = " -> ".join(chain) if chain else "No AI fallback was needed."
    section = f"""

## Agent Execution Summary

- Steps recorded: {len(trace.events)}
- Successful steps: {successful}
- Fallback steps: {fallback}
- Failed steps: {failed}
- AI provider used: {ai_metadata.get("ai_provider_used") or "deterministic"}
- AI model used: {ai_metadata.get("ai_model_used") or "deterministic"}
- Fallback info: {fallback_text}

## Optimization Metrics

- Files scanned: {metrics.files_scanned}
- Screens detected: {metrics.screens_detected}
- Models detected: {metrics.models_detected}
- Endpoints detected: {metrics.endpoints_detected}
- Dependencies detected: {metrics.dependencies_detected}
- KMP candidates: {metrics.kmp_candidates_count}
- Generated files: {metrics.generated_files_count}
- Unsupported features: {metrics.unsupported_features_count}
- Human intervention items: {metrics.human_intervention_count}
- Screen coverage score: {metrics.screen_coverage_score:.2f}
- Model coverage score: {metrics.model_coverage_score:.2f}
- API coverage score: {metrics.api_coverage_score:.2f}
- Parity score: {metrics.parity_score:.2f}
- Total runtime: {metrics.total_runtime_ms} ms
- Build checks: {metrics.build_checks_count}
- Build failures: {metrics.build_failures_count}
- Repair attempts: {metrics.repair_attempts_count}
"""
    report_path.write_text(f"{base}{section}\n", encoding="utf-8")


def _trace_total_duration_ms(trace: AgentTrace) -> int:
    return sum(event.duration_ms or 0 for event in trace.events)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _safe_summary(value: str | None) -> str | None:
    if value is None:
        return None
    redacted = value
    for token in ["GEMINI_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY"]:
        redacted = redacted.replace(token, f"{token}_redacted")
    redacted = re.sub(r"AIza[0-9A-Za-z_-]+", "[redacted-api-key]", redacted)
    redacted = re.sub(r"sk-or-v1-[0-9A-Za-z]+", "[redacted-api-key]", redacted)
    redacted = re.sub(r"sk-[0-9A-Za-z_-]+", "[redacted-api-key]", redacted)
    return redacted[:500]
