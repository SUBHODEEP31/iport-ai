from pathlib import Path

from app.schemas.app_ir import DetectedSourceType


def detect_source_type(repo_path: Path) -> DetectedSourceType:
    files = {path.name for path in repo_path.rglob("*") if path.is_file()}
    rels = {str(path.relative_to(repo_path)).replace("\\", "/") for path in repo_path.rglob("*")}

    has_android_gradle = "build.gradle" in files or "build.gradle.kts" in files or "settings.gradle" in files or "settings.gradle.kts" in files
    has_manifest = "AndroidManifest.xml" in files
    has_android_src = any(
        rel.startswith("app/src/main/java/") or rel.startswith("app/src/main/kotlin/")
        for rel in rels
    )
    if has_android_gradle and (has_manifest or has_android_src):
        return DetectedSourceType.android

    if "pubspec.yaml" in files and "lib/main.dart" in rels:
        return DetectedSourceType.flutter

    has_xcode = any(path.endswith(".xcodeproj") or path.endswith(".xcworkspace") for path in rels)
    has_swift = any(path.endswith(".swift") for path in rels)
    if has_swift and (has_xcode or "Package.swift" in files):
        return DetectedSourceType.ios

    return DetectedSourceType.unknown

