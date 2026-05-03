from __future__ import annotations

from pathlib import Path

from app.core.config import Settings
from app.schemas.build_verification import BuildVerificationReport, RepairAttempt, RepairReport
from app.services.filesystem import relative_file_list, write_json, write_text


SAFE_REPAIR_EXTENSIONS = {".swift", ".kt", ".kts", ".xml", ".json", ".md", ".yaml", ".yml", ".gradle", ".properties"}


def attempt_self_repair(
    job_id: str,
    generated_dir: Path,
    build_report: BuildVerificationReport,
    max_attempts: int,
    settings: Settings,
) -> RepairReport:
    generated_dir = generated_dir.resolve()
    if not settings.enable_self_repair:
        report = RepairReport(
            enabled=False,
            final_status="skipped",
            remaining_errors=_build_errors(build_report),
            human_intervention_required=["Self-repair is disabled. Set ENABLE_SELF_REPAIR=true to enable safe generated-file repair attempts."],
        )
        _write_repair_outputs(generated_dir.parent, report)
        return report

    if not generated_dir.exists():
        report = RepairReport(
            enabled=True,
            final_status="skipped",
            remaining_errors=["Generated output directory does not exist."],
            human_intervention_required=["Regenerate the target scaffold before attempting repair."],
        )
        _write_repair_outputs(generated_dir.parent, report)
        return report

    errors = _build_errors(build_report)
    if not errors:
        report = RepairReport(enabled=True, final_status="success")
        _write_repair_outputs(generated_dir.parent, report)
        return report

    attempts: list[RepairAttempt] = []
    remaining = errors
    for attempt_number in range(1, max(1, max_attempts) + 1):
        files_modified, fixed = _deterministic_repair(generated_dir, build_report)
        status = "success" if files_modified else "skipped"
        attempts.append(
            RepairAttempt(
                attempt_number=attempt_number,
                status=status,
                error_summary="; ".join(remaining)[:500],
                files_modified=files_modified,
                errors_fixed=fixed,
                model_provider="deterministic",
                model_used="safe-structural-repair",
                message=(
                    f"Applied {len(files_modified)} safe generated-file repair(s)."
                    if files_modified
                    else "No deterministic safe repair was available for the remaining structural errors."
                ),
            )
        )
        if files_modified:
            remaining = [error for error in remaining if not any(marker in error for marker in fixed)]
            break
        break
    report = RepairReport(
        enabled=True,
        attempts=attempts,
        final_status="success" if any(attempt.files_modified for attempt in attempts) else "skipped",
        remaining_errors=remaining,
        human_intervention_required=[
            "Review repaired generated files before production use.",
            "Self-repair only edits generated scaffolds and cannot fix SDK setup, signing, or missing real credentials.",
        ],
    )
    _write_repair_outputs(generated_dir.parent, report)
    return report


def _safe_generated_files(generated_dir: Path) -> list[str]:
    output: list[str] = []
    for rel in relative_file_list(generated_dir):
        path = generated_dir / rel
        if path.suffix.lower() in SAFE_REPAIR_EXTENSIONS and not any(part.startswith(".") for part in path.parts):
            output.append(rel)
    return output


def _deterministic_repair(generated_dir: Path, build_report: BuildVerificationReport) -> tuple[list[str], list[str]]:
    modified: list[str] = []
    fixed: list[str] = []
    for check in build_report.checks:
        if check.status != "failed":
            continue
        if check.target == "swiftui":
            changed = _repair_swiftui(generated_dir / "swiftui_app", check)
        elif check.target == "kotlin":
            changed = _repair_kotlin(generated_dir / "kotlin_compose_app", check)
        else:
            changed = []
        for path in changed:
            if _is_safe_repair_path(generated_dir, path):
                rel = str(path.resolve().relative_to(generated_dir)).replace("\\", "/")
                if rel not in modified:
                    modified.append(rel)
        if changed:
            fixed.append(check.name)
    return modified, fixed


def _repair_swiftui(root: Path, check) -> list[Path]:
    changed: list[Path] = []
    if check.name == "AppTheme.swift":
        changed.append(write_text(root / "AppTheme.swift", "import SwiftUI\n\nenum AppTheme { static let cornerRadius: CGFloat = 14; static let primaryColor = Color.teal }\n"))
    if check.name in {"PrimaryButton", "AppCard", "AppTextField", "EmptyStateView"}:
        changed.extend(_ensure_swiftui_components(root))
    if check.name == "PreviewData.swift":
        changed.append(write_text(root / "PreviewData.swift", "import Foundation\n\nstruct PreviewItem: Identifiable { let id: String; let title: String; let subtitle: String }\nenum PreviewData { static let sampleItems = [PreviewItem(id: \"1\", title: \"Sample\", subtitle: \"Preview\")]; static let loginHint = \"Mock\"; static let formHint = \"Mock\" }\n"))
    if check.name == "PREVIEW_GUIDE.md":
        changed.append(write_text(root / "PREVIEW_GUIDE.md", "# SwiftUI Preview Guide\n\nOpen a SwiftUI file in Xcode and enable Canvas to use #Preview.\n"))
    if check.name == "SwiftUI preview blocks":
        for path in [root / "ContentView.swift", *list((root / "Screens").glob("*.swift") if (root / "Screens").exists() else [])]:
            if path.exists() and "#Preview" not in path.read_text(encoding="utf-8", errors="ignore"):
                view_name = path.stem
                path.write_text(path.read_text(encoding="utf-8") + f"\n#Preview {{ {view_name}() }}\n", encoding="utf-8")
                changed.append(path)
    if check.name == "Generated manifest":
        changed.append(write_text(root / "generated_repo_manifest.json", "{}\n"))
    return changed


def _ensure_swiftui_components(root: Path) -> list[Path]:
    components = {
        "PrimaryButton.swift": "import SwiftUI\n\nstruct PrimaryButton: View { let title: String; let action: () -> Void; var body: some View { Button(title, action: action) } }\n",
        "AppCard.swift": "import SwiftUI\n\nstruct AppCard<Content: View>: View { @ViewBuilder var content: Content; var body: some View { content.padding() } }\n",
        "AppTextField.swift": "import SwiftUI\n\nstruct AppTextField: View { let title: String; @Binding var text: String; var body: some View { TextField(title, text: $text) } }\n",
        "EmptyStateView.swift": "import SwiftUI\n\nstruct EmptyStateView: View { let title: String; let message: String; var body: some View { VStack { Text(title); Text(message) } } }\n",
    }
    changed = []
    for name, content in components.items():
        path = root / "Components" / name
        if not path.exists():
            changed.append(write_text(path, content))
    return changed


def _repair_kotlin(root: Path, check) -> list[Path]:
    changed: list[Path] = []
    package_dir = root / "app" / "src" / "main" / "java" / "com" / "portpilot" / "generated"
    if check.name == "Theme.kt":
        changed.append(write_text(package_dir / "ui" / "Theme.kt", "package com.portpilot.generated.ui\n\nimport androidx.compose.runtime.Composable\n\n@Composable\nfun PortPilotTheme(content: @Composable () -> Unit) { content() }\n"))
    if check.name == "Compose preview functions":
        screens_dir = package_dir / "screens"
        screen_files = screens_dir.glob("*.kt") if screens_dir.exists() else []
        for path in screen_files:
            if "@Preview" not in path.read_text(encoding="utf-8", errors="ignore"):
                name = path.stem
                path.write_text(path.read_text(encoding="utf-8") + f"\n@Preview(showBackground = true)\n@Composable\nfun {name}Preview() {{ {name}() }}\n", encoding="utf-8")
                changed.append(path)
    return changed


def _is_safe_repair_path(generated_dir: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(generated_dir.resolve())
    except ValueError:
        return False
    return path.suffix.lower() in SAFE_REPAIR_EXTENSIONS and not any(part.startswith(".") for part in path.parts)


def _build_errors(build_report: BuildVerificationReport) -> list[str]:
    return [
        f"{check.target}/{check.name}: {check.message}"
        for check in build_report.checks
        if check.status in {"failed", "requires_manual_action"}
    ]


def _write_repair_outputs(output_dir: Path, report: RepairReport) -> None:
    write_json(output_dir / "repair_report.json", report)
    attempts = "\n".join(
        f"- Attempt {attempt.attempt_number}: {attempt.status} - {attempt.message} Files modified: {', '.join(attempt.files_modified) or 'none'}. Fixed: {', '.join(attempt.errors_fixed) or 'none'}."
        for attempt in report.attempts
    ) or "- No repair attempts were run."
    remaining = "\n".join(f"- {item}" for item in report.remaining_errors) or "- No remaining build errors recorded."
    human = "\n".join(f"- {item}" for item in report.human_intervention_required) or "- No repair-specific manual action recorded."
    write_text(
        output_dir / "BUILD_REPAIR_REPORT.md",
        f"""# Build Repair Report

Enabled: {report.enabled}
Final status: {report.final_status}

## Attempts

{attempts}

## Remaining Errors

{remaining}

## Human Intervention

{human}
""",
    )
