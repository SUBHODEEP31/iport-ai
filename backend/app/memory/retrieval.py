from pathlib import Path

from app.memory.migration_memory import MemoryRetrievalResult, MigrationMemoryPattern, RetrievedMemoryPattern
from app.memory.pattern_store import PatternStore
from app.schemas.app_ir import AppIR, ScreenRole


def retrieve_similar_patterns(
    memory_dir: Path,
    app_ir: AppIR,
    target_framework: str,
    limit: int = 3,
) -> MemoryRetrievalResult:
    patterns = PatternStore(memory_dir).load()
    ranked = [_score_pattern(pattern, app_ir, target_framework) for pattern in patterns]
    ranked = [item for item in ranked if item.similarity_score > 0]
    ranked.sort(key=lambda item: item.similarity_score, reverse=True)
    real_screen_count = len([screen for screen in app_ir.screens if screen.role == ScreenRole.screen])
    return MemoryRetrievalResult(
        patterns=ranked[:limit],
        query_summary=(
            f"{app_ir.detected_source_type.value} to {target_framework}; "
            f"{len(app_ir.dependencies)} dependencies, {real_screen_count} screens, "
            f"{len(app_ir.kmp_candidates)} KMP candidates."
        ),
    )


def _score_pattern(pattern: MigrationMemoryPattern, app_ir: AppIR, target_framework: str) -> RetrievedMemoryPattern:
    score = 0.0
    reasons: list[str] = []
    if pattern.source_framework == app_ir.detected_source_type.value:
        score += 0.25
        reasons.append("same source framework")
    if pattern.target_framework == target_framework:
        score += 0.25
        reasons.append("same target framework")

    dep_overlap = _overlap({dep.name.lower() for dep in app_ir.dependencies}, {dep.lower() for dep in pattern.dependencies})
    if dep_overlap:
        score += min(0.2, dep_overlap * 0.2)
        reasons.append("overlapping dependencies")

    real_screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    screen_overlap = _overlap({screen.type.value for screen in real_screens}, {screen.lower() for screen in pattern.screens_detected})
    if screen_overlap:
        score += min(0.15, screen_overlap * 0.15)
        reasons.append("similar screen types")

    feature_overlap = _overlap(
        {item.lower() for item in app_ir.platform_features + app_ir.state_management + app_ir.business_logic_items},
        {item.lower() for item in pattern.notes.split() + pattern.human_intervention_items},
    )
    if feature_overlap:
        score += min(0.15, feature_overlap * 0.15)
        reasons.append("similar app features")

    return RetrievedMemoryPattern(pattern=pattern, similarity_score=round(min(score, 1.0), 3), match_reasons=reasons)


def _overlap(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)
