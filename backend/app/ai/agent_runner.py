import json
import logging
from pathlib import Path
from typing import Any, Callable, TypeVar

from pydantic import ValidationError

from app.ai.gemini_provider import GeminiProvider
from app.ai.openai_provider import OpenAIProvider
from app.ai.openrouter_provider import OpenRouterProvider
from app.ai.prompt_loader import load_prompt
from app.core.config import Settings
from app.schemas.app_ir import AppIR
from app.schemas.migration_plan import KMPPlan, MigrationPlan
from app.schemas.reports import EnhancedReports, ParityReport
from app.schemas.ui_map import ScreenshotUIMap

logger = logging.getLogger(__name__)
T = TypeVar("T")


class AIResult:
    def __init__(
        self,
        used_ai: bool,
        fallback_used: bool = False,
        error: str | None = None,
        provider_primary: str = "deterministic",
        provider_used: str = "deterministic",
        model_used: str = "deterministic",
        fallback_chain: list[str] | None = None,
        stage_status: str | None = None,
    ):
        self.used_ai = used_ai
        self.fallback_used = fallback_used
        self.error = error
        self.provider_primary = provider_primary
        self.provider_used = provider_used
        self.model_used = model_used
        self.fallback_chain = fallback_chain or []
        self.stage_status = stage_status or ("fallback" if fallback_used else "success" if used_ai else "skipped")

    @property
    def mode_used(self) -> str:
        if self.used_ai and not self.fallback_used:
            return "ai_enhanced"
        if self.fallback_used:
            return "ai_failed_fallback"
        return "deterministic"

    @property
    def status(self) -> str:
        if self.used_ai and not self.fallback_used:
            return "enhanced"
        if self.fallback_used:
            return "fallback_used"
        return "not_requested"


def should_use_ai(settings: Settings) -> bool:
    return bool(_provider_priority(settings))


def provider_from_settings(settings: Settings, provider_name: str | None = None):
    provider_names = _provider_priority(settings)
    if not provider_names:
        return None
    provider, _model = provider_model_from_settings(settings, provider_name or provider_names[0])
    return provider


def provider_model_from_settings(settings: Settings, provider_name: str) -> tuple[Any | None, str]:
    if provider_name == "openai":
        provider = OpenAIProvider(
            api_key=settings.openai_api_key or "",
            model=settings.openai_model,
            reasoning_effort=settings.openai_reasoning_effort,
        )
        return provider, settings.openai_model
    if provider_name == "gemini":
        provider = GeminiProvider(api_key=settings.gemini_api_key, model=settings.gemini_model)
        return provider, settings.gemini_model
    if provider_name == "openrouter":
        provider = OpenRouterProvider(
            api_key=settings.openrouter_api_key,
            model=settings.openrouter_model,
            base_url=settings.openrouter_base_url,
            site_url=settings.openrouter_site_url,
            app_name=settings.openrouter_app_name,
        )
        return provider, settings.openrouter_model
    raise ValueError(f"Unsupported AI provider: {provider_name}.")


def primary_provider_name(settings: Settings) -> str:
    provider_names = _provider_priority(settings)
    return provider_names[0] if provider_names else "deterministic"


def ai_migration_planner(
    app_ir: AppIR,
    ui_maps: list[ScreenshotUIMap],
    deterministic_plan: MigrationPlan,
    source_root: Path | None,
    settings: Settings,
    provider=None,
) -> tuple[MigrationPlan, AIResult]:
    if not should_use_ai(settings):
        return deterministic_plan, AIResult(used_ai=False)

    payload = {
        "app_ir": app_ir.model_dump(mode="json"),
        "ui_maps": [ui_map.model_dump(mode="json") for ui_map in ui_maps],
        "deterministic_migration_plan": deterministic_plan.model_dump(mode="json"),
        "selected_source_context": _selected_source_context(app_ir, source_root, settings.ai_max_context_files),
    }
    enhanced, result = _complete_validated_json(
        settings=settings,
        injected_provider=provider,
        system_prompt=load_prompt("ai_migration_planner.md"),
        user_prompt=json.dumps(payload, indent=2),
        schema_name="MigrationPlan",
        validator=MigrationPlan.model_validate,
    )
    if enhanced is None:
        if result.error:
            logger.warning("AI migration planner failed; using deterministic plan: %s", result.error)
        return deterministic_plan, result
    return enhanced, result


def ai_kmp_advisor(
    app_ir: AppIR,
    plan: MigrationPlan,
    source_root: Path | None,
    settings: Settings,
    provider=None,
) -> tuple[MigrationPlan, AIResult]:
    if not app_ir.kmp_candidates:
        return plan, AIResult(used_ai=False)
    if not should_use_ai(settings):
        return plan, AIResult(used_ai=False)

    payload = {
        "app_ir": app_ir.model_dump(mode="json"),
        "current_kmp_plan": plan.kmp_plan.model_dump(mode="json"),
        "selected_source_context": _selected_source_context(app_ir, source_root, settings.ai_max_context_files),
    }
    enhanced_kmp, result = _complete_validated_json(
        settings=settings,
        injected_provider=provider,
        system_prompt=load_prompt("ai_kmp_advisor.md"),
        user_prompt=json.dumps(payload, indent=2),
        schema_name="KMPPlan",
        validator=KMPPlan.model_validate,
    )
    if enhanced_kmp is None:
        if result.error:
            logger.warning("AI KMP advisor failed; using deterministic KMP plan: %s", result.error)
        return plan, result
    return plan.model_copy(update={"kmp_plan": enhanced_kmp}), result


def ai_report_enhancer(
    output_dir: Path,
    app_ir: AppIR,
    plan: MigrationPlan,
    parity: ParityReport,
    settings: Settings,
    provider=None,
) -> AIResult:
    if not should_use_ai(settings):
        return AIResult(used_ai=False)

    migration_path = output_dir / "MIGRATION_REPORT.md"
    human_path = output_dir / "HUMAN_INTERVENTION_REPORT.md"
    payload = {
        "app_ir": app_ir.model_dump(mode="json"),
        "validated_migration_plan": plan.model_dump(mode="json"),
        "parity_report": parity.model_dump(mode="json"),
        "current_migration_report": migration_path.read_text(encoding="utf-8") if migration_path.exists() else "",
        "current_human_intervention_report": human_path.read_text(encoding="utf-8") if human_path.exists() else "",
    }
    enhanced, result = _complete_validated_json(
        settings=settings,
        injected_provider=provider,
        system_prompt=load_prompt("ai_report_enhancer.md"),
        user_prompt=json.dumps(payload, indent=2),
        schema_name="EnhancedReports",
        validator=EnhancedReports.model_validate,
    )
    if enhanced is None:
        if result.error:
            logger.warning("AI report enhancer failed; keeping deterministic reports: %s", result.error)
        return result
    migration_path.write_text(enhanced.migration_report_md, encoding="utf-8")
    human_path.write_text(enhanced.human_intervention_report_md, encoding="utf-8")
    return result


def summarize_ai_results(*results: AIResult) -> AIResult:
    errors = [result.error for result in results if result.error]
    chains = [item for result in results for item in result.fallback_chain]
    if any(result.fallback_used for result in results):
        return AIResult(
            used_ai=False,
            fallback_used=True,
            error="; ".join(errors) or None,
            provider_primary=next((result.provider_primary for result in results if result.provider_primary != "deterministic"), "deterministic"),
            provider_used="deterministic",
            model_used="deterministic",
            fallback_chain=chains,
            stage_status="fallback",
        )
    if any(result.used_ai for result in results):
        used = next(result for result in results if result.used_ai)
        return AIResult(
            used_ai=True,
            provider_primary=used.provider_primary,
            provider_used=used.provider_used,
            model_used=used.model_used,
            fallback_chain=chains,
            stage_status="success",
        )
    return AIResult(used_ai=False)


def _complete_validated_json(
    *,
    settings: Settings,
    injected_provider,
    system_prompt: str,
    user_prompt: str,
    schema_name: str,
    validator: Callable[[dict], T],
) -> tuple[T | None, AIResult]:
    provider_names = _provider_priority(settings)
    if not provider_names:
        return None, AIResult(used_ai=False)

    chain: list[str] = []
    errors: list[str] = []
    primary = "injected" if injected_provider is not None else primary_provider_name(settings)
    attempts: list[tuple[str, Any | None, str]] = []

    if injected_provider is not None:
        missing_key = _missing_key_summary(settings, provider_names[0]) if len(provider_names) == 1 else None
        if missing_key:
            chain.extend([f"{provider_names[0]}: {missing_key}", "deterministic: used"])
            return None, AIResult(
                used_ai=False,
                fallback_used=False,
                error=f"{provider_names[0]}: {missing_key}",
                provider_primary=provider_names[0],
                provider_used="deterministic",
                model_used="deterministic",
                fallback_chain=chain,
                stage_status="fallback",
            )
        attempts.append(("injected", injected_provider, "injected"))
    else:
        for name in provider_names:
            try:
                provider, model = provider_model_from_settings(settings, name)
                attempts.append((name, provider, model))
            except (ValueError, RuntimeError) as exc:
                summary = _safe_error_summary(exc, schema_name=schema_name)
                errors.append(f"{name}: {summary}")
                chain.append(f"{name}: {summary}")

    for name, provider, model in attempts:
        if provider is None:
            continue
        try:
            raw = provider.complete_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema_name=schema_name,
            )
            validated = validator(raw)
            chain.append(f"{name}: success")
            return validated, AIResult(
                used_ai=True,
                provider_primary=primary,
                provider_used=name,
                model_used=model,
                fallback_chain=chain,
                stage_status="success",
            )
        except (ValidationError, ValueError, RuntimeError, FileNotFoundError) as exc:
            summary = _safe_error_summary(exc, schema_name=schema_name)
            errors.append(f"{name}: {summary}")
            chain.append(f"{name}: {summary}")

    chain.append("deterministic: used")
    return None, AIResult(
        used_ai=False,
        fallback_used=True,
        error="; ".join(errors) or "AI provider failed; deterministic output used.",
        provider_primary=primary,
        provider_used="deterministic",
        model_used="deterministic",
        fallback_chain=chain,
        stage_status="fallback",
    )


def _provider_priority(settings: Settings) -> list[str]:
    if settings.ai_mode == "off":
        return []
    if settings.ai_mode in {"openai", "gemini", "openrouter"}:
        return [settings.ai_mode]
    if settings.ai_mode == "hybrid_cloud_free":
        names = [name.strip().lower() for name in settings.ai_provider_priority.split(",") if name.strip()]
        return [name for name in names if name in {"gemini", "openrouter", "openai"}]
    return []


def _missing_key_summary(settings: Settings, provider_name: str) -> str | None:
    if provider_name == "openai" and not settings.openai_api_key:
        return "OPENAI_API_KEY missing."
    if provider_name == "gemini" and not settings.gemini_api_key:
        return "GEMINI_API_KEY missing."
    if provider_name == "openrouter" and not settings.openrouter_api_key:
        return "OPENROUTER_API_KEY missing."
    return None


def _safe_error_summary(exc: Exception, schema_name: str | None = None) -> str:
    if isinstance(exc, ValidationError):
        return f"AI output failed {schema_name or 'schema'} validation."
    text = str(exc)
    lowered = text.lower()
    if "api_key missing" in lowered or "api key missing" in lowered:
        return text
    if "quota" in lowered or "rate limit" in lowered:
        return text
    if "invalid json" in lowered or "json" in lowered or "no json object" in lowered:
        return "AI provider returned invalid JSON."
    if "authentication" in lowered:
        return text
    if "unsupported ai provider" in lowered:
        return text
    if "network" in lowered or "request failed" in lowered or "timed out" in lowered:
        return "AI provider request failed."
    return "AI provider failed."


def _selected_source_context(app_ir: AppIR, source_root: Path | None, max_files: int) -> list[dict[str, Any]]:
    if not source_root or not source_root.exists():
        return []
    selected: list[str] = []
    for screen in app_ir.screens:
        selected.extend(screen.source_files)
    for model in app_ir.models:
        selected.extend(model.source_files)
    for endpoint in app_ir.api_endpoints:
        if endpoint.source_file:
            selected.append(endpoint.source_file)

    context = []
    seen = set()
    for rel in selected:
        if rel in seen or len(context) >= max_files:
            continue
        seen.add(rel)
        path = (source_root / rel).resolve()
        try:
            path.relative_to(source_root.resolve())
        except ValueError:
            continue
        if not path.exists() or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        context.append({"path": rel, "excerpt": text[:4000]})
    return context
