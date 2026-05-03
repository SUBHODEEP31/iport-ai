from pathlib import Path

from app.analyzers.source_detector import detect_source_type
from app.schemas.app_ir import DetectedSourceType


def test_detects_android(tmp_path: Path) -> None:
    (tmp_path / "settings.gradle").write_text("include ':app'", encoding="utf-8")
    source = tmp_path / "app" / "src" / "main" / "kotlin" / "com" / "example"
    source.mkdir(parents=True)
    (source / "Main.kt").write_text("fun main() {}", encoding="utf-8")
    assert detect_source_type(tmp_path) == DetectedSourceType.android


def test_detects_flutter(tmp_path: Path) -> None:
    (tmp_path / "pubspec.yaml").write_text("name: sample", encoding="utf-8")
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "main.dart").write_text("void main() {}", encoding="utf-8")
    assert detect_source_type(tmp_path) == DetectedSourceType.flutter


def test_detects_ios(tmp_path: Path) -> None:
    (tmp_path / "Package.swift").write_text("// package", encoding="utf-8")
    (tmp_path / "App.swift").write_text("import SwiftUI", encoding="utf-8")
    assert detect_source_type(tmp_path) == DetectedSourceType.ios

