from __future__ import annotations

import subprocess
import re
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from app.core.config import Settings
from app.schemas.build_verification import BuildCheck, BuildVerificationReport
from app.services.filesystem import write_json
from app.verifier.environment_detector import detect_toolchain
from app.verifier.swift_safety_scanner import scan_swift_safety


BUILD_REPORT_FILE = "build_verification_report.json"
XCODE_LOG_FILE = "BUILD_LOG_XCODE.txt"
XCODE_ERRORS_FILE = "BUILD_ERRORS_XCODE.md"
GRADLE_LOG_FILE = "BUILD_LOG_GRADLE.txt"


def verify_generated_outputs(job_id: str, output_dir: Path, config: Settings) -> BuildVerificationReport:
    output_dir = output_dir.resolve()
    toolchain = detect_toolchain(output_dir)
    checks: list[BuildCheck] = []
    targets: list[str] = []

    swiftui_status = _verify_swiftui(output_dir, config, toolchain, checks)
    if swiftui_status != "skipped":
        targets.append("swiftui")
    kotlin_status = _verify_kotlin(output_dir, config, checks)
    if kotlin_status != "skipped":
        targets.append("kotlin")
    kmp_status = _verify_kmp(output_dir, config, checks)
    if kmp_status != "skipped":
        targets.append("kmp")

    overall = _overall_status(checks)
    artifact_status, artifact_reason = _artifact_status(output_dir, checks, swiftui_status)
    human_message = _human_message(toolchain.os_name, swiftui_status, config)
    report = BuildVerificationReport(
        job_id=job_id,
        overall_status=overall,
        artifact_status=artifact_status,
        artifact_status_reason=artifact_reason,
        os_name=toolchain.os_name,
        target_platforms_checked=targets,
        swiftui_status=swiftui_status,
        kotlin_status=kotlin_status,
        kmp_status=kmp_status,
        checks=checks,
        xcode_available=toolchain.xcodebuild_available,
        simulator_available=toolchain.ios_simulator_available,
        build_commands_enabled=config.enable_build_commands,
        self_repair_enabled=config.enable_self_repair,
        repair_attempts_used=0,
        human_message=human_message,
        requires_human_action=any(check.status in {"failed", "requires_manual_action", "skipped_platform_unavailable"} for check in checks),
        created_at=datetime.now(UTC).isoformat(),
        screenshot_path="generated/swiftui_app/generated_ios_screenshot.png"
        if (output_dir / "generated" / "swiftui_app" / "generated_ios_screenshot.png").exists()
        else None,
    )
    write_json(output_dir / BUILD_REPORT_FILE, report)
    _write_build_verification_markdown(output_dir, report)
    return report


def save_build_report(output_dir: Path, report: BuildVerificationReport) -> None:
    write_json(output_dir / BUILD_REPORT_FILE, report)
    _write_build_verification_markdown(output_dir, report)


def _verify_swiftui(output_dir: Path, config: Settings, toolchain, checks: list[BuildCheck]) -> str:
    root = output_dir / "generated" / "swiftui_app"
    if not root.exists():
        checks.append(_check("swiftui folder", "swiftui", "skipped", "SwiftUI scaffold was not generated."))
        return "skipped"

    required = [
        ("SwiftUI app folder", root),
        ("App entry file", root / "PortPilotGeneratedApp.swift"),
        ("ContentView", root / "ContentView.swift"),
        ("AppTheme.swift", root / "AppTheme.swift"),
        ("PrimaryButton", root / "Components" / "PrimaryButton.swift"),
        ("AppCard", root / "Components" / "AppCard.swift"),
        ("AppTextField", root / "Components" / "AppTextField.swift"),
        ("EmptyStateView", root / "Components" / "EmptyStateView.swift"),
        ("PreviewData.swift", root / "PreviewData.swift"),
        ("PREVIEW_GUIDE.md", root / "PREVIEW_GUIDE.md"),
        ("Generated manifest", root / "generated_repo_manifest.json"),
    ]
    for name, path in required:
        checks.append(_exists_check(name, "swiftui", output_dir, path))
    if not (root / "PortPilotGeneratedApp.swift").exists() and (root / "ShoppingApp.swift").exists():
        checks.append(_exists_check("ShoppingApp.swift", "swiftui", output_dir, root / "ShoppingApp.swift"))
    screen_files = []
    for folder_name in ["Screens", "Views"]:
        folder = root / folder_name
        if folder.exists():
            screen_files.extend(path for path in folder.glob("*.swift") if not path.name.endswith("ViewModel.swift"))
    checks.append(
        _check(
            "SwiftUI screen files",
            "swiftui",
            "passed" if screen_files else "failed",
            f"{len(screen_files)} SwiftUI screen files found." if screen_files else "No SwiftUI screen files found.",
            file_path="generated/swiftui_app/Screens",
        )
    )
    preview_files = [path for path in [root / "ContentView.swift", *screen_files] if path.exists()]
    missing_previews = [path for path in preview_files if "#Preview" not in path.read_text(encoding="utf-8", errors="ignore")]
    checks.append(
        _check(
            "SwiftUI preview blocks",
            "swiftui",
            "passed" if preview_files and not missing_previews else "failed",
            (
                f"{len(preview_files)} SwiftUI files include #Preview blocks."
                if preview_files and not missing_previews
                else f"Missing #Preview blocks in: {', '.join(path.name for path in missing_previews) or 'generated SwiftUI files'}."
            ),
            file_path="generated/swiftui_app",
        )
    )
    duplicate_properties = _find_duplicate_swift_properties(root)
    checks.append(
        _check(
            "Duplicate Swift properties",
            "swiftui",
            "failed" if duplicate_properties else "passed",
            (
                "Duplicate Swift properties found: " + ", ".join(duplicate_properties)
                if duplicate_properties
                else "No duplicate Swift properties found."
            ),
            file_path="generated/swiftui_app",
        )
    )
    placeholder_hits = _find_placeholder_screen_text(screen_files)
    checks.append(
        _check(
            "Placeholder screen text",
            "swiftui",
            "failed" if placeholder_hits else "passed",
            (
                "Placeholder screen text remains in: " + ", ".join(placeholder_hits)
                if placeholder_hits
                else "No placeholder screen text found in generated screens."
            ),
            file_path="generated/swiftui_app/Screens",
        )
    )
    content_start_ok = _content_view_starts_at_main(root / "ContentView.swift")
    checks.append(
        _check(
            "ContentView starts at main screen",
            "swiftui",
            "passed" if content_start_ok else "failed",
            (
                "ContentView starts from a main screen container."
                if content_start_ok
                else "ContentView appears to list generated composables instead of starting at the main app screen."
            ),
            file_path="generated/swiftui_app/ContentView.swift",
        )
    )
    safety = scan_swift_safety(root)
    checks.append(
        _check(
            "Swift Java/Kotlin token safety",
            "swiftui",
            "failed" if safety.has_issues else "passed",
            (
                "Forbidden Java/Kotlin tokens found: " + "; ".join(f"{issue['path']} -> {', '.join(issue['tokens'])}" for issue in safety.issues[:8])
                if safety.has_issues
                else "No forbidden Java/Kotlin tokens found in Swift files."
            ),
            file_path="generated/swiftui_app",
        )
    )

    if not toolchain.is_macos:
        checks.append(
            _check(
                "xcodebuild",
                "swiftui",
                "skipped_platform_unavailable",
                "Real iOS build verification requires macOS + Xcode. Structural verification completed.",
            )
        )
        return "skipped_platform_unavailable" if _has_failed_structural(checks, "swiftui") else "structural_only"
    if not toolchain.xcodebuild_available:
        checks.append(_check("xcodebuild", "swiftui", "requires_manual_action", "xcodebuild was not found. Install Xcode."))
        return "structural_only" if not _has_failed_structural(checks, "swiftui") else "failed"
    if not config.enable_xcode_verification:
        checks.append(_check("xcodebuild", "swiftui", "structural_only", "ENABLE_XCODE_VERIFICATION=false; real Xcode build skipped."))
        return "structural_only" if not _has_failed_structural(checks, "swiftui") else "failed"

    command = _xcode_command(root, config)
    if command is None:
        checks.append(_check("xcodebuild", "swiftui", "structural_only", "No .xcodeproj, .xcworkspace, or Package.swift found for command build."))
        return "structural_only" if not _has_failed_structural(checks, "swiftui") else "failed"
    result = _run_safe(command, root, config.xcode_build_timeout_seconds)
    (root / XCODE_LOG_FILE).write_text((result["stdout_tail"] or "") + "\n" + (result["stderr_tail"] or ""), encoding="utf-8")
    status = "passed" if result["returncode"] == 0 else "failed"
    if status == "failed":
        (root / XCODE_ERRORS_FILE).write_text(f"# Xcode Build Errors\n\n{result['stderr_tail'] or result['stdout_tail']}", encoding="utf-8")
    checks.append(
        BuildCheck(
            name="xcodebuild",
            target="swiftui",
            status=status,
            message="xcodebuild completed." if status == "passed" else "xcodebuild failed; see BUILD_ERRORS_XCODE.md.",
            command=" ".join(command),
            stdout_tail=result["stdout_tail"],
            stderr_tail=result["stderr_tail"],
            duration_ms=result["duration_ms"],
        )
    )
    if status == "passed" and config.enable_ios_simulator_screenshot:
        _maybe_capture_simulator_screenshot(root, toolchain, checks)
    return status


def _verify_kotlin(output_dir: Path, config: Settings, checks: list[BuildCheck]) -> str:
    root = output_dir / "generated" / "kotlin_compose_app"
    if not root.exists():
        checks.append(_check("Kotlin app folder", "kotlin", "skipped", "Kotlin app scaffold was not generated."))
        return "skipped"
    package_dir = root / "app" / "src" / "main"
    required = [
        ("MainActivity.kt", package_dir / "java" / "com" / "portpilot" / "generated" / "MainActivity.kt"),
        ("AndroidManifest.xml", package_dir / "AndroidManifest.xml"),
        ("settings.gradle.kts", root / "settings.gradle.kts"),
        ("app/build.gradle.kts", root / "app" / "build.gradle.kts"),
        ("Theme.kt", package_dir / "java" / "com" / "portpilot" / "generated" / "ui" / "Theme.kt"),
    ]
    for name, path in required:
        checks.append(_exists_check(name, "kotlin", output_dir, path))
    screen_files = list((package_dir / "java" / "com" / "portpilot" / "generated" / "screens").glob("*.kt"))
    checks.append(_check("Compose screen files", "kotlin", "passed" if screen_files else "failed", f"{len(screen_files)} Compose screen files found."))
    missing_previews = [path.name for path in screen_files if "@Preview" not in path.read_text(encoding="utf-8", errors="ignore")]
    checks.append(
        _check(
            "Compose preview functions",
            "kotlin",
            "passed" if screen_files and not missing_previews else "failed",
            f"{len(screen_files)} Compose screen previews found." if screen_files and not missing_previews else f"Missing @Preview in: {', '.join(missing_previews) or 'Compose screen files'}.",
        )
    )
    return _maybe_run_gradle(root, "kotlin", config, checks)


def _verify_kmp(output_dir: Path, config: Settings, checks: list[BuildCheck]) -> str:
    root = output_dir / "generated" / "kmp_shared_module"
    shared = root / "shared"
    if not root.exists():
        checks.append(_check("KMP module folder", "kmp", "skipped", "KMP shared module was not generated."))
        return "skipped"
    required = [
        ("shared/build.gradle.kts", shared / "build.gradle.kts"),
        ("commonMain", shared / "src" / "commonMain"),
        ("common models folder", shared / "src" / "commonMain" / "kotlin" / "models"),
        ("common repositories folder", shared / "src" / "commonMain" / "kotlin" / "repositories"),
        ("common usecases folder", shared / "src" / "commonMain" / "kotlin" / "usecases"),
    ]
    for name, path in required:
        checks.append(_exists_check(name, "kmp", output_dir, path))
    return _maybe_run_gradle(shared, "kmp", config, checks)


def _maybe_run_gradle(root: Path, target: str, config: Settings, checks: list[BuildCheck]) -> str:
    failed_structural = _has_failed_structural(checks, target)
    if not config.enable_build_commands:
        checks.append(_check("Gradle command build", target, "structural_only", "ENABLE_BUILD_COMMANDS=false; command build skipped."))
        return "failed" if failed_structural else "structural_only"
    command = _gradle_command(root)
    if command is None:
        checks.append(_check("Gradle wrapper", target, "structural_only", "No Gradle wrapper found; command build skipped."))
        return "failed" if failed_structural else "structural_only"
    result = _run_safe(command, root, config.build_command_timeout_seconds)
    (root / GRADLE_LOG_FILE).write_text((result["stdout_tail"] or "") + "\n" + (result["stderr_tail"] or ""), encoding="utf-8")
    status = "passed" if result["returncode"] == 0 else "failed"
    checks.append(
        BuildCheck(
            name="Gradle check",
            target=target,
            status=status,
            message="Gradle check completed." if status == "passed" else "Gradle check failed.",
            command=" ".join(command),
            stdout_tail=result["stdout_tail"],
            stderr_tail=result["stderr_tail"],
            duration_ms=result["duration_ms"],
        )
    )
    if status == "failed" or failed_structural:
        return "failed"
    return "passed"


def _xcode_command(root: Path, config: Settings) -> list[str] | None:
    workspace = next(root.glob("*.xcworkspace"), None)
    project = next(root.glob("*.xcodeproj"), None)
    if workspace:
        return ["xcodebuild", "-workspace", workspace.name, "-scheme", root.name, "-destination", f"platform=iOS Simulator,name={config.ios_simulator_name}", "build"]
    if project:
        return ["xcodebuild", "-project", project.name, "-scheme", root.name, "-destination", f"platform=iOS Simulator,name={config.ios_simulator_name}", "build"]
    if (root / "Package.swift").exists():
        return ["swift", "build"]
    return None


def _gradle_command(root: Path) -> list[str] | None:
    if (root / "gradlew.bat").exists():
        return [str(root / "gradlew.bat"), "check", "--no-daemon"]
    if (root / "gradlew").exists():
        return [str(root / "gradlew"), "check", "--no-daemon"]
    return None


def _run_safe(command: list[str], cwd: Path, timeout: int) -> dict:
    started = perf_counter()
    try:
        result = subprocess.run(command, cwd=str(cwd), shell=False, capture_output=True, text=True, timeout=timeout)
        return {
            "returncode": result.returncode,
            "stdout_tail": _tail(result.stdout),
            "stderr_tail": _tail(result.stderr),
            "duration_ms": int((perf_counter() - started) * 1000),
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "returncode": 124,
            "stdout_tail": _tail(exc.stdout if isinstance(exc.stdout, str) else ""),
            "stderr_tail": f"Command timed out after {timeout} seconds.",
            "duration_ms": int((perf_counter() - started) * 1000),
        }
    except OSError as exc:
        return {"returncode": 127, "stdout_tail": "", "stderr_tail": str(exc), "duration_ms": int((perf_counter() - started) * 1000)}


def _maybe_capture_simulator_screenshot(root: Path, toolchain, checks: list[BuildCheck]) -> None:
    if not toolchain.xcrun_available or not toolchain.ios_simulator_available:
        checks.append(
            _check(
                "iOS simulator screenshot",
                "swiftui",
                "requires_manual_action",
                "Simulator screenshot requested, but xcrun or an available iOS simulator was not detected.",
            )
        )
        return
    result = _run_safe(["xcrun", "simctl", "io", "booted", "screenshot", "generated_ios_screenshot.png"], root, 30)
    status = "passed" if result["returncode"] == 0 and (root / "generated_ios_screenshot.png").exists() else "requires_manual_action"
    checks.append(
        BuildCheck(
            name="iOS simulator screenshot",
            target="swiftui",
            status=status,
            message="Simulator screenshot captured." if status == "passed" else "Simulator screenshot could not be captured; run manually after launching the app.",
            file_path="generated/swiftui_app/generated_ios_screenshot.png" if status == "passed" else None,
            command="xcrun simctl io booted screenshot generated_ios_screenshot.png",
            stdout_tail=result["stdout_tail"],
            stderr_tail=result["stderr_tail"],
            duration_ms=result["duration_ms"],
        )
    )


def _exists_check(name: str, target: str, output_dir: Path, path: Path) -> BuildCheck:
    exists = path.exists()
    return _check(
        name,
        target,
        "passed" if exists else "failed",
        f"{name} exists." if exists else f"{name} is missing.",
        file_path=str(path.relative_to(output_dir)).replace("\\", "/") if path.exists() or output_dir in path.parents else None,
    )


def _find_duplicate_swift_properties(root: Path) -> list[str]:
    duplicates: list[str] = []
    for path in root.rglob("*.swift"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        names = re.findall(r"^\s*(?:@[A-Za-z0-9_()\".,: ]+\s+)*(?:private\s+)?(?:var|let)\s+([A-Za-z_][A-Za-z0-9_]*)\s*:", text, re.MULTILINE)
        repeated = sorted({name for name in names if name != "body" and names.count(name) > 1})
        duplicates.extend(f"{path.name}:{name}" for name in repeated)
    return duplicates


def _find_placeholder_screen_text(screen_files: list[Path]) -> list[str]:
    markers = [
        "Generated screen scaffold",
        "Review source UI and replace placeholders",
        "Generated detail placeholder",
        "Generated scaffold",
        "Manual UI review required",
    ]
    hits: list[str] = []
    for path in screen_files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        if any(marker in text for marker in markers):
            hits.append(path.name)
    return hits


def _content_view_starts_at_main(path: Path) -> bool:
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8", errors="ignore")
    if 'NavigationLink("' in text:
        return False
    return "NavigationStack" in text or "NavigationSplitView" in text or "TabView" in text or "IPadSidebarRootView" in text


def _check(name: str, target: str, status: str, message: str, file_path: str | None = None) -> BuildCheck:
    return BuildCheck(name=name, target=target, status=status, message=message, file_path=file_path)


def _has_failed_structural(checks: list[BuildCheck], target: str) -> bool:
    return any(check.target == target and check.status == "failed" and check.command is None for check in checks)


def _overall_status(checks: list[BuildCheck]) -> str:
    if not checks:
        return "skipped"
    if any(check.status == "failed" for check in checks):
        return "failed"
    if all(check.status in {"skipped", "skipped_platform_unavailable"} for check in checks):
        return "skipped"
    if any(check.status in {"structural_only", "skipped_platform_unavailable", "requires_manual_action"} for check in checks):
        return "structural_only"
    return "passed"


def _artifact_status(output_dir: Path, checks: list[BuildCheck], swiftui_status: str) -> tuple[str, str]:
    swift_root = output_dir / "generated" / "swiftui_app"
    mapping_exists = (output_dir / "conversion_mapping.json").exists() or (output_dir / "CONVERSION_MAPPING.md").exists()
    if any(check.target == "swiftui" and check.status == "failed" for check in checks):
        return "FAILED", "Swift generation or structural verification failed. Review failed checks before using the artifact."
    if any(check.target == "swiftui" and check.name == "xcodebuild" and check.status == "passed" and check.command for check in checks):
        return "BUILDABLE", "A real macOS build command passed."
    if swift_root.exists():
        if any(check.name == "xcodebuild" and check.status in {"skipped_platform_unavailable", "structural_only", "requires_manual_action"} for check in checks):
            return "PREVIEW_ONLY", "Xcode build verification skipped because macOS/Xcode unavailable."
        return "PREVIEW_ONLY", "Swift project generated; no successful real Xcode build was recorded."
    if mapping_exists:
        return "MAPPING_ONLY", "Mapping reports were generated but no Swift project was found."
    return "FAILED", "No generated Swift project or mapping report was found."


def _write_build_verification_markdown(output_dir: Path, report: BuildVerificationReport) -> None:
    checks = "\n".join(f"- {check.target}/{check.name}: {check.status} - {check.message}" for check in report.checks)
    text = f"""# Build Verification

- Final status: {report.artifact_status}
- Reason: {report.artifact_status_reason or report.human_message}
- OS detected: {report.os_name}
- Overall structural status: {report.overall_status}
- SwiftUI status: {report.swiftui_status}
- Xcode available: {report.xcode_available}
- Simulator available: {report.simulator_available}
- Build commands enabled: {report.build_commands_enabled}

## Rule

This artifact is marked `BUILDABLE` only when a real macOS build command succeeds. Structural checks on Windows/Linux are reported as `PREVIEW_ONLY`.

## Checks

{checks or "- No checks were recorded."}
"""
    (output_dir / "BUILD_VERIFICATION.md").write_text(text, encoding="utf-8")


def _human_message(os_name: str, swiftui_status: str, config: Settings) -> str:
    if os_name == "windows" and swiftui_status in {"structural_only", "skipped_platform_unavailable"}:
        return "Skipped: macOS + Xcode required. iOS real build skipped. Generated SwiftUI structure was verified. Run PortPilot backend on macOS with Xcode to perform real iOS build verification."
    if os_name == "macos" and not config.enable_xcode_verification:
        return "Structural verification completed. Set ENABLE_XCODE_VERIFICATION=true to attempt real Xcode builds."
    return "Build verification completed. Review failed or manual checks before production use."


def _tail(value: str | None, limit: int = 4000) -> str:
    if not value:
        return ""
    return value[-limit:]
