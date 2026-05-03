from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from app.ai import agent_runner as ai_agents
from app.analyzers.android_repo_scanner import resolve_repo_screenshots, scan_android_repo
from app.analyzers.repo_ingestor import ingest_repo_with_metadata
from app.analyzers.source_detector import detect_source_type
from app.core.config import get_settings
from app.evaluation.hallucination_guard import run_hallucination_guard
from app.evaluation.memory_builder import build_memory_pattern
from app.evaluation.quality_scorer import score_migration_quality
from app.generators.repo_aware_reports import write_repo_aware_reports
from app.generators.report_generator import agent_tooling_markdown, swiftui_preview_readiness_markdown, write_pipeline_reports
from app.memory.pattern_store import PatternStore
from app.memory.retrieval import retrieve_similar_patterns
from app.pipeline.run_pipeline import analyze_detected_source, generate_targets
from app.planners.migration_planner import create_migration_plan
from app.schemas.app_ir import AppIR
from app.schemas.build_verification import BuildCheck, BuildVerificationReport, RepairReport
from app.schemas.job import JobActionInput, JobInput, JobRecord, JobStatus
from app.schemas.migration_plan import MigrationPlan
from app.schemas.ui_map import ScreenshotUIMap
from app.services import agent_observability as observability
from app.services.filesystem import read_json, write_json
from app.services.job_store import JobStore
from app.ui.ui_parity_engine import build_ui_parity_report
from app.ui.ui_parity_models import ScreenVisionMap, UIParityReport
from app.verifier.build_verifier import save_build_report, verify_generated_outputs
from app.verifier.mac_worker_client import MacWorkerClient
from app.verifier.parity_scorer import score_parity
from app.verifier.self_repair import attempt_self_repair

router = APIRouter(prefix="/jobs", tags=["jobs"])

PREVIEW_EXTENSIONS = {
    ".swift",
    ".kt",
    ".kts",
    ".dart",
    ".md",
    ".json",
    ".txt",
    ".yaml",
    ".yml",
    ".xml",
    ".gradle",
    ".properties",
}
PREVIEW_MAX_BYTES = 200 * 1024
ZIP_ARTIFACTS = {
    "app_ir.json",
    "migration_plan.json",
    "agent_trace.json",
    "optimization_metrics.json",
    "generated_repo_manifest.json",
    "PARITY_REPORT.json",
    "HUMAN_INTERVENTION_REPORT.json",
    "MIGRATION_REPORT.md",
    "HUMAN_INTERVENTION_REPORT.md",
    "screenshot_ui_map.json",
    "verification_issues.json",
    "build_verification_report.json",
    "repair_report.json",
    "BUILD_REPAIR_REPORT.md",
    "memory_patterns_used.json",
    "quality_score.json",
    "hallucination_guard.json",
    "hallucination_guard_report.json",
    "screenshot_vision_map.json",
    "UI_PARITY_REPORT.json",
    "screen_blueprints.json",
    "repo_inventory.json",
    "conversion_mapping.json",
    "CONVERSION_MAPPING.md",
    "SCREENSHOT_ANALYSIS.md",
    "BUILD_VERIFICATION.md",
    "FirebaseMigrationNotes.md",
}
UNSAFE_NAME_PARTS = {".env", "secret", "api_key", "apikey", "token", "credential", "credentials"}


def get_job_store() -> JobStore:
    from app.core.config import get_settings

    return JobStore(get_settings().resolved_outputs_dir)


@router.post("/analyze", response_model=JobRecord)
def analyze(job_input: JobActionInput, store: JobStore = Depends(get_job_store)) -> JobRecord:
    record = _record_for_action(job_input, store)
    output_dir = Path(record.output_dir)
    try:
        with observability.record_step(
            output_dir,
            record.job_id,
            step_name="repo_ingestion",
            agent_name="Repo Ingestion Agent",
            input_summary=f"{job_input.source_type.value} source",
        ) as event:
            source_dir, record = _ingest_for_record(record, job_input, store)
            event.output_summary = f"Source prepared via {record.ingestion_method or 'local'}."
        with observability.record_step(
            output_dir,
            record.job_id,
            step_name="source_detection",
            agent_name="Source Detection Agent",
            input_summary="Detect Android, iOS, Flutter, or unknown source type.",
        ) as event:
            detected = detect_source_type(source_dir)
            event.output_summary = f"Detected {detected.value}."
        with observability.record_step(
            output_dir,
            record.job_id,
            step_name="source_analysis",
            agent_name="Deterministic Source Analyzer",
            input_summary=f"Analyze {detected.value} source structure.",
        ) as event:
            app_ir = analyze_detected_source(source_dir, detected)
            event.output_summary = f"{len(app_ir.screens)} screens, {len(app_ir.models)} models, {len(app_ir.api_endpoints)} endpoints."
        write_json(output_dir / "app_ir.json", app_ir)
        _write_repo_inventory_if_android(output_dir, source_dir, detected)
        _write_metrics(record, app_ir=app_ir, source_root=source_dir)
        return store.update(record, JobStatus.analyzed, "Analysis complete.")
    except Exception as exc:
        if job_input.source_type.value == "github_url":
            record = _with_ingestion_error(record, job_input, str(exc))
            store.save(record)
        failed = store.update(record, JobStatus.failed, str(exc))
        raise HTTPException(status_code=400, detail=failed.message) from exc


@router.post("/plan", response_model=JobRecord)
def plan(job_input: JobActionInput, store: JobStore = Depends(get_job_store)) -> JobRecord:
    record = _record_for_action(job_input, store)
    output_dir = Path(record.output_dir)
    try:
        app_ir = _load_or_create_app_ir(record, job_input)
        settings = get_settings()
        ui_maps = _analyze_screenshots_for_record(output_dir, record, job_input.screenshots)
        with observability.record_step(
            output_dir,
            record.job_id,
            step_name="deterministic_planning",
            agent_name="Deterministic Migration Planner",
            input_summary=f"Plan migration to {job_input.target.value}.",
        ) as event:
            memory_patterns = _retrieve_memory_for_plan(output_dir, app_ir, job_input.target.value)
            migration_plan = create_migration_plan(app_ir, job_input.target, ui_maps=ui_maps, memory_patterns=memory_patterns)
            event.output_summary = f"{len(migration_plan.generated_targets)} target groups, {len(migration_plan.human_intervention_items)} manual items."
        write_json(output_dir / "app_ir.json", app_ir)
        source_root = Path(record.resolved_source_path) if record.resolved_source_path else None
        migration_plan, planner_ai = ai_agents.ai_migration_planner(
            app_ir=app_ir,
            ui_maps=ui_maps,
            deterministic_plan=migration_plan,
            source_root=source_root,
            settings=settings,
        )
        observability.record_ai_step(
            output_dir,
            record.job_id,
            step_name="ai_planning",
            agent_name="AI Migration Planner",
            ai_result=planner_ai,
            input_summary="Validated AppIR, UI maps, deterministic plan, and selected source excerpts.",
            output_summary="AI plan accepted." if planner_ai.used_ai else "Deterministic plan retained.",
        )
        migration_plan, kmp_ai = ai_agents.ai_kmp_advisor(
            app_ir=app_ir,
            plan=migration_plan,
            source_root=source_root,
            settings=settings,
        )
        observability.record_ai_step(
            output_dir,
            record.job_id,
            step_name="kmp_advisor",
            agent_name="KMP Advisor Agent",
            ai_result=kmp_ai,
            input_summary="KMP candidates and current migration plan.",
            output_summary="KMP plan enhanced." if kmp_ai.used_ai else "Deterministic KMP advice retained.",
        )
        write_json(Path(record.output_dir) / "migration_plan.json", migration_plan)
        record = _with_ai_stage_results(record, settings, planner_ai=planner_ai, kmp_ai=kmp_ai)
        store.save(record)
        _write_metrics(record, app_ir=app_ir, plan=migration_plan, source_root=source_root)
        return store.update(record, JobStatus.planned, "Migration plan complete.")
    except Exception as exc:
        failed = store.update(record, JobStatus.failed, str(exc))
        raise HTTPException(status_code=400, detail=failed.message) from exc


@router.post("/generate", response_model=JobRecord)
def generate(job_input: JobActionInput, store: JobStore = Depends(get_job_store)) -> JobRecord:
    record = _record_for_action(job_input, store)
    output_dir = Path(record.output_dir)
    try:
        if job_input.job_id:
            app_ir = _load_or_create_app_ir(record, job_input)
            plan_path = output_dir / "migration_plan.json"
            if plan_path.exists():
                migration_plan = MigrationPlan.model_validate(read_json(plan_path))
                ui_maps = _load_screenshot_maps(output_dir)
            else:
                settings = get_settings()
                ui_maps = _analyze_screenshots_for_record(output_dir, record, job_input.screenshots)
                with observability.record_step(
                    output_dir,
                    record.job_id,
                    step_name="deterministic_planning",
                    agent_name="Deterministic Migration Planner",
                    input_summary=f"Plan migration to {job_input.target.value}.",
                ) as event:
                    memory_patterns = _retrieve_memory_for_plan(output_dir, app_ir, job_input.target.value)
                    migration_plan = create_migration_plan(app_ir, job_input.target, ui_maps=ui_maps, memory_patterns=memory_patterns)
                    event.output_summary = f"{len(migration_plan.generated_targets)} target groups, {len(migration_plan.human_intervention_items)} manual items."
                source_root = Path(record.resolved_source_path) if record.resolved_source_path else None
                migration_plan, planner_ai = ai_agents.ai_migration_planner(
                    app_ir=app_ir,
                    ui_maps=ui_maps,
                    deterministic_plan=migration_plan,
                    source_root=source_root,
                    settings=settings,
                )
                observability.record_ai_step(
                    output_dir,
                    record.job_id,
                    step_name="ai_planning",
                    agent_name="AI Migration Planner",
                    ai_result=planner_ai,
                    input_summary="Validated AppIR, UI maps, deterministic plan, and selected source excerpts.",
                    output_summary="AI plan accepted." if planner_ai.used_ai else "Deterministic plan retained.",
                )
                migration_plan, kmp_ai = ai_agents.ai_kmp_advisor(
                    app_ir=app_ir,
                    plan=migration_plan,
                    source_root=source_root,
                    settings=settings,
                )
                observability.record_ai_step(
                    output_dir,
                    record.job_id,
                    step_name="kmp_advisor",
                    agent_name="KMP Advisor Agent",
                    ai_result=kmp_ai,
                    input_summary="KMP candidates and current migration plan.",
                    output_summary="KMP plan enhanced." if kmp_ai.used_ai else "Deterministic KMP advice retained.",
                )
                record = _with_ai_stage_results(record, settings, planner_ai=planner_ai, kmp_ai=kmp_ai)
                store.save(record)
                write_json(plan_path, migration_plan)
            with observability.record_step(
                output_dir,
                record.job_id,
                step_name="target_generation",
                agent_name="Target Generation Agent",
                input_summary=f"Generate {job_input.target.value} scaffold.",
            ) as event:
                vision_maps = _load_vision_maps(output_dir)
                ui_parity = _write_ui_parity(output_dir, app_ir, ui_maps, vision_maps)
                manifests = generate_targets(app_ir, job_input.target, output_dir / "generated", ui_blueprints=ui_parity.blueprints)
                parity = score_parity(app_ir, migration_plan, manifests)
                event.output_summary = f"{sum(len(manifest.files) for manifest in manifests)} files generated."
            settings = get_settings()
            from app.verifier.structure_verifier import verify_generated_structure

            with observability.record_step(
                output_dir,
                record.job_id,
                step_name="verification",
                agent_name="Structure Verifier",
                input_summary="Verify generated repository manifests against expected structure.",
            ) as event:
                issues = verify_generated_structure(output_dir, app_ir, migration_plan, manifests)
                event.output_summary = f"{len(issues)} verification warnings."
            report_ai = _write_reports_with_trace(output_dir, record, settings, app_ir, migration_plan, manifests, parity, ui_maps, source_root=Path(record.resolved_source_path) if record.resolved_source_path else None)
            record = _with_ai_stage_results(record, settings, report_ai=report_ai)
            store.save(record)
        else:
            source_dir, record = _prepare_source_with_trace(record, job_input, store)
            app_ir = _analyze_source_with_trace(record, source_dir)
            ui_maps = _analyze_screenshots_for_record(output_dir, record, job_input.screenshots)
            with observability.record_step(
                output_dir,
                record.job_id,
                step_name="deterministic_planning",
                agent_name="Deterministic Migration Planner",
                input_summary=f"Plan migration to {job_input.target.value}.",
            ) as event:
                memory_patterns = _retrieve_memory_for_plan(output_dir, app_ir, job_input.target.value)
                migration_plan = create_migration_plan(app_ir, job_input.target, ui_maps=ui_maps, memory_patterns=memory_patterns)
                event.output_summary = f"{len(migration_plan.generated_targets)} target groups."
            settings = get_settings()
            source_root = Path(record.resolved_source_path) if record.resolved_source_path else source_dir
            migration_plan, planner_ai = ai_agents.ai_migration_planner(
                app_ir=app_ir,
                ui_maps=ui_maps,
                deterministic_plan=migration_plan,
                source_root=source_root,
                settings=settings,
            )
            observability.record_ai_step(
                output_dir,
                record.job_id,
                step_name="ai_planning",
                agent_name="AI Migration Planner",
                ai_result=planner_ai,
                input_summary="Validated AppIR, UI maps, deterministic plan, and selected source excerpts.",
                output_summary="AI plan accepted." if planner_ai.used_ai else "Deterministic plan retained.",
            )
            migration_plan, kmp_ai = ai_agents.ai_kmp_advisor(
                app_ir=app_ir,
                plan=migration_plan,
                source_root=source_root,
                settings=settings,
            )
            observability.record_ai_step(
                output_dir,
                record.job_id,
                step_name="kmp_advisor",
                agent_name="KMP Advisor Agent",
                ai_result=kmp_ai,
                input_summary="KMP candidates and current migration plan.",
                output_summary="KMP plan enhanced." if kmp_ai.used_ai else "Deterministic KMP advice retained.",
            )
            record = _with_ai_stage_results(record, settings, planner_ai=planner_ai, kmp_ai=kmp_ai)
            store.save(record)
            with observability.record_step(
                output_dir,
                record.job_id,
                step_name="target_generation",
                agent_name="Target Generation Agent",
                input_summary=f"Generate {job_input.target.value} scaffold.",
            ) as event:
                vision_maps = _load_vision_maps(output_dir)
                ui_parity = _write_ui_parity(output_dir, app_ir, ui_maps, vision_maps)
                manifests = generate_targets(app_ir, job_input.target, output_dir / "generated", ui_blueprints=ui_parity.blueprints)
                parity = score_parity(app_ir, migration_plan, manifests)
                event.output_summary = f"{sum(len(manifest.files) for manifest in manifests)} files generated."
            from app.verifier.structure_verifier import verify_generated_structure

            with observability.record_step(
                output_dir,
                record.job_id,
                step_name="verification",
                agent_name="Structure Verifier",
                input_summary="Verify generated repository manifests against expected structure.",
            ) as event:
                issues = verify_generated_structure(output_dir, app_ir, migration_plan, manifests)
                event.output_summary = f"{len(issues)} verification warnings."
            report_ai = _write_reports_with_trace(output_dir, record, settings, app_ir, migration_plan, manifests, parity, ui_maps, source_root=source_root)
            record = _with_ai_stage_results(record, settings, report_ai=report_ai)
            store.save(record)
        message = "Generation complete." if not issues else "Generation complete with verification warnings."
        if issues:
            write_json(Path(record.output_dir) / "verification_issues.json", {"issues": issues})
        settings = get_settings()
        if settings.enable_build_verification:
            record = _run_build_verification(record, settings, store)
        _write_metrics(
            record,
            app_ir=app_ir,
            plan=migration_plan,
            parity=parity,
            manifests=manifests,
            source_root=Path(record.resolved_source_path) if record.resolved_source_path else None,
        )
        trace = observability.load_trace(output_dir, record.job_id)
        metrics = observability.load_metrics(output_dir)
        observability.append_agent_summary_to_report(output_dir, trace, metrics, observability.safe_ai_metadata(record))
        _evaluate_and_store_memory(output_dir, record, app_ir, migration_plan, manifests, parity, ui_maps)
        return store.update(record, JobStatus.generated, message)
    except Exception as exc:
        failed = store.update(record, JobStatus.failed, str(exc))
        raise HTTPException(status_code=400, detail=failed.message) from exc


@router.get("/{job_id}", response_model=JobRecord)
def get_job(job_id: str, store: JobStore = Depends(get_job_store)) -> JobRecord:
    try:
        return store.get(job_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Job not found.") from exc


@router.get("/{job_id}/reports")
def get_reports(job_id: str, store: JobStore = Depends(get_job_store)) -> dict:
    record = get_job(job_id, store)
    output_dir = Path(record.output_dir)
    reports = {}
    for name in [
        "app_ir.json",
        "migration_plan.json",
        "PARITY_REPORT.json",
        "generated_repo_manifest.json",
        "HUMAN_INTERVENTION_REPORT.json",
        "screenshot_ui_map.json",
        "build_verification_report.json",
        "repair_report.json",
        "memory_patterns_used.json",
        "quality_score.json",
        "hallucination_guard.json",
        "hallucination_guard_report.json",
        "screenshot_vision_map.json",
        "UI_PARITY_REPORT.json",
        "screen_blueprints.json",
        "repo_inventory.json",
        "conversion_mapping.json",
    ]:
        path = output_dir / name
        if path.exists():
            reports[name] = read_json(path)
    for name in ["MIGRATION_REPORT.md", "HUMAN_INTERVENTION_REPORT.md", "BUILD_REPAIR_REPORT.md", "CONVERSION_MAPPING.md", "SCREENSHOT_ANALYSIS.md", "BUILD_VERIFICATION.md", "FirebaseMigrationNotes.md"]:
        path = output_dir / name
        if path.exists():
            reports[name] = path.read_text(encoding="utf-8")
    return {"job": record.model_dump(mode="json"), "reports": reports}


@router.get("/{job_id}/trace")
def get_trace(job_id: str, store: JobStore = Depends(get_job_store)) -> dict:
    record = get_job(job_id, store)
    output_dir = Path(record.output_dir)
    trace = observability.load_trace(output_dir, record.job_id)
    metrics = observability.load_metrics(output_dir)
    return {
        "trace": trace.model_dump(mode="json"),
        "metrics": metrics.model_dump(mode="json"),
        "ai_metadata": observability.safe_ai_metadata(record),
    }


@router.get("/{job_id}/build-verification")
def get_build_verification(job_id: str, store: JobStore = Depends(get_job_store)) -> dict:
    record = get_job(job_id, store)
    output_dir = Path(record.output_dir)
    report_path = output_dir / "build_verification_report.json"
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="Build verification report not found.")
    payload = {"build_report": read_json(report_path)}
    repair_path = output_dir / "repair_report.json"
    if repair_path.exists():
        payload["repair_report"] = read_json(repair_path)
    return payload


@router.get("/{job_id}/generated-tree")
def get_generated_tree(job_id: str, store: JobStore = Depends(get_job_store)) -> dict:
    record = get_job(job_id, store)
    output_dir = Path(record.output_dir).resolve()
    return _file_tree(output_dir, output_dir)


@router.get("/{job_id}/generated-file")
def get_generated_file(
    job_id: str,
    path: str = Query(..., min_length=1),
    store: JobStore = Depends(get_job_store),
) -> dict:
    record = get_job(job_id, store)
    output_dir = Path(record.output_dir).resolve()
    target = _safe_output_path(output_dir, path)
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Generated file not found.")
    if not _is_preview_safe(target):
        raise HTTPException(status_code=400, detail="File type is not safe for preview.")
    size = target.stat().st_size
    if size > PREVIEW_MAX_BYTES:
        raise HTTPException(status_code=400, detail="File is too large to preview.")
    return {
        "path": _relative_output_path(output_dir, target),
        "size_bytes": size,
        "content": target.read_text(encoding="utf-8", errors="replace"),
    }


@router.get("/{job_id}/download")
def download_generated_output(job_id: str, store: JobStore = Depends(get_job_store)) -> Response:
    record = get_job(job_id, store)
    output_dir = Path(record.output_dir).resolve()
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for path in _zip_file_paths(output_dir):
            archive.write(path, _relative_output_path(output_dir, path))
    buffer.seek(0)
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="portpilot-{job_id}-output.zip"'},
    )


def _record_for_action(job_input: JobActionInput, store: JobStore) -> JobRecord:
    if job_input.job_id:
        return store.get(job_input.job_id)
    return store.create(JobInput.model_validate(job_input.model_dump(exclude={"job_id"})))


def _load_or_create_app_ir(record: JobRecord, job_input: JobActionInput) -> AppIR:
    output_dir = Path(record.output_dir)
    app_ir_path = output_dir / "app_ir.json"
    if app_ir_path.exists():
        return AppIR.model_validate(read_json(app_ir_path))
    source_dir, _record = _prepare_source_with_trace(record, job_input, JobStore(output_dir.parent))
    app_ir = _analyze_source_with_trace(record, source_dir)
    write_json(app_ir_path, app_ir)
    return app_ir


def _prepare_source_with_trace(record: JobRecord, job_input: JobActionInput, store: JobStore) -> tuple[Path, JobRecord]:
    output_dir = Path(record.output_dir)
    with observability.record_step(
        output_dir,
        record.job_id,
        step_name="repo_ingestion",
        agent_name="Repo Ingestion Agent",
        input_summary=f"{job_input.source_type.value} source",
    ) as event:
        source_dir, updated = _ingest_for_record(record, job_input, store)
        event.output_summary = f"Source prepared via {updated.ingestion_method or 'local'}."
    return source_dir, updated


def _analyze_source_with_trace(record: JobRecord, source_dir: Path) -> AppIR:
    output_dir = Path(record.output_dir)
    with observability.record_step(
        output_dir,
        record.job_id,
        step_name="source_detection",
        agent_name="Source Detection Agent",
        input_summary="Detect Android, iOS, Flutter, or unknown source type.",
    ) as event:
        detected = detect_source_type(source_dir)
        event.output_summary = f"Detected {detected.value}."
    with observability.record_step(
        output_dir,
        record.job_id,
        step_name="source_analysis",
        agent_name="Deterministic Source Analyzer",
        input_summary=f"Analyze {detected.value} source structure.",
    ) as event:
        app_ir = analyze_detected_source(source_dir, detected)
        event.output_summary = f"{len(app_ir.screens)} screens, {len(app_ir.models)} models, {len(app_ir.api_endpoints)} endpoints."
    _write_repo_inventory_if_android(output_dir, source_dir, detected)
    return app_ir


def _analyze_screenshots_for_record(output_dir: Path, record: JobRecord, screenshots: list[str]) -> list[ScreenshotUIMap]:
    resolved_screenshots = _resolved_screenshot_inputs(record, screenshots)
    with observability.record_step(
        output_dir,
        record.job_id,
        step_name="screenshot_analysis",
        agent_name="Screenshot UI Mapper",
        input_summary=f"{len(resolved_screenshots)} screenshot references.",
    ) as event:
        ui_maps: list[ScreenshotUIMap] = []
        if resolved_screenshots:
            from app.ui.screenshot_analyzer import analyze_screenshot_vision, analyze_screenshots

            ui_maps = analyze_screenshots(resolved_screenshots)
            vision_maps = analyze_screenshot_vision(resolved_screenshots, ui_maps, get_settings())
            write_json(output_dir / "screenshot_vision_map.json", {"screenshots": [vision_map.model_dump(mode="json") for vision_map in vision_maps]})
        else:
            write_json(output_dir / "screenshot_vision_map.json", {"screenshots": []})
        write_json(output_dir / "screenshot_ui_map.json", {"screenshots": [ui_map.model_dump(mode="json") for ui_map in ui_maps]})
        event.output_summary = f"{len(ui_maps)} UI maps produced."
    return ui_maps


def _resolved_screenshot_inputs(record: JobRecord, screenshots: list[str]) -> list[str]:
    source_root = Path(record.resolved_source_path) if record.resolved_source_path else None
    if not source_root or not source_root.exists():
        return _dedupe_screenshot_inputs(screenshots)
    resolved: list[str] = []
    for item in resolve_repo_screenshots(source_root, screenshots):
        path = Path(item["path"])
        resolved_path = path if path.is_absolute() else source_root / path
        if item.get("exists"):
            resolved.append(str(resolved_path))
    if resolved:
        return _dedupe_screenshot_inputs(resolved)
    return _dedupe_screenshot_inputs(screenshots)


def _dedupe_screenshot_inputs(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        stripped = value.strip()
        if not stripped or stripped.startswith("{") or stripped.startswith("["):
            continue
        if stripped not in seen:
            seen.add(stripped)
            output.append(stripped)
    return output


def _write_repo_inventory_if_android(output_dir: Path, source_dir: Path, detected) -> None:
    if getattr(detected, "value", detected) != "android":
        return
    write_json(output_dir / "repo_inventory.json", scan_android_repo(source_dir))


def _load_screenshot_maps(output_dir: Path) -> list[ScreenshotUIMap]:
    path = output_dir / "screenshot_ui_map.json"
    if not path.exists():
        return []
    data = read_json(path)
    return [ScreenshotUIMap.model_validate(item) for item in data.get("screenshots", [])]


def _load_vision_maps(output_dir: Path) -> list[ScreenVisionMap]:
    path = output_dir / "screenshot_vision_map.json"
    if not path.exists():
        return []
    data = read_json(path)
    return [ScreenVisionMap.model_validate(item) for item in data.get("screenshots", [])]


def _write_ui_parity(output_dir: Path, app_ir: AppIR, ui_maps: list[ScreenshotUIMap], vision_maps: list[ScreenVisionMap]) -> UIParityReport:
    report = build_ui_parity_report(app_ir, ui_maps, vision_maps)
    write_json(output_dir / "UI_PARITY_REPORT.json", report)
    write_json(output_dir / "screen_blueprints.json", {"blueprints": [blueprint.model_dump(mode="json") for blueprint in report.blueprints]})
    return report


def _memory_dir_for_output(output_dir: Path) -> Path:
    return output_dir.parent / "memory"


def _retrieve_memory_for_plan(output_dir: Path, app_ir: AppIR, target_type: str):
    memory = retrieve_similar_patterns(_memory_dir_for_output(output_dir), app_ir, target_type)
    write_json(output_dir / "memory_patterns_used.json", memory)
    return memory


def _evaluate_and_store_memory(
    output_dir: Path,
    record: JobRecord,
    app_ir: AppIR,
    migration_plan: MigrationPlan,
    manifests,
    parity,
    ui_maps: list[ScreenshotUIMap] | None,
) -> None:
    build_report = _load_build_report(output_dir)
    repair_report = _load_repair_report(output_dir)
    ui_parity_report = _load_ui_parity_report(output_dir)
    hallucination_report = run_hallucination_guard(app_ir, migration_plan, manifests, ui_maps=ui_maps)
    quality_score = score_migration_quality(app_ir, migration_plan, manifests, parity, hallucination_report, build_report, ui_parity_report)
    write_json(output_dir / "hallucination_guard.json", hallucination_report)
    write_json(output_dir / "hallucination_guard_report.json", hallucination_report)
    write_json(output_dir / "quality_score.json", quality_score)

    if not build_report or build_report.overall_status != "failed":
        pattern = build_memory_pattern(record.job_id, app_ir, migration_plan, manifests, build_report, repair_report, ui_parity_report)
        PatternStore(_memory_dir_for_output(output_dir)).add(pattern)
    _append_evaluation_sections(output_dir)


def _load_build_report(output_dir: Path) -> BuildVerificationReport | None:
    path = output_dir / "build_verification_report.json"
    if not path.exists():
        return None
    return BuildVerificationReport.model_validate(read_json(path))


def _load_repair_report(output_dir: Path) -> RepairReport | None:
    path = output_dir / "repair_report.json"
    if not path.exists():
        return None
    return RepairReport.model_validate(read_json(path))


def _load_ui_parity_report(output_dir: Path) -> UIParityReport | None:
    path = output_dir / "UI_PARITY_REPORT.json"
    if not path.exists():
        return None
    return UIParityReport.model_validate(read_json(path))


def _append_evaluation_sections(output_dir: Path) -> None:
    migration_path = output_dir / "MIGRATION_REPORT.md"
    if not migration_path.exists():
        return
    current = migration_path.read_text(encoding="utf-8").split("## Memory Patterns Used")[0].rstrip()
    memory = read_json(output_dir / "memory_patterns_used.json") if (output_dir / "memory_patterns_used.json").exists() else {"patterns": []}
    quality = read_json(output_dir / "quality_score.json") if (output_dir / "quality_score.json").exists() else {}
    guard = read_json(output_dir / "hallucination_guard.json") if (output_dir / "hallucination_guard.json").exists() else {}
    ui_parity = read_json(output_dir / "UI_PARITY_REPORT.json") if (output_dir / "UI_PARITY_REPORT.json").exists() else {}
    vision = read_json(output_dir / "screenshot_vision_map.json") if (output_dir / "screenshot_vision_map.json").exists() else {"screenshots": []}
    pattern_lines = "\n".join(
        f"- {item['pattern']['source_framework']} -> {item['pattern']['target_framework']} "
        f"(score {item['similarity_score']}; reasons: {', '.join(item.get('match_reasons', [])) or 'similar structure'})"
        for item in memory.get("patterns", [])
    ) or "- No prior memory patterns were used."
    risk_lines = "\n".join(
        f"- {item['item_type']}: {item['name']} - {item['reason']}"
        for item in guard.get("risk_items", [])
    ) or "- No hallucination risks detected."
    evidence_lines = "\n".join(f"- {item}" for item in guard.get("evidence_backed_items", [])[:12]) or "- No generated evidence items recorded."
    migration_path.write_text(
        f"""{current}

## Memory Patterns Used

{pattern_lines}

## Vision/OCR Screen Understanding

{_vision_markdown(vision)}

## Quality Score

- Feature coverage: {quality.get("feature_coverage", 0):.2f}
- Overall score: {quality.get("overall_score", 0):.2f}
- Screen coverage: {quality.get("screen_coverage", 0):.2f}
- Model coverage: {quality.get("model_coverage", 0):.2f}
- API coverage: {quality.get("api_coverage", 0):.2f}
- KMP candidate quality: {quality.get("kmp_candidate_quality", 0):.2f}
- Generated file coverage: {quality.get("generated_file_coverage", 0):.2f}
- Build readiness score: {quality.get("build_readiness_score", 0):.2f}
- Hallucination risk score: {quality.get("hallucination_risk_score", 0):.2f}
- Human intervention count: {quality.get("human_intervention_count", 0)}

## UI Parity Summary

- Estimate basis: {ui_parity.get("estimate_basis", "unknown")}
- Estimated UI similarity: {ui_parity.get("estimated_ui_similarity", 0):.2f}
- Screen coverage: {ui_parity.get("screen_coverage", 0):.2f}
- Component coverage: {ui_parity.get("component_coverage", 0):.2f}
- Text coverage: {ui_parity.get("text_coverage", 0):.2f}
- Design token coverage: {ui_parity.get("design_token_coverage", 0):.2f}
- Missing components: {", ".join(ui_parity.get("missing_components", [])) or "None recorded."}
- Manual polish: {", ".join(ui_parity.get("manual_polish_items", [])) or "None recorded."}

## Feature Preservation

- Preserved features: role=screen views, detected models, repository/view model layers, navigation, preview/mock data, KMP candidates for pure logic.
- Stubbed features: real backend base URLs when endpoints exist, authentication/session handling, CRUD persistence wiring beyond generated mock repositories, platform SDK setup.
- Manual setup features: unsupported SDKs, signing, privacy permissions, camera/maps/payments/notifications, production accessibility and visual polish.

## Hallucination Risk Analysis

{risk_lines}

## Evidence-Backed Generation Summary

{evidence_lines}
""",
        encoding="utf-8",
    )


def _vision_markdown(vision: dict) -> str:
    screenshots = vision.get("screenshots", [])
    if not screenshots:
        return "- No screenshots were provided or AI vision was unavailable; local lightweight analysis was used."
    lines = []
    for item in screenshots:
        components = ", ".join(component.get("type", "unknown") for component in item.get("ui_components", [])[:8]) or "none"
        text = ", ".join(item.get("extracted_text", [])[:6]) or "no text extracted"
        limitations = ", ".join(item.get("limitations", [])[:3]) or "none"
        lines.append(
            f"- {item.get('screenshot_path')}: {item.get('screen_type', 'unknown')} "
            f"(confidence {item.get('confidence', 0):.2f}); text: {text}; components: {components}; limitations: {limitations}."
        )
    return "\n".join(lines)


def _file_tree(root: Path, path: Path) -> dict:
    rel = _relative_output_path(root, path) if path != root else ""
    node = {
        "name": path.name or "output",
        "path": rel,
        "type": "directory" if path.is_dir() else "file",
        "size_bytes": path.stat().st_size if path.is_file() else 0,
    }
    if path.is_dir():
        children = []
        for child in sorted(path.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower())):
            if not _is_safe_artifact_path(root, child):
                continue
            children.append(_file_tree(root, child))
        node["children"] = children
    return node


def _safe_output_path(output_dir: Path, requested: str) -> Path:
    requested_path = Path(requested)
    if requested_path.is_absolute() or ".." in requested_path.parts:
        raise HTTPException(status_code=400, detail="Path traversal is not allowed.")
    target = (output_dir / requested_path).resolve()
    try:
        target.relative_to(output_dir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Path traversal is not allowed.") from exc
    if not _is_safe_artifact_path(output_dir, target):
        raise HTTPException(status_code=400, detail="Path is not available for generated artifact access.")
    return target


def _relative_output_path(output_dir: Path, path: Path) -> str:
    return str(path.resolve().relative_to(output_dir)).replace("\\", "/")


def _is_safe_artifact_path(output_dir: Path, path: Path) -> bool:
    resolved = path.resolve()
    try:
        rel = resolved.relative_to(output_dir)
    except ValueError:
        return False
    parts = rel.parts
    if not parts:
        return True
    if parts[0] in {"work", "workspaces", "__pycache__"}:
        return False
    lowered_parts = [part.lower() for part in parts]
    if any(part.startswith(".") and part != ".well-known" for part in lowered_parts):
        return False
    joined = "/".join(lowered_parts)
    return not any(marker in joined for marker in UNSAFE_NAME_PARTS)


def _is_preview_safe(path: Path) -> bool:
    suffix = path.suffix.lower()
    if suffix in PREVIEW_EXTENSIONS:
        return True
    return path.name.lower().endswith(".gradle")


def _zip_file_paths(output_dir: Path) -> list[Path]:
    paths: list[Path] = []
    generated = output_dir / "generated"
    if generated.exists():
        for path in generated.rglob("*"):
            if path.is_file() and _is_safe_artifact_path(output_dir, path):
                paths.append(path)
    for name in ZIP_ARTIFACTS:
        path = output_dir / name
        if path.exists() and path.is_file() and _is_safe_artifact_path(output_dir, path):
            paths.append(path)
    return sorted(set(paths), key=lambda item: _relative_output_path(output_dir, item))


def _ingest_for_record(record: JobRecord, job_input: JobActionInput, store: JobStore) -> tuple[Path, JobRecord]:
    output_dir = Path(record.output_dir)
    result = ingest_repo_with_metadata(
        job_input,
        output_dir / "work",
        job_id=record.job_id,
        outputs_dir=output_dir.parent,
    )
    updated = record.model_copy(
        update={
            "original_source_location": result.original_source_location,
            "resolved_source_path": result.resolved_source_path,
            "ingestion_method": result.ingestion_method,
            "clone_status": result.clone_status,
            "clone_error": result.clone_error,
        }
    )
    store.save(updated)
    return result.source_path, updated


def _write_reports_with_trace(
    output_dir: Path,
    record: JobRecord,
    settings,
    app_ir: AppIR,
    migration_plan: MigrationPlan,
    manifests,
    parity,
    ui_maps: list[ScreenshotUIMap] | None = None,
    source_root: Path | None = None,
):
    with observability.record_step(
        output_dir,
        record.job_id,
        step_name="report_generation",
        agent_name="Report Generation Agent",
        input_summary="Write JSON and Markdown migration reports.",
    ) as event:
        write_pipeline_reports(output_dir, app_ir, migration_plan, manifests, parity, ui_maps=ui_maps)
        write_repo_aware_reports(output_dir, source_root, app_ir, manifests, ui_maps=ui_maps)
        report_ai = ai_agents.ai_report_enhancer(
            output_dir=output_dir,
            app_ir=app_ir,
            plan=migration_plan,
            parity=parity,
            settings=settings,
        )
        if report_ai.fallback_used:
            event.status = "fallback"
            event.error_summary = report_ai.error
            event.output_summary = "Deterministic reports kept after AI report fallback."
        elif report_ai.used_ai:
            event.output_summary = "Reports generated and AI-enhanced."
        else:
            event.output_summary = "Deterministic reports generated."
        event.provider_used = report_ai.provider_used
        event.model_used = report_ai.model_used
        _ensure_swiftui_preview_section(output_dir, manifests)
        _ensure_agent_tooling_section(output_dir)
    return report_ai


def _ensure_swiftui_preview_section(output_dir: Path, manifests) -> None:
    migration_path = output_dir / "MIGRATION_REPORT.md"
    if not migration_path.exists():
        return
    current = migration_path.read_text(encoding="utf-8")
    if "## SwiftUI Preview Readiness" in current:
        return
    migration_path.write_text(
        f"{current.rstrip()}\n\n## SwiftUI Preview Readiness\n\n{swiftui_preview_readiness_markdown(manifests)}\n",
        encoding="utf-8",
    )


def _ensure_agent_tooling_section(output_dir: Path) -> None:
    migration_path = output_dir / "MIGRATION_REPORT.md"
    if not migration_path.exists():
        return
    current = migration_path.read_text(encoding="utf-8")
    if "## Agent Tooling Summary" in current:
        return
    migration_path.write_text(
        f"{current.rstrip()}\n\n## Agent Tooling Summary\n\n{agent_tooling_markdown()}\n",
        encoding="utf-8",
    )


def _write_metrics(
    record: JobRecord,
    *,
    app_ir: AppIR | None = None,
    plan: MigrationPlan | None = None,
    parity=None,
    manifests=None,
    source_root: Path | None = None,
) -> None:
    output_dir = Path(record.output_dir)
    trace = observability.load_trace(output_dir, record.job_id)
    metrics = observability.build_metrics(
        output_dir=output_dir,
        trace=trace,
        app_ir=app_ir,
        plan=plan,
        parity=parity,
        manifests=manifests,
        source_root=source_root,
    )
    observability.save_metrics(output_dir, metrics)


def _run_build_verification(record: JobRecord, settings, store: JobStore) -> JobRecord:
    output_dir = Path(record.output_dir)
    with observability.record_step(
        output_dir,
        record.job_id,
        step_name="build_verification",
        agent_name="Build Verification Agent",
        input_summary="Run structural generated-output checks and optional safe command builds.",
    ) as event:
        build_report = verify_generated_outputs(record.job_id, output_dir, settings)
        if settings.mac_worker_mode == "remote":
            remote = MacWorkerClient(settings).submit_ios_build_job(record.job_id, output_dir / "portpilot-output.zip")
            build_report.checks.append(
                BuildCheck(
                    name="Remote Mac worker",
                    target="swiftui",
                    status="requires_manual_action",
                    message=remote.get("message", "Remote Mac worker is not implemented yet."),
                )
            )
        repair_report = attempt_self_repair(
            record.job_id,
            output_dir / "generated",
            build_report,
            settings.max_repair_attempts,
            settings,
        )
        if repair_report.enabled and any(attempt.files_modified for attempt in repair_report.attempts):
            build_report = verify_generated_outputs(record.job_id, output_dir, settings)
        build_report.repair_attempts_used = len(repair_report.attempts)
        save_build_report(output_dir, build_report)
        event.output_summary = f"Build verification {build_report.overall_status}; {len(build_report.checks)} checks."
        if build_report.overall_status == "failed":
            event.status = "failed"
            event.error_summary = build_report.human_message
    _append_build_sections(output_dir, build_report, repair_report)
    updated = record.model_copy(
        update={
            "build_verification_status": build_report.overall_status,
            "ios_build_status": build_report.swiftui_status,
            "android_build_status": build_report.kotlin_status,
            "kmp_build_status": build_report.kmp_status,
            "self_repair_status": repair_report.final_status,
            "repair_attempts_used": len(repair_report.attempts),
        }
    )
    store.save(updated)
    return updated


def _append_build_sections(output_dir: Path, build_report: BuildVerificationReport, repair_report: RepairReport) -> None:
    migration_path = output_dir / "MIGRATION_REPORT.md"
    if migration_path.exists():
        base = migration_path.read_text(encoding="utf-8").split("## Build Verification Summary")[0].rstrip()
        skipped_reason = build_report.human_message
        checks = "\n".join(f"- {check.target}/{check.name}: {check.status} - {check.message}" for check in build_report.checks)
        migration_path.write_text(
            f"""{base}

## Build Verification Summary

- OS detected: {build_report.os_name}
- Final artifact status: {build_report.artifact_status}
- Artifact status reason: {build_report.artifact_status_reason}
- Overall status: {build_report.overall_status}
- SwiftUI status: {build_report.swiftui_status}
- Kotlin status: {build_report.kotlin_status}
- KMP status: {build_report.kmp_status}
- Xcode available: {build_report.xcode_available}
- Simulator available: {build_report.simulator_available}
- Build commands enabled: {build_report.build_commands_enabled}
- Self-repair enabled: {build_report.self_repair_enabled}
- Repair attempts used: {build_report.repair_attempts_used}
- Message: {skipped_reason}

### Checks

{checks or "- No build checks were recorded."}

### Verify On Mac

Run PortPilot backend on macOS with Xcode installed and set `ENABLE_XCODE_VERIFICATION=true` to attempt real iOS build verification. Generated scaffolds still require Xcode or Android Studio for final platform build and testing.

### Self-Repair Summary

- Enabled: {repair_report.enabled}
- Final status: {repair_report.final_status}
- Remaining errors: {len(repair_report.remaining_errors)}
""",
            encoding="utf-8",
        )

    human_path = output_dir / "HUMAN_INTERVENTION_REPORT.md"
    if human_path.exists():
        existing = human_path.read_text(encoding="utf-8").split("## Build Verification Manual Actions")[0].rstrip()
        actions = [
            "macOS + Xcode required for real iOS build verification.",
            "Configure signing team and bundle identifiers before device builds.",
            "Confirm iOS simulator availability when running Xcode verification.",
            "Provide runtime API keys/configuration outside generated source control.",
            "Complete platform SDK setup for Firebase, maps, payments, camera, and notifications where applicable.",
        ]
        if build_report.overall_status == "failed":
            actions.append("Resolve failed build checks before production use.")
        action_text = "\n".join(f"- {item}" for item in actions)
        human_path.write_text(
            f"""{existing}

## Build Verification Manual Actions

{action_text}
""",
            encoding="utf-8",
        )


def _with_ingestion_error(record: JobRecord, job_input: JobActionInput, error: str) -> JobRecord:
    return record.model_copy(
        update={
            "original_source_location": job_input.source_location,
            "ingestion_method": "github_clone",
            "clone_status": "failed",
            "clone_error": error,
        }
    )


def _with_ai_stage_results(record: JobRecord, settings, **stage_results) -> JobRecord:
    updates = {
        "ai_mode_requested": settings.ai_mode,
        "ai_provider_primary": record.ai_provider_primary or ai_agents.primary_provider_name(settings),
        "ai_provider_used": record.ai_provider_used or "deterministic",
        "ai_model_used": record.ai_model_used or "deterministic",
    }
    if record.ai_provider_primary == "deterministic":
        updates["ai_provider_primary"] = ai_agents.primary_provider_name(settings)

    chain = list(record.ai_fallback_chain)
    errors = [record.ai_error_summary] if record.ai_error_summary else []
    used_ai = record.ai_mode_used == "ai_enhanced"
    fallback_used = record.ai_mode_used == "ai_failed_fallback"

    field_names = {
        "planner_ai": "ai_planner_status",
        "kmp_ai": "ai_kmp_status",
        "report_ai": "ai_report_status",
    }
    for key, result in stage_results.items():
        if result is None:
            continue
        updates[field_names[key]] = result.stage_status
        used_ai = used_ai or result.used_ai
        fallback_used = fallback_used or result.fallback_used
        if result.provider_primary != "deterministic":
            updates["ai_provider_primary"] = result.provider_primary
        if result.provider_used != "deterministic" or result.fallback_used:
            updates["ai_provider_used"] = result.provider_used
            updates["ai_model_used"] = result.model_used
        for item in result.fallback_chain:
            if item not in chain:
                chain.append(item)
        if result.error and result.error not in errors:
            errors.append(result.error)

    if fallback_used:
        ai_mode_used = "ai_failed_fallback"
        ai_status = "fallback_used"
    elif used_ai:
        ai_mode_used = "ai_enhanced"
        ai_status = "enhanced"
    else:
        ai_mode_used = "deterministic"
        ai_status = "not_requested"

    error_summary = "; ".join(errors) if errors else None
    updates.update(
        {
            "ai_mode_used": ai_mode_used,
            "ai_status": ai_status,
            "ai_error": error_summary,
            "ai_error_summary": error_summary,
            "ai_fallback_chain": chain,
        }
    )
    return record.model_copy(update=updates)
