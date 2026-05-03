from pathlib import Path

from app.core.config import Settings


class MacWorkerClient:
    def __init__(self, settings: Settings):
        self.settings = settings

    def submit_ios_build_job(self, job_id: str, generated_zip_path: Path) -> dict:
        if self.settings.mac_worker_mode == "local":
            return {"status": "local", "message": "Local verification mode is active."}
        if self.settings.mac_worker_mode == "remote" and self.settings.mac_worker_url:
            return {
                "status": "not_implemented",
                "message": "Remote Mac worker submission is not implemented yet. No secrets or artifacts were sent.",
            }
        return {"status": "skipped", "message": "Remote Mac worker is not configured."}

    def get_ios_build_result(self, job_id: str) -> dict:
        if self.settings.mac_worker_mode == "local":
            return {"status": "local", "message": "Local verification mode is active."}
        return {"status": "not_implemented", "message": "Remote Mac worker result polling is not implemented yet."}
