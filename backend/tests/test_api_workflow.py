from pathlib import Path
from io import BytesIO
from zipfile import ZipFile

from fastapi.testclient import TestClient

from app.api import routes_jobs
from app.main import app
from app.services.job_store import JobStore


def test_analyze_plan_generate_api_workflow(tmp_path: Path) -> None:
    app.dependency_overrides[routes_jobs.get_job_store] = lambda: JobStore(tmp_path)
    client = TestClient(app)
    repo_root = Path(__file__).resolve().parents[2]
    sample = repo_root / "samples" / "android_basic_app"

    payload = {
        "source_type": "local_path",
        "source_location": str(sample),
        "screenshots": ["login.png", "dashboard.png"],
        "target": "ios_swiftui",
        "notes": "api workflow test",
    }

    analyze = client.post("/jobs/analyze", json=payload)
    assert analyze.status_code == 200
    analyze_data = analyze.json()
    assert analyze_data["status"] == "analyzed"

    action_payload = {**payload, "job_id": analyze_data["job_id"]}
    plan = client.post("/jobs/plan", json=action_payload)
    assert plan.status_code == 200
    assert plan.json()["status"] == "planned"

    generate = client.post("/jobs/generate", json=action_payload)
    assert generate.status_code == 200
    generate_data = generate.json()
    assert generate_data["status"] == "generated"

    output_dir = Path(generate_data["output_dir"])
    for name in [
        "app_ir.json",
        "migration_plan.json",
        "MIGRATION_REPORT.md",
        "HUMAN_INTERVENTION_REPORT.md",
        "PARITY_REPORT.json",
        "generated_repo_manifest.json",
        "agent_trace.json",
        "optimization_metrics.json",
        "build_verification_report.json",
        "repair_report.json",
        "memory_patterns_used.json",
        "quality_score.json",
        "hallucination_guard.json",
        "hallucination_guard_report.json",
        "screenshot_vision_map.json",
        "UI_PARITY_REPORT.json",
        "screen_blueprints.json",
    ]:
        assert (output_dir / name).exists()

    assert (output_dir / "generated" / "swiftui_app").exists()
    assert (output_dir / "generated" / "kmp_shared_module").exists()

    reports = client.get(f"/jobs/{analyze_data['job_id']}/reports")
    assert reports.status_code == 200
    assert "app_ir.json" in reports.json()["reports"]

    tree = client.get(f"/jobs/{analyze_data['job_id']}/generated-tree")
    assert tree.status_code == 200
    tree_text = tree.text
    assert "generated" in tree_text
    assert "swiftui_app" in tree_text
    assert "kmp_shared_module" in tree_text

    preview_file = next(output_dir.joinpath("generated").rglob("*.swift"))
    preview_path = str(preview_file.relative_to(output_dir)).replace("\\", "/")
    preview = client.get(f"/jobs/{analyze_data['job_id']}/generated-file", params={"path": preview_path})
    assert preview.status_code == 200
    assert preview.json()["path"] == preview_path
    assert "import SwiftUI" in preview.json()["content"]

    traversal = client.get(f"/jobs/{analyze_data['job_id']}/generated-file", params={"path": "../backend/.env"})
    assert traversal.status_code == 400

    secret = "zip-secret-never-include"
    (output_dir / ".env").write_text(secret, encoding="utf-8")
    (output_dir / "work" / "source").mkdir(parents=True, exist_ok=True)
    (output_dir / "work" / "source" / "secret.txt").write_text(secret, encoding="utf-8")
    (output_dir / "generated" / "swiftui_app" / "secret.properties").write_text(secret, encoding="utf-8")
    download = client.get(f"/jobs/{analyze_data['job_id']}/download")
    assert download.status_code == 200
    with ZipFile(BytesIO(download.content)) as archive:
        names = archive.namelist()
        assert any(name.startswith("generated/swiftui_app/") for name in names)
        assert "app_ir.json" in names
        assert "migration_plan.json" in names
        assert "generated_repo_manifest.json" in names
        assert "build_verification_report.json" in names
        assert "repair_report.json" in names
        assert "quality_score.json" in names
        assert "hallucination_guard.json" in names
        assert "UI_PARITY_REPORT.json" in names
        assert "screenshot_vision_map.json" in names
        assert not any(name.startswith("work/") for name in names)
        assert ".env" not in names
        assert not any("secret" in name.lower() for name in names)
        assert secret not in "".join(
            archive.read(name).decode("utf-8", errors="ignore")
            for name in names
            if name.endswith((".swift", ".kt", ".kts", ".md", ".json", ".txt", ".xml", ".yml", ".yaml", ".properties", ".gradle"))
        )

    trace = client.get(f"/jobs/{analyze_data['job_id']}/trace")
    assert trace.status_code == 200
    trace_data = trace.json()
    assert trace_data["trace"]["events"]
    assert trace_data["metrics"]["screens_detected"] >= 1
    step_names = {event["step_name"] for event in trace_data["trace"]["events"]}
    assert "repo_ingestion" in step_names
    assert "source_analysis" in step_names
    assert "target_generation" in step_names
    assert "report_generation" in step_names

    migration_report = (output_dir / "MIGRATION_REPORT.md").read_text(encoding="utf-8")
    assert "## Agent Execution Summary" in migration_report
    assert "## SwiftUI Preview Readiness" in migration_report
    assert "## Agent Tooling Summary" in migration_report
    assert "## Optimization Metrics" in migration_report
    assert "## Build Verification Summary" in migration_report
    assert "## Memory Patterns Used" in migration_report
    assert "## Quality Score" in migration_report
    assert "## Hallucination Risk Analysis" in migration_report
    assert "## Vision/OCR Screen Understanding" in migration_report
    assert "## UI Parity Summary" in migration_report
    assert "## Feature Preservation" in migration_report

    build = client.get(f"/jobs/{analyze_data['job_id']}/build-verification")
    assert build.status_code == 200
    assert build.json()["build_report"]["overall_status"] in {"passed", "failed", "partial", "skipped", "structural_only"}

    app.dependency_overrides.clear()


def test_api_responses_do_not_return_ai_keys(tmp_path: Path, monkeypatch) -> None:
    app.dependency_overrides[routes_jobs.get_job_store] = lambda: JobStore(tmp_path)
    client = TestClient(app)
    repo_root = Path(__file__).resolve().parents[2]
    sample = repo_root / "samples" / "android_basic_app"
    secret = "dummy-key-never-return"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    monkeypatch.setenv("OPENROUTER_API_KEY", secret)
    monkeypatch.setenv("OPENAI_API_KEY", secret)

    payload = {
        "source_type": "local_path",
        "source_location": str(sample),
        "screenshots": [],
        "target": "ios_swiftui",
        "notes": "no secrets here",
    }

    analyze = client.post("/jobs/analyze", json=payload)
    assert analyze.status_code == 200
    job_id = analyze.json()["job_id"]
    reports = client.get(f"/jobs/{job_id}/reports")
    trace = client.get(f"/jobs/{job_id}/trace")
    build = client.get(f"/jobs/{job_id}/build-verification")

    assert secret not in analyze.text
    assert secret not in reports.text
    assert secret not in trace.text
    assert secret not in build.text
    assert "GEMINI_API_KEY" not in analyze.text
    assert "OPENROUTER_API_KEY" not in analyze.text
    assert "OPENAI_API_KEY" not in analyze.text
    assert "GEMINI_API_KEY" not in reports.text
    assert "OPENROUTER_API_KEY" not in reports.text
    assert "OPENAI_API_KEY" not in reports.text
    assert "GEMINI_API_KEY" not in trace.text
    assert "OPENROUTER_API_KEY" not in trace.text
    assert "OPENAI_API_KEY" not in trace.text
    assert "GEMINI_API_KEY" not in build.text
    assert "OPENROUTER_API_KEY" not in build.text
    assert "OPENAI_API_KEY" not in build.text

    app.dependency_overrides.clear()
