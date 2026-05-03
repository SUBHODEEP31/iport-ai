import shutil
import subprocess
from pathlib import Path
from dataclasses import dataclass
from urllib.parse import urlparse

from app.core.paths import ensure_dir
from app.schemas.job import JobInput, SourceInputType

GIT_CLONE_TIMEOUT_SECONDS = 120


@dataclass(frozen=True)
class IngestionResult:
    source_path: Path
    original_source_location: str
    resolved_source_path: str
    ingestion_method: str
    clone_status: str | None = None
    clone_error: str | None = None


class GitHubUrlValidationError(ValueError):
    pass


def ingest_repo(job_input: JobInput, working_dir: Path) -> Path:
    return ingest_repo_with_metadata(job_input, working_dir).source_path


def ingest_repo_with_metadata(
    job_input: JobInput,
    working_dir: Path,
    job_id: str | None = None,
    outputs_dir: Path | None = None,
) -> IngestionResult:
    ensure_dir(working_dir)
    if job_input.source_type == SourceInputType.local_path:
        source = Path(job_input.source_location).expanduser().resolve()
        if not source.exists():
            raise FileNotFoundError(f"Local source path does not exist: {source}")
        return IngestionResult(
            source_path=source,
            original_source_location=job_input.source_location,
            resolved_source_path=str(source),
            ingestion_method=SourceInputType.local_path.value,
        )

    if job_input.source_type == SourceInputType.zip_path:
        archive = Path(job_input.source_location).expanduser().resolve()
        if not archive.exists():
            raise FileNotFoundError(f"ZIP source path does not exist: {archive}")
        extracted = ensure_dir(working_dir / "source")
        if job_input.force_refresh and extracted.exists():
            shutil.rmtree(extracted)
            ensure_dir(extracted)
        shutil.unpack_archive(str(archive), str(extracted))
        children = [child for child in extracted.iterdir() if child.is_dir()]
        source = children[0] if len(children) == 1 else extracted
        return IngestionResult(
            source_path=source,
            original_source_location=job_input.source_location,
            resolved_source_path=str(source.resolve()),
            ingestion_method=SourceInputType.zip_path.value,
        )

    if job_input.source_type == SourceInputType.github_url:
        if not job_id:
            job_id = working_dir.parent.name
        if outputs_dir is None:
            outputs_dir = working_dir.parent.parent
        clone_url = validate_github_url(job_input.source_location)
        expected_source = (outputs_dir.resolve() / "workspaces" / job_id / "source").resolve()
        will_reuse = (expected_source / ".git").exists() and not job_input.force_refresh
        source = _clone_github_repo(
            clone_url=clone_url,
            outputs_dir=outputs_dir,
            job_id=job_id,
            force_refresh=job_input.force_refresh,
        )
        return IngestionResult(
            source_path=source,
            original_source_location=job_input.source_location,
            resolved_source_path=str(source.resolve()),
            ingestion_method="github_clone",
            clone_status="reused" if will_reuse else "cloned",
            clone_error=None,
        )

    raise NotImplementedError(f"Unsupported source_type: {job_input.source_type}")


def validate_github_url(value: str) -> str:
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"http", "https"}:
        raise GitHubUrlValidationError("Only HTTP(S) GitHub URLs are supported.")
    if parsed.hostname != "github.com":
        raise GitHubUrlValidationError("Only github.com repository URLs are supported.")
    if parsed.username or parsed.password:
        raise GitHubUrlValidationError("GitHub URLs with embedded credentials are not accepted.")
    if parsed.query or parsed.fragment or parsed.params:
        raise GitHubUrlValidationError("GitHub URLs with query strings, fragments, or parameters are not accepted.")

    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) != 2:
        raise GitHubUrlValidationError("GitHub URL must look like https://github.com/owner/repo.")

    owner, repo = parts
    repo = repo[:-4] if repo.endswith(".git") else repo
    if not _safe_github_segment(owner) or not _safe_github_segment(repo):
        raise GitHubUrlValidationError("GitHub owner/repo contains unsupported characters.")

    return f"https://github.com/{owner}/{repo}.git"


def _safe_github_segment(value: str) -> bool:
    if value in {"", ".", ".."}:
        return False
    return all(ch.isalnum() or ch in {"-", "_", "."} for ch in value)


def _clone_github_repo(clone_url: str, outputs_dir: Path, job_id: str, force_refresh: bool) -> Path:
    git = shutil.which("git")
    if not git:
        raise RuntimeError("Git is not installed or is not available in PATH. Install Git and retry.")

    workspaces = ensure_dir(outputs_dir.resolve() / "workspaces")
    workspace = (workspaces / job_id).resolve()
    source = (workspace / "source").resolve()
    if not _is_relative_to(source, workspaces.resolve()):
        raise RuntimeError("Resolved GitHub workspace path is outside the allowed outputs/workspaces directory.")

    if source.exists() and not force_refresh and (source / ".git").exists():
        return source
    if source.exists():
        shutil.rmtree(source)
    ensure_dir(workspace)

    command = [git, "clone", "--depth", "1", clone_url, str(source)]
    try:
        subprocess.run(
            command,
            shell=False,
            check=True,
            capture_output=True,
            text=True,
            timeout=GIT_CLONE_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        if source.exists():
            shutil.rmtree(source, ignore_errors=True)
        raise RuntimeError(f"Git clone timed out after {GIT_CLONE_TIMEOUT_SECONDS} seconds.") from exc
    except subprocess.CalledProcessError as exc:
        if source.exists():
            shutil.rmtree(source, ignore_errors=True)
        error = (exc.stderr or exc.stdout or "Unknown git clone error.").strip()
        raise RuntimeError(f"Git clone failed: {error}") from exc

    return source


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False
