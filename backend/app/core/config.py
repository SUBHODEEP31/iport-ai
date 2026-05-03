from functools import lru_cache
import os
from pathlib import Path
from typing import Literal

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
except ModuleNotFoundError:
    from pydantic import BaseModel as BaseSettings

    def SettingsConfigDict(**kwargs):
        return kwargs


class Settings(BaseSettings):
    app_name: str = "iPort AI / PortPilot AI"
    app_env: str = "local"
    workspace_root: Path = Path(__file__).resolve().parents[3]
    outputs_dir: Path | None = None
    ai_mode: Literal["off", "openai", "gemini", "openrouter", "hybrid_cloud_free"] = "off"
    openai_api_key: str | None = None
    openai_model: str = "gpt-5.5"
    openai_reasoning_effort: str = "medium"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    openrouter_api_key: str | None = None
    openrouter_model: str = "openrouter/free"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_site_url: str | None = None
    openrouter_app_name: str = "PortPilot AI"
    ai_provider_priority: str = "gemini,openrouter,deterministic"
    ai_max_context_files: int = 12
    enable_ai_vision: bool = False
    enable_build_verification: bool = True
    enable_build_commands: bool = False
    enable_xcode_verification: bool = False
    enable_ios_simulator_screenshot: bool = False
    enable_self_repair: bool = False
    max_repair_attempts: int = 2
    build_command_timeout_seconds: int = 120
    xcode_build_timeout_seconds: int = 180
    ios_simulator_name: str = "iPhone 15"
    mac_worker_mode: str = "local"
    mac_worker_url: str | None = None

    model_config = SettingsConfigDict(env_prefix="PORTPILOT_", env_file=".env", extra="ignore")

    def __init__(self, **data):
        dotenv = _load_dotenv_values(Path(__file__).resolve().parents[3] / "backend" / ".env")
        env_data = {
            "ai_mode": os.getenv("AI_MODE") or os.getenv("PORTPILOT_AI_MODE") or dotenv.get("AI_MODE") or dotenv.get("PORTPILOT_AI_MODE"),
            "openai_api_key": os.getenv("OPENAI_API_KEY") or os.getenv("PORTPILOT_OPENAI_API_KEY") or dotenv.get("OPENAI_API_KEY") or dotenv.get("PORTPILOT_OPENAI_API_KEY"),
            "openai_model": os.getenv("OPENAI_MODEL") or os.getenv("PORTPILOT_OPENAI_MODEL") or dotenv.get("OPENAI_MODEL") or dotenv.get("PORTPILOT_OPENAI_MODEL"),
            "openai_reasoning_effort": os.getenv("OPENAI_REASONING_EFFORT") or os.getenv("PORTPILOT_OPENAI_REASONING_EFFORT") or dotenv.get("OPENAI_REASONING_EFFORT") or dotenv.get("PORTPILOT_OPENAI_REASONING_EFFORT"),
            "gemini_api_key": os.getenv("GEMINI_API_KEY") or os.getenv("PORTPILOT_GEMINI_API_KEY") or dotenv.get("GEMINI_API_KEY") or dotenv.get("PORTPILOT_GEMINI_API_KEY"),
            "gemini_model": os.getenv("GEMINI_MODEL") or os.getenv("PORTPILOT_GEMINI_MODEL") or dotenv.get("GEMINI_MODEL") or dotenv.get("PORTPILOT_GEMINI_MODEL"),
            "openrouter_api_key": os.getenv("OPENROUTER_API_KEY") or os.getenv("PORTPILOT_OPENROUTER_API_KEY") or dotenv.get("OPENROUTER_API_KEY") or dotenv.get("PORTPILOT_OPENROUTER_API_KEY"),
            "openrouter_model": os.getenv("OPENROUTER_MODEL") or os.getenv("PORTPILOT_OPENROUTER_MODEL") or dotenv.get("OPENROUTER_MODEL") or dotenv.get("PORTPILOT_OPENROUTER_MODEL"),
            "openrouter_base_url": os.getenv("OPENROUTER_BASE_URL") or os.getenv("PORTPILOT_OPENROUTER_BASE_URL") or dotenv.get("OPENROUTER_BASE_URL") or dotenv.get("PORTPILOT_OPENROUTER_BASE_URL"),
            "openrouter_site_url": os.getenv("OPENROUTER_SITE_URL") or os.getenv("PORTPILOT_OPENROUTER_SITE_URL") or dotenv.get("OPENROUTER_SITE_URL") or dotenv.get("PORTPILOT_OPENROUTER_SITE_URL"),
            "openrouter_app_name": os.getenv("OPENROUTER_APP_NAME") or os.getenv("PORTPILOT_OPENROUTER_APP_NAME") or dotenv.get("OPENROUTER_APP_NAME") or dotenv.get("PORTPILOT_OPENROUTER_APP_NAME"),
            "ai_provider_priority": os.getenv("AI_PROVIDER_PRIORITY") or os.getenv("PORTPILOT_AI_PROVIDER_PRIORITY") or dotenv.get("AI_PROVIDER_PRIORITY") or dotenv.get("PORTPILOT_AI_PROVIDER_PRIORITY"),
            "ai_max_context_files": os.getenv("AI_MAX_CONTEXT_FILES") or os.getenv("PORTPILOT_AI_MAX_CONTEXT_FILES") or dotenv.get("AI_MAX_CONTEXT_FILES") or dotenv.get("PORTPILOT_AI_MAX_CONTEXT_FILES"),
            "enable_ai_vision": os.getenv("ENABLE_AI_VISION") or os.getenv("PORTPILOT_ENABLE_AI_VISION") or dotenv.get("ENABLE_AI_VISION") or dotenv.get("PORTPILOT_ENABLE_AI_VISION"),
            "enable_build_verification": os.getenv("ENABLE_BUILD_VERIFICATION") or os.getenv("PORTPILOT_ENABLE_BUILD_VERIFICATION") or dotenv.get("ENABLE_BUILD_VERIFICATION") or dotenv.get("PORTPILOT_ENABLE_BUILD_VERIFICATION"),
            "enable_build_commands": os.getenv("ENABLE_BUILD_COMMANDS") or os.getenv("PORTPILOT_ENABLE_BUILD_COMMANDS") or dotenv.get("ENABLE_BUILD_COMMANDS") or dotenv.get("PORTPILOT_ENABLE_BUILD_COMMANDS"),
            "enable_xcode_verification": os.getenv("ENABLE_XCODE_VERIFICATION") or os.getenv("PORTPILOT_ENABLE_XCODE_VERIFICATION") or dotenv.get("ENABLE_XCODE_VERIFICATION") or dotenv.get("PORTPILOT_ENABLE_XCODE_VERIFICATION"),
            "enable_ios_simulator_screenshot": os.getenv("ENABLE_IOS_SIMULATOR_SCREENSHOT") or os.getenv("PORTPILOT_ENABLE_IOS_SIMULATOR_SCREENSHOT") or dotenv.get("ENABLE_IOS_SIMULATOR_SCREENSHOT") or dotenv.get("PORTPILOT_ENABLE_IOS_SIMULATOR_SCREENSHOT"),
            "enable_self_repair": os.getenv("ENABLE_SELF_REPAIR") or os.getenv("PORTPILOT_ENABLE_SELF_REPAIR") or dotenv.get("ENABLE_SELF_REPAIR") or dotenv.get("PORTPILOT_ENABLE_SELF_REPAIR"),
            "max_repair_attempts": os.getenv("MAX_REPAIR_ATTEMPTS") or os.getenv("PORTPILOT_MAX_REPAIR_ATTEMPTS") or dotenv.get("MAX_REPAIR_ATTEMPTS") or dotenv.get("PORTPILOT_MAX_REPAIR_ATTEMPTS"),
            "build_command_timeout_seconds": os.getenv("BUILD_COMMAND_TIMEOUT_SECONDS") or os.getenv("PORTPILOT_BUILD_COMMAND_TIMEOUT_SECONDS") or dotenv.get("BUILD_COMMAND_TIMEOUT_SECONDS") or dotenv.get("PORTPILOT_BUILD_COMMAND_TIMEOUT_SECONDS"),
            "xcode_build_timeout_seconds": os.getenv("XCODE_BUILD_TIMEOUT_SECONDS") or os.getenv("PORTPILOT_XCODE_BUILD_TIMEOUT_SECONDS") or dotenv.get("XCODE_BUILD_TIMEOUT_SECONDS") or dotenv.get("PORTPILOT_XCODE_BUILD_TIMEOUT_SECONDS"),
            "ios_simulator_name": os.getenv("IOS_SIMULATOR_NAME") or os.getenv("PORTPILOT_IOS_SIMULATOR_NAME") or dotenv.get("IOS_SIMULATOR_NAME") or dotenv.get("PORTPILOT_IOS_SIMULATOR_NAME"),
            "mac_worker_mode": os.getenv("MAC_WORKER_MODE") or os.getenv("PORTPILOT_MAC_WORKER_MODE") or dotenv.get("MAC_WORKER_MODE") or dotenv.get("PORTPILOT_MAC_WORKER_MODE"),
            "mac_worker_url": os.getenv("MAC_WORKER_URL") or os.getenv("PORTPILOT_MAC_WORKER_URL") or dotenv.get("MAC_WORKER_URL") or dotenv.get("PORTPILOT_MAC_WORKER_URL"),
        }
        clean_env_data = {key: value for key, value in env_data.items() if value not in {None, ""}}
        super().__init__(**{**clean_env_data, **data})

    @property
    def resolved_outputs_dir(self) -> Path:
        return self.outputs_dir or self.workspace_root / "outputs"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def _load_dotenv_values(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values
