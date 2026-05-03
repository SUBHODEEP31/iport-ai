from __future__ import annotations

from pathlib import Path
from typing import Any

from app.analyzers.android_repo_scanner import scan_android_repo
from app.generators.swift_naming import sanitizeSwiftTypeName, sanitize_swift_file_stem
from app.schemas.app_ir import AppIR, ScreenRole
from app.schemas.reports import GeneratedRepoManifest
from app.schemas.ui_map import ScreenshotUIMap
from app.services.filesystem import write_json, write_text


def write_repo_aware_reports(
    output_dir: Path,
    source_root: Path | None,
    app_ir: AppIR,
    manifests: list[GeneratedRepoManifest],
    ui_maps: list[ScreenshotUIMap] | None = None,
) -> dict[str, Any]:
    inventory = _inventory(output_dir, source_root)
    mapping = build_conversion_mapping(app_ir, inventory, manifests)
    write_json(output_dir / "conversion_mapping.json", mapping)
    write_text(output_dir / "CONVERSION_MAPPING.md", conversion_mapping_markdown(mapping))
    write_text(output_dir / "SCREENSHOT_ANALYSIS.md", screenshot_analysis_markdown(inventory, ui_maps or []))
    firebase_notes = firebase_migration_notes_markdown(inventory)
    write_text(output_dir / "FirebaseMigrationNotes.md", firebase_notes)
    generated_swift_root = output_dir / "generated" / "swiftui_app"
    if generated_swift_root.exists():
        write_text(generated_swift_root / "FirebaseMigrationNotes.md", firebase_notes)
    write_text(output_dir / "BUILD_VERIFICATION.md", provisional_build_verification_markdown())
    return {"inventory": inventory, "mapping": mapping}


def build_conversion_mapping(
    app_ir: AppIR,
    inventory: dict[str, Any],
    manifests: list[GeneratedRepoManifest],
) -> dict[str, Any]:
    generated_paths = {Path(file.path).name: file.path for manifest in manifests for file in manifest.files}
    entries: list[dict[str, Any]] = []

    for screen in inventory.get("detected_screens", []):
        view_name = sanitizeSwiftTypeName(screen["swiftui_view_name"], fallback="ScreenView")
        sources = _dedupe((screen.get("source_files") or []) + (screen.get("layout_files") or []))
        entries.append(
            {
                "source_kind": screen.get("kind", "screen"),
                "source": sources or [screen.get("android_name")],
                "source_class": screen.get("android_name"),
                "target": [f"Views/{view_name}.swift", f"Screens/{view_name}.swift"],
                "strategy": "merged",
                "reason": "Android Fragment/Activity, XML layout, navigation entry, or README screenshot maps to a SwiftUI view.",
                "evidence": screen.get("evidence", []),
                "confidence": screen.get("confidence", 0.5),
            }
        )

    for model in inventory.get("detected_models_entities", []):
        mapped_model = sanitize_swift_file_stem(Path(model["mapped_swift_file"]).stem, fallback="GeneratedModel")
        entries.append(
            {
                "source_kind": "model_entity",
                "source": [model["source_file"]],
                "source_class": model["name"],
                "target": [f"Models/{mapped_model}.swift"],
                "strategy": "translated",
                "reason": "Kotlin data class or Room entity becomes a Swift Codable model for the mock-first iOS app.",
                "evidence": ["Room entity" if model.get("is_room_entity") else "Kotlin data class"],
                "confidence": 0.78 if model.get("is_room_entity") else 0.68,
            }
        )

    for service in inventory.get("detected_repositories_services", []):
        target_path = service["mapped_swift_file"]
        if target_path.endswith(".swift"):
            target_parent = str(Path(target_path).parent).replace("\\", "/")
            target_stem = sanitize_swift_file_stem(Path(target_path).stem, fallback="GeneratedService")
            target_path = f"{target_parent}/{target_stem}.swift" if target_parent not in {"", "."} else f"{target_stem}.swift"
        entries.append(
            {
                "source_kind": service.get("kind", "service"),
                "source": [service["source_file"]],
                "source_class": service["name"],
                "target": [target_path],
                "strategy": "mocked_first" if "Mock" in service["mapped_swift_file"] else "mapped",
                "reason": "Android repository/data source behavior is represented by deterministic Swift mock services before Firebase wiring.",
                "evidence": [service["name"]],
                "confidence": 0.62,
            }
        )

    manifest_sources = [manifest.get("source_file") for manifest in inventory.get("manifest_info", {}).get("manifests", []) if manifest.get("source_file")]
    if manifest_sources:
        entries.append(
            {
                "source_kind": "manifest",
                "source": manifest_sources,
                "source_class": "AndroidManifest",
                "target": ["Info.plist notes", "FirebaseMigrationNotes.md"],
                "strategy": "manual_platform_mapping",
                "reason": "Android permissions, activities, and Firebase config cannot be copied directly into iOS.",
                "evidence": manifest_sources,
                "confidence": 0.7,
            }
        )

    if inventory.get("detected_firebase_usage", {}).get("detected"):
        entries.append(
            {
                "source_kind": "firebase",
                "source": inventory["detected_firebase_usage"].get("evidence", []),
                "source_class": "Firebase Auth / Firestore / Storage",
                "target": ["Services/MockAuthService.swift", "Services/MockProductService.swift", "Services/MockOrderService.swift", "FirebaseMigrationNotes.md"],
                "strategy": "mocked_then_manual_sdk_setup",
                "reason": "Firebase runtime configuration is intentionally replaced with local mocks until iOS Firebase is configured.",
                "evidence": inventory["detected_firebase_usage"].get("evidence", []),
                "confidence": 0.76,
            }
        )

    app_screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    unmapped_app_screens = [
        screen
        for screen in app_screens
        if not any(screen.name == entry.get("source_class") or f"Views/{screen.name}.swift" in entry.get("target", []) or f"Screens/{screen.name}.swift" in entry.get("target", []) for entry in entries)
    ]
    for screen in unmapped_app_screens:
        entries.append(
            {
                "source_kind": "detected_screen",
                "source": screen.source_files,
                "source_class": screen.name,
                "target": [f"Views/{sanitize_swift_file_stem(screen.name, fallback='ScreenView')}.swift", f"Screens/{sanitize_swift_file_stem(screen.name, fallback='ScreenView')}.swift"],
                "strategy": "generated",
                "reason": "Screen came from deterministic AppIR detection and is emitted as a SwiftUI view when possible.",
                "evidence": screen.source_files,
                "confidence": 0.52,
            }
        )

    return {
        "app_name": app_ir.app_name,
        "generated_files_index": sorted(str(path) for manifest in manifests for path in [file.path for file in manifest.files]),
        "summary": {
            "source_files_mapped": len({source for entry in entries for source in entry.get("source", []) if source}),
            "mapping_entries": len(entries),
            "screens_mapped": len([entry for entry in entries if "screen" in entry["source_kind"] or entry["source_kind"] in {"fragment", "activity", "navigation_destination", "xml_layout", "screenshot"}]),
            "models_mapped": len([entry for entry in entries if entry["source_kind"] == "model_entity"]),
            "services_mapped": len([entry for entry in entries if entry["source_kind"] in {"repository", "data_source", "service", "room_dao", "room_database", "view_model"}]),
        },
        "entries": entries,
        "notes": [
            "Swift file count is not expected to equal Android file count because fragments, adapters, XML layouts, and navigation entries are intentionally merged by iOS screen responsibility.",
            "Firebase-backed behavior is mocked first so the generated demo can run before iOS Firebase project setup.",
            "Ignored files include generated build outputs, IDE metadata, tests not needed for the first SwiftUI preview, and Android-only resource selectors that require manual iOS design mapping.",
        ],
    }


def conversion_mapping_markdown(mapping: dict[str, Any]) -> str:
    lines = [
        "# Conversion Mapping",
        "",
        "## Summary",
        "",
    ]
    for key, value in mapping.get("summary", {}).items():
        lines.append(f"- {key.replace('_', ' ').title()}: {value}")
    lines.extend(["", "## Source To Target Map", ""])
    for entry in mapping.get("entries", []):
        sources = ", ".join(entry.get("source") or ["unknown"])
        targets = ", ".join(entry.get("target") or ["manual review"])
        lines.append(f"- `{sources}` -> `{targets}`")
        lines.append(f"  Strategy: {entry.get('strategy')}; confidence {entry.get('confidence', 0):.2f}. {entry.get('reason')}")
    lines.extend(["", "## Notes", ""])
    lines.extend(f"- {note}" for note in mapping.get("notes", []))
    return "\n".join(lines) + "\n"


def screenshot_analysis_markdown(inventory: dict[str, Any], ui_maps: list[ScreenshotUIMap]) -> str:
    screenshots = inventory.get("detected_screenshots", [])
    lines = ["# Screenshot Analysis", ""]
    if not screenshots and not ui_maps:
        return "# Screenshot Analysis\n\n- No screenshots were found or supplied.\n"
    if screenshots:
        lines.extend(["## Repository Screenshots", ""])
        for item in screenshots:
            dims = item.get("dimensions") or "dimensions unavailable"
            exists = "exists" if item.get("exists") else "missing"
            lines.append(
                f"- `{item.get('path')}`: {exists}, {dims}, inferred `{item.get('inferred_screen_name')}`, mapped to `{item.get('mapped_swiftui_view_name')}`."
            )
    if ui_maps:
        lines.extend(["", "## Lightweight UI Maps", ""])
        for item in ui_maps:
            dims = f"{item.width}x{item.height}" if item.width and item.height else "unknown dimensions"
            lines.append(f"- `{item.screenshot_path}`: {dims}, inferred `{item.inferred_screen_name}`, confidence {item.confidence:.2f}.")
    return "\n".join(lines) + "\n"


def firebase_migration_notes_markdown(inventory: dict[str, Any]) -> str:
    firebase = inventory.get("detected_firebase_usage", {})
    room = inventory.get("detected_room_usage", {})
    glide = inventory.get("detected_glide_image_loading_usage", {})
    return f"""# Firebase Migration Notes

## Source Evidence

- Firebase detected: {firebase.get("detected", False)} ({", ".join(firebase.get("evidence", [])) or "no direct evidence"})
- Room detected: {room.get("detected", False)} ({", ".join(room.get("evidence", [])) or "no direct evidence"})
- Glide/image loading detected: {glide.get("detected", False)} ({", ".join(glide.get("evidence", [])) or "no direct evidence"})

## iOS Setup Required

- Add `GoogleService-Info.plist` to the iOS app target after creating an iOS app in the same Firebase project.
- Configure the iOS bundle ID in Firebase and keep it aligned with the Xcode target bundle identifier.
- Add FirebaseAuth for login, signup, and phone OTP flows.
- Add FirebaseFirestore for users, products, orders, carts, and addresses collections.
- Add FirebaseStorage if product images are stored outside Firestore document fields.
- Phone OTP on iOS requires APNs/app verification setup and cannot be proven by this Windows/Linux generator.

## Mock-First Behavior

The generated SwiftUI project uses local mock services first. Replace `MockAuthService`, `MockProductService`, and `MockOrderService` only after the iOS Firebase app is configured and a real Xcode build can verify SDK integration.
"""


def provisional_build_verification_markdown() -> str:
    return """# Build Verification

- Final status: PREVIEW_ONLY
- Real Xcode build: not run yet.
- Reason: build verification has not completed for this artifact, or macOS/Xcode is unavailable.
- Rule: this project must not be marked BUILDABLE unless `xcodebuild` or an equivalent real macOS build succeeds.
"""


def _inventory(output_dir: Path, source_root: Path | None) -> dict[str, Any]:
    inventory_path = output_dir / "repo_inventory.json"
    if source_root and source_root.exists():
        inventory = scan_android_repo(source_root)
        write_json(inventory_path, inventory)
        return inventory
    if inventory_path.exists():
        import json

        return json.loads(inventory_path.read_text(encoding="utf-8"))
    inventory = {
        "total_files_scanned": 0,
        "file_type_counts": {},
        "detected_screens": [],
        "detected_screenshots": [],
        "detected_firebase_usage": {"detected": False, "evidence": []},
        "detected_room_usage": {"detected": False, "evidence": []},
        "detected_glide_image_loading_usage": {"detected": False, "evidence": []},
    }
    write_json(inventory_path, inventory)
    return inventory


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            output.append(value)
    return output
