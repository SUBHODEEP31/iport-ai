from pathlib import Path

import pytest

from app.ai.agent_runner import ai_migration_planner
from app.ai.gemini_provider import GeminiProvider
from app.ai.openrouter_provider import OpenRouterProvider
from app.core.config import Settings
from app.planners.migration_planner import create_migration_plan
from app.schemas.app_ir import AppIR, DetectedSourceType, Screen, ScreenType
from app.schemas.job import MigrationTarget


class ExplodingProvider:
    called = False

    def complete_json(self, system_prompt: str, user_prompt: str, schema_name: str) -> dict:
        self.called = True
        raise AssertionError("Provider should not be called.")


class InvalidProvider:
    called = False

    def complete_json(self, system_prompt: str, user_prompt: str, schema_name: str) -> dict:
        self.called = True
        return {"not": "a migration plan"}


class FakeResponse:
    def __init__(self, payload: bytes):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self) -> bytes:
        return self.payload


def _app_ir() -> AppIR:
    return AppIR(
        app_name="Sample",
        detected_source_type=DetectedSourceType.android,
        source_frameworks=["Android", "Jetpack Compose"],
        screens=[Screen(name="LoginScreen", type=ScreenType.login, source_files=["Main.kt"])],
        kmp_candidates=["model:User"],
    )


def test_ai_mode_off_does_not_call_provider(tmp_path: Path) -> None:
    app_ir = _app_ir()
    deterministic = create_migration_plan(app_ir, MigrationTarget.ios_swiftui)
    provider = ExplodingProvider()

    plan, result = ai_migration_planner(
        app_ir=app_ir,
        ui_maps=[],
        deterministic_plan=deterministic,
        source_root=tmp_path,
        settings=Settings(ai_mode="off", openai_api_key="test-key"),
        provider=provider,
    )

    assert provider.called is False
    assert result.mode_used == "deterministic"
    assert plan == deterministic


def test_missing_openai_key_falls_back_without_calling_provider(tmp_path: Path) -> None:
    app_ir = _app_ir()
    deterministic = create_migration_plan(app_ir, MigrationTarget.ios_swiftui)
    provider = ExplodingProvider()

    plan, result = ai_migration_planner(
        app_ir=app_ir,
        ui_maps=[],
        deterministic_plan=deterministic,
        source_root=tmp_path,
        settings=Settings(ai_mode="openai", openai_api_key=None),
        provider=provider,
    )

    assert provider.called is False
    assert result.mode_used == "deterministic"
    assert plan == deterministic


def test_invalid_ai_json_falls_back_to_deterministic_plan(tmp_path: Path) -> None:
    app_ir = _app_ir()
    deterministic = create_migration_plan(app_ir, MigrationTarget.ios_swiftui)
    provider = InvalidProvider()

    plan, result = ai_migration_planner(
        app_ir=app_ir,
        ui_maps=[],
        deterministic_plan=deterministic,
        source_root=tmp_path,
        settings=Settings(ai_mode="openai", openai_api_key="test-key"),
        provider=provider,
    )

    assert provider.called is True
    assert result.mode_used == "ai_failed_fallback"
    assert plan == deterministic


def test_gemini_provider_success_with_valid_json(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(req, timeout):
        return FakeResponse(b'{"candidates":[{"content":{"parts":[{"text":"{\\"ok\\":true}"}]}}]}')

    monkeypatch.setattr("app.ai.gemini_provider.request.urlopen", fake_urlopen)
    provider = GeminiProvider(api_key="test-key", model="gemini-test")

    assert provider.complete_json("system", "user", "TestSchema") == {"ok": True}


def test_gemini_provider_invalid_json_raises_safe_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(req, timeout):
        return FakeResponse(b'{"candidates":[{"content":{"parts":[{"text":"not-json"}]}}]}')

    monkeypatch.setattr("app.ai.gemini_provider.request.urlopen", fake_urlopen)
    provider = GeminiProvider(api_key="test-key", model="gemini-test")

    with pytest.raises(ValueError, match="Gemini returned invalid JSON"):
        provider.complete_json("system", "user", "TestSchema")


def test_gemini_missing_key_falls_back_without_calling_provider(tmp_path: Path) -> None:
    app_ir = _app_ir()
    deterministic = create_migration_plan(app_ir, MigrationTarget.ios_swiftui)

    plan, result = ai_migration_planner(
        app_ir=app_ir,
        ui_maps=[],
        deterministic_plan=deterministic,
        source_root=tmp_path,
        settings=Settings(ai_mode="gemini", gemini_api_key=None),
    )

    assert result.stage_status == "fallback"
    assert "GEMINI_API_KEY missing" in (result.error or "")
    assert plan == deterministic


def test_openrouter_provider_success_with_valid_json(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(req, timeout):
        return FakeResponse(b'{"choices":[{"message":{"content":"{\\"ok\\":true}"}}]}')

    monkeypatch.setattr("app.ai.openrouter_provider.request.urlopen", fake_urlopen)
    provider = OpenRouterProvider(api_key="test-key", model="openrouter-test")

    assert provider.complete_json("system", "user", "TestSchema") == {"ok": True}


def test_openrouter_provider_invalid_json_raises_safe_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(req, timeout):
        return FakeResponse(b'{"choices":[{"message":{"content":"not-json"}}]}')

    monkeypatch.setattr("app.ai.openrouter_provider.request.urlopen", fake_urlopen)
    provider = OpenRouterProvider(api_key="test-key", model="openrouter-test")

    with pytest.raises(ValueError, match="OpenRouter returned invalid JSON"):
        provider.complete_json("system", "user", "TestSchema")


def test_openrouter_missing_key_falls_back_without_calling_provider(tmp_path: Path) -> None:
    app_ir = _app_ir()
    deterministic = create_migration_plan(app_ir, MigrationTarget.ios_swiftui)

    plan, result = ai_migration_planner(
        app_ir=app_ir,
        ui_maps=[],
        deterministic_plan=deterministic,
        source_root=tmp_path,
        settings=Settings(ai_mode="openrouter", openrouter_api_key=None),
    )

    assert result.stage_status == "fallback"
    assert "OPENROUTER_API_KEY missing" in (result.error or "")
    assert plan == deterministic


def test_hybrid_cloud_free_tries_gemini_then_openrouter(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[str] = []
    app_ir = _app_ir()
    deterministic = create_migration_plan(app_ir, MigrationTarget.ios_swiftui)
    enhanced_payload = deterministic.model_copy(update={"recommended_strategy": "openrouter enhanced"}).model_dump(mode="json")

    class FakeGemini:
        def __init__(self, **kwargs):
            pass

        def complete_json(self, system_prompt: str, user_prompt: str, schema_name: str) -> dict:
            calls.append("gemini")
            raise ValueError("Gemini returned invalid JSON.")

    class FakeOpenRouter:
        def __init__(self, **kwargs):
            pass

        def complete_json(self, system_prompt: str, user_prompt: str, schema_name: str) -> dict:
            calls.append("openrouter")
            return enhanced_payload

    monkeypatch.setattr("app.ai.agent_runner.GeminiProvider", FakeGemini)
    monkeypatch.setattr("app.ai.agent_runner.OpenRouterProvider", FakeOpenRouter)

    plan, result = ai_migration_planner(
        app_ir=app_ir,
        ui_maps=[],
        deterministic_plan=deterministic,
        source_root=tmp_path,
        settings=Settings(ai_mode="hybrid_cloud_free", gemini_api_key="gemini-key", openrouter_api_key="openrouter-key"),
    )

    assert calls == ["gemini", "openrouter"]
    assert result.stage_status == "success"
    assert result.provider_used == "openrouter"
    assert plan.recommended_strategy == "openrouter enhanced"


def test_hybrid_cloud_free_falls_back_deterministic_if_both_fail(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[str] = []
    app_ir = _app_ir()
    deterministic = create_migration_plan(app_ir, MigrationTarget.ios_swiftui)

    class FailingProvider:
        def __init__(self, **kwargs):
            self.name = "provider"

        def complete_json(self, system_prompt: str, user_prompt: str, schema_name: str) -> dict:
            calls.append(schema_name)
            raise RuntimeError("AI provider request failed.")

    monkeypatch.setattr("app.ai.agent_runner.GeminiProvider", FailingProvider)
    monkeypatch.setattr("app.ai.agent_runner.OpenRouterProvider", FailingProvider)

    plan, result = ai_migration_planner(
        app_ir=app_ir,
        ui_maps=[],
        deterministic_plan=deterministic,
        source_root=tmp_path,
        settings=Settings(ai_mode="hybrid_cloud_free", gemini_api_key="gemini-key", openrouter_api_key="openrouter-key"),
    )

    assert calls == ["MigrationPlan", "MigrationPlan"]
    assert result.stage_status == "fallback"
    assert result.provider_used == "deterministic"
    assert plan == deterministic
