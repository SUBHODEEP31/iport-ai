from pathlib import Path

from fastapi.testclient import TestClient

from app.api import routes_jobs
from app.core.config import Settings
from app.main import app
from app.schemas.build_verification import ToolchainStatus
from app.services.job_store import JobStore
from app.verifier import build_verifier
from app.verifier.build_verifier import verify_generated_outputs
from app.verifier.environment_detector import detect_toolchain
from app.verifier.self_repair import attempt_self_repair


def _settings(**kwargs) -> Settings:
    return Settings(ai_mode="off", enable_build_commands=False, enable_xcode_verification=False, **kwargs)


def _swiftui(root: Path) -> None:
    app_dir = root / "generated" / "swiftui_app"
    (app_dir / "Screens").mkdir(parents=True)
    (app_dir / "Components").mkdir(parents=True)
    (app_dir / "PortPilotGeneratedApp.swift").write_text("import SwiftUI\n@main struct AppMain: App {}\n", encoding="utf-8")
    (app_dir / "AppTheme.swift").write_text("import SwiftUI\nenum AppTheme { static let cornerRadius: CGFloat = 12 }\n", encoding="utf-8")
    for name in ["PrimaryButton", "AppCard", "AppTextField", "EmptyStateView"]:
        (app_dir / "Components" / f"{name}.swift").write_text(f"import SwiftUI\nstruct {name}: View {{ var body: some View {{ Text(\"{name}\") }} }}\n", encoding="utf-8")
    (app_dir / "ContentView.swift").write_text("import SwiftUI\nstruct ContentView: View { var body: some View { NavigationStack { LoginScreen() } } }\n#Preview { ContentView() }\n", encoding="utf-8")
    (app_dir / "PreviewData.swift").write_text("import Foundation\nstruct PreviewItem { let title: String }\n", encoding="utf-8")
    (app_dir / "PREVIEW_GUIDE.md").write_text("# SwiftUI Preview Guide\n", encoding="utf-8")
    (app_dir / "Screens" / "LoginScreen.swift").write_text("import SwiftUI\nstruct LoginScreen: View { var body: some View { Text(\"Hi\") } }\n#Preview { LoginScreen() }\n", encoding="utf-8")
    (app_dir / "generated_repo_manifest.json").write_text("{}", encoding="utf-8")


def _kotlin(root: Path) -> None:
    base = root / "generated" / "kotlin_compose_app"
    package_dir = base / "app" / "src" / "main" / "java" / "com" / "portpilot" / "generated"
    (package_dir / "screens").mkdir(parents=True)
    (base / "app" / "src" / "main").mkdir(parents=True, exist_ok=True)
    (package_dir / "ui").mkdir(parents=True, exist_ok=True)
    (package_dir / "MainActivity.kt").write_text("class MainActivity\n", encoding="utf-8")
    (package_dir / "screens" / "LoginScreen.kt").write_text("import androidx.compose.ui.tooling.preview.Preview\n@Composable fun LoginScreen() {}\n@Preview @Composable fun LoginScreenPreview() {}\n", encoding="utf-8")
    (package_dir / "ui" / "Theme.kt").write_text("package com.portpilot.generated.ui\n", encoding="utf-8")
    (base / "settings.gradle.kts").write_text("rootProject.name = \"Demo\"\n", encoding="utf-8")
    (base / "app" / "build.gradle.kts").write_text("plugins {}\n", encoding="utf-8")
    (base / "app" / "src" / "main" / "AndroidManifest.xml").write_text("<manifest />\n", encoding="utf-8")


def _kmp(root: Path) -> None:
    shared = root / "generated" / "kmp_shared_module" / "shared"
    (shared / "src" / "commonMain" / "kotlin" / "models").mkdir(parents=True)
    (shared / "src" / "commonMain" / "kotlin" / "repositories").mkdir(parents=True)
    (shared / "src" / "commonMain" / "kotlin" / "usecases").mkdir(parents=True)
    (shared / "build.gradle.kts").write_text("plugins {}\n", encoding="utf-8")


def test_toolchain_detection_returns_safe_structure() -> None:
    status = detect_toolchain()

    assert status.os_name in {"windows", "macos", "linux", "unknown"}
    assert status.python_version
    assert isinstance(status.git_available, bool)
    assert isinstance(status.warnings, list)


def test_toolchain_route_returns_safe_structure() -> None:
    client = TestClient(app)

    response = client.get("/system/toolchain")

    assert response.status_code == 200
    data = response.json()
    assert data["os_name"] in {"windows", "macos", "linux", "unknown"}
    assert "python_version" in data


def test_non_macos_skips_ios_real_build(monkeypatch, tmp_path: Path) -> None:
    _swiftui(tmp_path)
    monkeypatch.setattr(
        build_verifier,
        "detect_toolchain",
        lambda output_dir: ToolchainStatus(os_name="windows", os_raw="Windows", is_windows=True),
    )

    report = verify_generated_outputs("job1", tmp_path, _settings())

    assert report.swiftui_status == "structural_only"
    assert any(check.status == "skipped_platform_unavailable" for check in report.checks)
    assert "macOS + Xcode" in report.human_message


def test_swiftui_missing_files_create_failed_checks(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "generated" / "swiftui_app").mkdir(parents=True)
    monkeypatch.setattr(
        build_verifier,
        "detect_toolchain",
        lambda output_dir: ToolchainStatus(os_name="linux", os_raw="Linux", is_linux=True),
    )

    report = verify_generated_outputs("job1", tmp_path, _settings())

    assert report.overall_status == "failed"
    assert any(check.target == "swiftui" and check.status == "failed" for check in report.checks)


def test_swiftui_preview_blocks_are_required(monkeypatch, tmp_path: Path) -> None:
    _swiftui(tmp_path)
    screen = tmp_path / "generated" / "swiftui_app" / "Screens" / "LoginScreen.swift"
    screen.write_text("import SwiftUI\nstruct LoginScreen: View { var body: some View { Text(\"Hi\") } }\n", encoding="utf-8")
    monkeypatch.setattr(
        build_verifier,
        "detect_toolchain",
        lambda output_dir: ToolchainStatus(os_name="linux", os_raw="Linux", is_linux=True),
    )

    report = verify_generated_outputs("job1", tmp_path, _settings())

    assert report.overall_status == "failed"
    assert any(check.name == "SwiftUI preview blocks" and check.status == "failed" for check in report.checks)


def test_kotlin_and_kmp_structural_verification(tmp_path: Path) -> None:
    _kotlin(tmp_path)
    _kmp(tmp_path)

    report = verify_generated_outputs("job1", tmp_path, _settings())

    assert report.kotlin_status == "structural_only"
    assert report.kmp_status == "structural_only"
    assert any(check.name == "Gradle command build" and check.status == "structural_only" for check in report.checks)


def test_self_repair_skipped_when_disabled_and_does_not_edit_workspace(tmp_path: Path) -> None:
    _swiftui(tmp_path)
    report = verify_generated_outputs("job1", tmp_path, _settings())
    source_file = tmp_path / "work" / "source" / "Main.kt"
    source_file.parent.mkdir(parents=True)
    source_file.write_text("do not edit", encoding="utf-8")

    repair = attempt_self_repair("job1", tmp_path / "generated", report, 2, _settings(enable_self_repair=False))

    assert repair.final_status == "skipped"
    assert source_file.read_text(encoding="utf-8") == "do not edit"


def test_self_repair_creates_missing_swiftui_theme_and_preview(tmp_path: Path) -> None:
    _swiftui(tmp_path)
    theme = tmp_path / "generated" / "swiftui_app" / "AppTheme.swift"
    theme.unlink()
    screen = tmp_path / "generated" / "swiftui_app" / "Screens" / "LoginScreen.swift"
    screen.write_text("import SwiftUI\nstruct LoginScreen: View { var body: some View { Text(\"Hi\") } }\n", encoding="utf-8")
    report = verify_generated_outputs("job1", tmp_path, _settings())

    repair = attempt_self_repair("job1", tmp_path / "generated", report, 2, _settings(enable_self_repair=True))

    assert repair.final_status == "success"
    assert (tmp_path / "generated" / "swiftui_app" / "AppTheme.swift").exists()
    assert "#Preview" in screen.read_text(encoding="utf-8")
    assert all("work/source" not in path for attempt in repair.attempts for path in attempt.files_modified)


def test_build_verification_route_works(tmp_path: Path) -> None:
    app.dependency_overrides[routes_jobs.get_job_store] = lambda: JobStore(tmp_path)
    client = TestClient(app)
    repo_root = Path(__file__).resolve().parents[2]
    sample = repo_root / "samples" / "android_basic_app"
    payload = {
        "source_type": "local_path",
        "source_location": str(sample),
        "screenshots": [],
        "target": "ios_swiftui",
        "notes": "build verification test",
    }

    generated = client.post("/jobs/generate", json=payload)
    assert generated.status_code == 200
    job_id = generated.json()["job_id"]
    response = client.get(f"/jobs/{job_id}/build-verification")

    assert response.status_code == 200
    assert response.json()["build_report"]["job_id"] == job_id
    assert "repair_report" in response.json()

    app.dependency_overrides.clear()
