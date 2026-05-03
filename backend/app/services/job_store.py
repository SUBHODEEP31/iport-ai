from pathlib import Path
from uuid import uuid4

from app.core.paths import ensure_dir
from app.schemas.job import JobInput, JobRecord, JobStatus
from app.services.filesystem import read_json, write_json


class JobStore:
    def __init__(self, outputs_dir: Path):
        self.outputs_dir = ensure_dir(outputs_dir)

    def create(self, job_input: JobInput) -> JobRecord:
        job_id = uuid4().hex[:12]
        output_dir = ensure_dir(self.outputs_dir / job_id)
        record = JobRecord(
            job_id=job_id,
            status=JobStatus.created,
            input=job_input,
            output_dir=str(output_dir),
            message="Job created.",
        )
        self.save(record)
        return record

    def save(self, record: JobRecord) -> None:
        write_json(Path(record.output_dir) / "job.json", record)

    def get(self, job_id: str) -> JobRecord:
        path = self.outputs_dir / job_id / "job.json"
        return JobRecord.model_validate(read_json(path))

    def update(self, record: JobRecord, status: JobStatus, message: str = "") -> JobRecord:
        updated = record.model_copy(update={"status": status, "message": message})
        self.save(updated)
        return updated

