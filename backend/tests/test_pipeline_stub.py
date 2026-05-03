from pathlib import Path

from app.schemas.job import JobInput, MigrationTarget, SourceInputType
from app.pipeline.run_pipeline import run_full_pipeline


def test_pipeline_generates_reports_for_android_sample(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    sample = repo_root / "samples" / "android_basic_app"
    result = run_full_pipeline(
        JobInput(
            source_type=SourceInputType.local_path,
            source_location=str(sample),
            screenshots=["login.png"],
            target=MigrationTarget.ios_swiftui,
            notes="test",
        ),
        tmp_path,
    )

    assert (tmp_path / "app_ir.json").exists()
    assert (tmp_path / "migration_plan.json").exists()
    assert (tmp_path / "MIGRATION_REPORT.md").exists()
    assert result["app_ir"].detected_source_type.value == "android"
    assert result["manifests"]

