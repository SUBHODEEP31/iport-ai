import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.analyzers import repo_ingestor
from app.analyzers.repo_ingestor import GitHubUrlValidationError, validate_github_url
from app.api import routes_jobs
from app.main import app
from app.services.job_store import JobStore


def test_valid_github_url_validation() -> None:
    assert validate_github_url("https://github.com/openai/openai-python") == "https://github.com/openai/openai-python.git"
    assert validate_github_url("http://github.com/example/repo.git") == "https://github.com/example/repo.git"


@pytest.mark.parametrize(
    "value",
    [
        "git@github.com:owner/repo.git",
        "https://example.com/owner/repo",
        "https://github.com/owner",
        "https://github.com/owner/repo?tab=readme",
        "https://user:pass@github.com/owner/repo",
        "https://github.com/../repo",
    ],
)
def test_invalid_github_url_rejection(value: str) -> None:
    with pytest.raises(GitHubUrlValidationError):
        validate_github_url(value)


def test_github_analyze_uses_mockable_clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    sample = repo_root / "samples" / "android_basic_app"

    def fake_which(name: str) -> str | None:
        return "git.exe" if name == "git" else None

    def fake_run(command, shell, check, capture_output, text, timeout):
        assert shell is False
        assert command[:3] == ["git.exe", "clone", "--depth"]
        target = Path(command[-1])
        shutil.copytree(sample, target)
        (target / ".git").mkdir()
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(repo_ingestor.shutil, "which", fake_which)
    monkeypatch.setattr(repo_ingestor.subprocess, "run", fake_run)

    app.dependency_overrides[routes_jobs.get_job_store] = lambda: JobStore(tmp_path)
    client = TestClient(app)
    response = client.post(
        "/jobs/analyze",
        json={
            "source_type": "github_url",
            "source_location": "https://github.com/example/android-basic-app",
            "screenshots": [],
            "target": "ios_swiftui",
            "notes": "mock clone test",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["ingestion_method"] == "github_clone"
    assert data["clone_status"] == "cloned"
    assert data["clone_error"] is None
    assert "workspaces" in data["resolved_source_path"]
    assert (Path(data["output_dir"]) / "app_ir.json").exists()

    app.dependency_overrides.clear()


def test_github_ingestion_returns_clear_error_when_git_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(repo_ingestor.shutil, "which", lambda name: None)
    app.dependency_overrides[routes_jobs.get_job_store] = lambda: JobStore(tmp_path)
    client = TestClient(app)
    response = client.post(
        "/jobs/analyze",
        json={
            "source_type": "github_url",
            "source_location": "https://github.com/example/android-basic-app",
            "screenshots": [],
            "target": "ios_swiftui",
            "notes": "missing git test",
        },
    )

    assert response.status_code == 400
    assert "Git is not installed" in response.json()["detail"]
    app.dependency_overrides.clear()


def test_invalid_github_url_returns_clear_400(tmp_path: Path) -> None:
    app.dependency_overrides[routes_jobs.get_job_store] = lambda: JobStore(tmp_path)
    client = TestClient(app)
    response = client.post(
        "/jobs/analyze",
        json={
            "source_type": "github_url",
            "source_location": "https://example.com/not/github",
            "screenshots": [],
            "target": "ios_swiftui",
            "notes": "invalid url test",
        },
    )

    assert response.status_code == 400
    assert "Only github.com" in response.json()["detail"]
    app.dependency_overrides.clear()
