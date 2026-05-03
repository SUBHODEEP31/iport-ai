from pathlib import Path

from app.core.paths import ensure_dir
from app.schemas.app_ir import AppIR
from app.schemas.reports import GeneratedFile, GeneratedRepoManifest
from app.services.filesystem import write_json, write_text


def generate_kmp_scaffold(app_ir: AppIR, output_dir: Path) -> GeneratedRepoManifest:
    root = ensure_dir(output_dir / "kmp_shared_module" / "shared")
    files: list[GeneratedFile] = []
    _add(files, write_text(root / "build.gradle.kts", _build_gradle()), "KMP shared module Gradle build", True)
    _add(files, write_text(root.parent / "README_KMP.md", _readme(app_ir)), "KMP integration notes", True)
    _add(files, write_text(root / "src" / "commonMain" / "kotlin" / "network" / "ApiClient.kt", _api_client(app_ir)), "Common API client interface", True)
    _add(files, write_text(root / "src" / "commonMain" / "kotlin" / "repositories" / "Repository.kt", _repository()), "Common repository placeholder", True)
    _add(files, write_text(root / "src" / "commonMain" / "kotlin" / "usecases" / "ValidateInputUseCase.kt", _usecase()), "Common validation use case", True)
    _add(files, write_text(root / "src" / "androidMain" / "kotlin" / "Platform.kt", 'actual fun platformName(): String = "Android"\n'), "Android platform actual")
    _add(files, write_text(root / "src" / "iosMain" / "kotlin" / "Platform.kt", 'actual fun platformName(): String = "iOS"\n'), "iOS platform actual")
    _add(files, write_text(root / "src" / "commonMain" / "kotlin" / "Platform.kt", "expect fun platformName(): String\n"), "Common platform expect")

    for model in app_ir.models:
        fields = ",\n".join(f"    val {field}: String? = null" for field in model.fields) or "    val id: String? = null"
        _add(files, write_text(root / "src" / "commonMain" / "kotlin" / "models" / f"{model.name}.kt", f"package models\n\ndata class {model.name}(\n{fields}\n)\n"), f"KMP model scaffold for {model.name}", True)

    manifest = GeneratedRepoManifest(generator="kmp_generator", target_type="kmp_helper", files=files)
    write_json(root.parent / "generated_repo_manifest.json", manifest)
    return manifest


def _add(files: list[GeneratedFile], path: Path, purpose: str, manual: bool = False) -> None:
    files.append(GeneratedFile(path=str(path), purpose=purpose, manual_review_required=manual))


def _build_gradle() -> str:
    return """plugins {
    kotlin("multiplatform") version "2.0.0"
}

kotlin {
    androidTarget()
    iosArm64()
    iosSimulatorArm64()

    sourceSets {
        commonMain.dependencies {
            implementation("org.jetbrains.kotlinx:kotlinx-coroutines-core:1.8.1")
            implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.6.3")
        }
    }
}
"""


def _readme(app_ir: AppIR) -> str:
    candidates = "\n".join(f"- {item}" for item in app_ir.kmp_candidates) or "- No strong candidates detected yet."
    return f"""# KMP Integration Notes

This scaffold is a starting point for sharing pure logic between Android and iOS.

Detected candidates:
{candidates}

Keep native:
- UI and navigation
- permissions and entitlements
- platform SDK setup for camera, maps, payments, push notifications, and background services

Manual review is required before adopting this module in production.
"""


def _api_client(app_ir: AppIR) -> str:
    lines = ["package network", "", "interface ApiClient {"]
    for index, endpoint in enumerate(app_ir.api_endpoints or []):
        lines.append(f"    suspend fun request{index + 1}(): String // TODO: {endpoint.method} {endpoint.path}")
    if not app_ir.api_endpoints:
        lines.append("    // TODO: Add API methods after endpoint review.")
    lines.append("}")
    return "\n".join(lines) + "\n"


def _repository() -> str:
    return """package repositories

class Repository(
    // TODO: Inject ApiClient and persistence abstractions after source review.
)
"""


def _usecase() -> str:
    return """package usecases

class ValidateInputUseCase {
    fun execute(value: String): Boolean = value.isNotBlank()
}
"""

