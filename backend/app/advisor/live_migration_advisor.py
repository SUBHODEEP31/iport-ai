from pathlib import Path
from typing import Any

from app.schemas.advisor import MigrationAdvisorItem, MigrationAdvisorReport
from app.schemas.app_ir import AppIR, ScreenRole
from app.schemas.build_verification import BuildVerificationReport
from app.schemas.migration_plan import MigrationPlan
from app.schemas.reports import GeneratedRepoManifest
from app.services.filesystem import read_json, write_json, write_text


def build_migration_advisor_report(output_dir: Path, app_ir: AppIR, plan: MigrationPlan) -> MigrationAdvisorReport:
    manifest = _load_manifest(output_dir)
    build = _load_build(output_dir)
    ui_parity = _load_json(output_dir / "UI_PARITY_REPORT.json")
    hallucination = _load_json(output_dir / "hallucination_guard_report.json") or _load_json(output_dir / "hallucination_guard.json")
    quality = _load_json(output_dir / "quality_score.json")
    vision = _load_json(output_dir / "screenshot_vision_map.json")
    human = _load_json(output_dir / "HUMAN_INTERVENTION_REPORT.json")
    files = [item.path.replace("\\", "/") for item in manifest.files]
    mode = plan.target_type

    completed: list[MigrationAdvisorItem] = []
    incomplete: list[MigrationAdvisorItem] = []
    failed: list[MigrationAdvisorItem] = []
    manual: list[MigrationAdvisorItem] = []

    real_screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    generated_screens = [screen.name for screen in real_screens if any(f"/Screens/{screen.name}.swift" in path or f"/screens/{screen.name}.kt" in path for path in files)]
    if generated_screens:
        completed.append(
            _item(
                "Real screens translated",
                "done",
                "low",
                [source for screen in real_screens for source in screen.source_files],
                [path for path in files if "/Screens/" in path or "/screens/" in path],
                f"{len(generated_screens)} source screen(s) have generated target files.",
                "Review generated screens for product polish and edge cases.",
            )
        )
    elif real_screens and mode not in {"kmp_helper_only", "kmp_helper"}:
        failed.append(
            _item(
                "Detected screens were not generated",
                "failed",
                "high",
                [screen.name for screen in real_screens],
                files,
                "Source screens exist but no matching generated screen files were found.",
                "Inspect target generation and screen role classification.",
            )
        )

    if app_ir.models and any("/Models/" in path or "/models/" in path for path in files):
        completed.append(
            _item(
                "Models translated",
                "done",
                "low",
                [source for model in app_ir.models for source in model.source_files],
                [path for path in files if "/Models/" in path or "/models/" in path],
                f"{len(app_ir.models)} detected model(s) have generated files.",
                "Verify serialization, defaults, and nullable fields.",
            )
        )

    if app_ir.api_endpoints:
        api_files = [path for path in files if "APIService" in path or "ApiClient" in path]
        if api_files:
            manual.append(
                _item(
                    "API service is source-backed but manual",
                    "manual",
                    "high",
                    [f"{endpoint.method} {endpoint.path}" for endpoint in app_ir.api_endpoints],
                    api_files,
                    "Endpoint boundaries were detected, but backend base URL/auth/decoding cannot be safely inherited automatically.",
                    "Wire the real inherited backend configuration and response models manually.",
                )
            )
        else:
            failed.append(
                _item(
                    "API endpoints missing generated service",
                    "failed",
                    "high",
                    [f"{endpoint.method} {endpoint.path}" for endpoint in app_ir.api_endpoints],
                    files,
                    "Source endpoints exist but no generated API service/client was found.",
                    "Regenerate or add an evidence-backed service stub.",
                )
            )
    elif any("APIService" in path or "ApiClient" in path for path in files):
        failed.append(
            _item(
                "API service lacks source evidence",
                "failed",
                "high",
                [],
                [path for path in files if "APIService" in path or "ApiClient" in path],
                "A generated API client exists even though AppIR has no endpoints.",
                "Remove the client or move it to optional/manual stubs.",
            )
        )

    if not _vision_has_screens(vision):
        manual.append(
            _item(
                "UI parity is source-code-based",
                "manual",
                "medium",
                ["No screenshot vision map entries"],
                ["UI_PARITY_REPORT.json"],
                "UI parity is template-based because no real screenshots/vision evidence exists.",
                "Upload screenshots for better visual matching.",
            )
        )
    if ui_parity.get("estimated_ui_similarity", 0) <= 0.45:
        incomplete.append(
            _item(
                "UI similarity is capped",
                "partial",
                "medium",
                [ui_parity.get("estimate_basis", "unknown")],
                ["UI_PARITY_REPORT.json"],
                f"Estimated UI similarity is {ui_parity.get('estimated_ui_similarity', 0):.2f}.",
                "Provide screenshots or manually refine generated UI.",
            )
        )

    if build:
        if build.overall_status in {"passed", "structural_only", "skipped"}:
            completed.append(
                _item(
                    "Build verification recorded",
                    "done" if build.overall_status == "passed" else "partial",
                    "medium",
                    [build.os_name],
                    ["build_verification_report.json"],
                    f"Build verification status is {build.overall_status}.",
                    "Run on macOS with Xcode for real iOS build verification when needed.",
                )
            )
            if build.swiftui_status in {"skipped", "structural_only"} and any("swiftui_app" in path for path in files):
                manual.append(
                    _item(
                        "iOS build skipped",
                        "manual",
                        "medium",
                        [build.os_name],
                        ["build_verification_report.json"],
                        "The generated SwiftUI app was structurally checked, but a real Xcode build did not run.",
                        "Run backend on macOS with Xcode for real verification.",
                    )
                )
        else:
            failed.append(
                _item(
                    "Build verification failed",
                    "failed",
                    "high",
                    [build.human_message],
                    ["build_verification_report.json"],
                    "Build verification reported failure.",
                    "Inspect failing checks and run self-repair or manual fixes.",
                )
            )

    if hallucination.get("risk_items"):
        for risk in hallucination.get("risk_items", [])[:6]:
            manual.append(
                _item(
                    f"Evidence review: {risk.get('name', 'generated item')}",
                    "manual",
                    risk.get("severity", "medium"),
                    [],
                    [risk.get("name", "")],
                    risk.get("reason", "Generated item needs evidence review."),
                    "Confirm source evidence or remove the unsupported generated item.",
                )
            )

    if mode in {"android_to_swiftui", "ios_swiftui"} and app_ir.kmp_candidates:
        incomplete.append(
            _item(
                "KMP optional, not generated",
                "skipped",
                "low" if plan.kmp_plan.recommendation_score <= 60 else "medium",
                app_ir.kmp_candidates[:8],
                ["migration_plan.json"],
                "KMP candidates exist, but SwiftUI migration mode intentionally does not generate a KMP module.",
                "Select Hybrid SwiftUI + KMP if shared Kotlin business logic is desired.",
            )
        )
    if mode in {"kmp_helper_only", "kmp_helper"}:
        completed.append(
            _item(
                "KMP advisory mode completed",
                "done",
                "low",
                app_ir.kmp_candidates[:8],
                ["KMP_RECOMMENDATION_REPORT.md", "kmp_file_map.json", "kmp_refactor_plan.json"],
                "No app scaffold generated because this mode is advisory only.",
                "Use the recommendation report to decide whether to refactor Kotlin into commonMain.",
            )
        )

    for detailed in human.get("detailed_items", [])[:12]:
        manual.append(
            _item(
                detailed.get("title", "Manual item"),
                "manual",
                detailed.get("priority", "medium"),
                detailed.get("source_evidence", []),
                [detailed.get("affected_file", "")],
                detailed.get("reason", ""),
                detailed.get("suggested_fix", ""),
            )
        )

    next_actions = _next_actions(completed, incomplete, failed, manual, plan, ui_parity, build)
    confidence_summary = _confidence_summary(quality, ui_parity, hallucination, build)
    report = MigrationAdvisorReport(
        completed_items=_dedupe_items(completed),
        incomplete_items=_dedupe_items(incomplete),
        failed_items=_dedupe_items(failed),
        manual_intervention_items=_dedupe_items(manual),
        suggested_next_actions=next_actions,
        confidence_summary=confidence_summary,
        mode_specific_guidance=_mode_guidance(plan),
        evidence=_evidence(app_ir, plan, files, ui_parity, quality),
    )
    write_json(output_dir / "migration_advisor_report.json", report)
    write_text(output_dir / "MIGRATION_ADVISOR_REPORT.md", advisor_markdown(report))
    return report


def advisor_markdown(report: MigrationAdvisorReport) -> str:
    return f"""# Migration Advisor Report

## What Was Completed

{_items_markdown(report.completed_items)}

## What Was Not Completed

{_items_markdown(report.incomplete_items)}

## Failed Or Skipped

{_items_markdown(report.failed_items)}

## Needs Human

{_items_markdown(report.manual_intervention_items)}

## Next Actions

{chr(10).join(f"- {item}" for item in report.suggested_next_actions) or "- No next actions recorded."}

## Confidence

{report.confidence_summary}

## Mode Guidance

{report.mode_specific_guidance}

## Evidence

{chr(10).join(f"- {item}" for item in report.evidence) or "- No evidence recorded."}
"""


def _item(title: str, status: str, severity: str, source: list[str], generated: list[str], reason: str, fix: str) -> MigrationAdvisorItem:
    related = list(dict.fromkeys([*(source or []), *(generated or [])]))
    return MigrationAdvisorItem(
        title=title,
        status=status,
        severity=severity,
        source_evidence=list(dict.fromkeys([item for item in source if item]))[:10],
        generated_evidence=list(dict.fromkeys([item for item in generated if item]))[:10],
        reason=reason,
        suggested_fix=fix,
        related_files=related[:12],
    )


def _items_markdown(items: list[MigrationAdvisorItem]) -> str:
    if not items:
        return "- None recorded."
    lines = []
    for item in items:
        evidence = ", ".join(item.source_evidence[:4] + item.generated_evidence[:4]) or "No direct artifact evidence"
        lines.append(
            f"- **{item.title}** ({item.status}, {item.severity})\n"
            f"  - Reason: {item.reason}\n"
            f"  - Evidence: {evidence}\n"
            f"  - Suggested fix: {item.suggested_fix}"
        )
    return "\n".join(lines)


def _next_actions(
    completed: list[MigrationAdvisorItem],
    incomplete: list[MigrationAdvisorItem],
    failed: list[MigrationAdvisorItem],
    manual: list[MigrationAdvisorItem],
    plan: MigrationPlan,
    ui_parity: dict[str, Any],
    build: BuildVerificationReport | None,
) -> list[str]:
    actions: list[str] = []
    if failed:
        actions.append("Fix failed advisor items before relying on the generated output.")
    if not build or build.swiftui_status in {"skipped", "structural_only"}:
        actions.append("Run backend on macOS with Xcode to perform real iOS build verification.")
    if ui_parity.get("estimated_ui_similarity", 0) <= 0.45:
        actions.append("Upload source screenshots to improve UI parity evidence.")
    if plan.target_type in {"android_to_swiftui", "ios_swiftui"} and plan.kmp_plan.recommendation_score > 60:
        actions.append("Consider Hybrid SwiftUI + KMP only if shared Kotlin business logic is a product goal.")
    if manual:
        actions.append("Work through the highest-priority human intervention items in `HUMAN_INTERVENTION_REPORT.md`.")
    return list(dict.fromkeys(actions or ["Review generated files and run target-platform tests."]))


def _confidence_summary(quality: dict[str, Any], ui_parity: dict[str, Any], hallucination: dict[str, Any], build: BuildVerificationReport | None) -> str:
    overall = quality.get("overall_score")
    ui = ui_parity.get("estimated_ui_similarity")
    risk = hallucination.get("hallucination_risk_score")
    build_status = build.overall_status if build else "missing"
    parts = []
    if overall is not None:
        parts.append(f"quality {overall:.2f}")
    if ui is not None:
        parts.append(f"UI {ui:.2f} ({ui_parity.get('estimate_basis', 'unknown')})")
    if risk is not None:
        parts.append(f"hallucination risk {risk:.2f}")
    parts.append(f"build {build_status}")
    return "Advisor confidence is based on " + ", ".join(parts) + "."


def _mode_guidance(plan: MigrationPlan) -> str:
    if plan.target_type in {"android_to_swiftui", "ios_swiftui"}:
        return "KMP is optional for this migration. It is useful only if you want shared Kotlin business logic."
    if plan.target_type in {"kmp_helper_only", "kmp_helper"}:
        return "KMP helper mode is advisory only; no converted SwiftUI/Kotlin app scaffold is generated."
    if plan.target_type == "hybrid_swiftui_kmp":
        return "Hybrid mode generates a SwiftUI scaffold plus KMP shared-module scaffold and integration guidance."
    return "Mode guidance is derived from the selected migration target."


def _evidence(app_ir: AppIR, plan: MigrationPlan, files: list[str], ui_parity: dict[str, Any], quality: dict[str, Any]) -> list[str]:
    evidence = [
        f"source:{app_ir.detected_source_type.value}",
        f"target:{plan.target_type}",
        f"screens:{len(app_ir.screens)}",
        f"models:{len(app_ir.models)}",
        f"endpoints:{len(app_ir.api_endpoints)}",
        f"generated_files:{len(files)}",
        f"kmp_score:{plan.kmp_plan.recommendation_score}",
    ]
    if ui_parity:
        evidence.append(f"ui_parity:{ui_parity.get('estimated_ui_similarity')}")
    if quality:
        evidence.append(f"quality:{quality.get('overall_score')}")
    return evidence


def _dedupe_items(items: list[MigrationAdvisorItem]) -> list[MigrationAdvisorItem]:
    seen: set[tuple[str, str]] = set()
    output: list[MigrationAdvisorItem] = []
    for item in items:
        key = (item.title, item.reason)
        if key not in seen:
            seen.add(key)
            output.append(item)
    return output


def _vision_has_screens(vision: dict[str, Any]) -> bool:
    return bool(vision.get("screenshots"))


def _load_json(path: Path) -> dict[str, Any]:
    return read_json(path) if path.exists() else {}


def _load_manifest(output_dir: Path) -> GeneratedRepoManifest:
    path = output_dir / "generated_repo_manifest.json"
    if not path.exists():
        return GeneratedRepoManifest(generator="none", target_type="unknown", files=[])
    payload = read_json(path)
    if "generator" in payload:
        return GeneratedRepoManifest.model_validate(payload)
    return GeneratedRepoManifest(generator=",".join(payload.get("generators", [])), target_type=",".join(payload.get("target_types", [])), files=payload.get("files", []))


def _load_build(output_dir: Path) -> BuildVerificationReport | None:
    path = output_dir / "build_verification_report.json"
    if not path.exists():
        return None
    return BuildVerificationReport.model_validate(read_json(path))
