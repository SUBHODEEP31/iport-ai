from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
SOURCE_EXTENSIONS = {".kt", ".java"}
XML_EXTENSIONS = {".xml"}
GRADLE_NAMES = {"build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"}
README_NAMES = {"readme.md", "readme.markdown"}
IGNORED_DIRS = {".git", ".gradle", "build", ".idea", "__pycache__"}

CLASS_RE = re.compile(r"\b(?:class|interface|object)\s+([A-Z][A-Za-z0-9_]*)")
DATA_CLASS_RE = re.compile(r"\bdata\s+class\s+([A-Z][A-Za-z0-9_]*)\s*\(", re.DOTALL)
GRADLE_DEP_RE = re.compile(r"(?:implementation|api|ksp|kapt|testImplementation|androidTestImplementation)\(?\s*[\"']([^\"']+)[\"']")
README_IMAGE_RE = re.compile(r"!\[[^\]]*]\(([^)]+)\)|<img[^>]+src=[\"']([^\"']+)[\"']", re.IGNORECASE)


def scan_android_repo(repo_path: Path) -> dict[str, Any]:
    root = repo_path.resolve()
    files = _candidate_files(root)
    source_files = [path for path in files if path.suffix.lower() in SOURCE_EXTENSIONS]
    xml_files = [path for path in files if path.suffix.lower() in XML_EXTENSIONS]
    gradle_files = [path for path in files if path.name in GRADLE_NAMES]
    readme_files = [path for path in files if path.name.lower() in README_NAMES]
    text_index = _text_index(source_files + xml_files + gradle_files + readme_files, root)

    screenshots = resolve_repo_screenshots(root)
    screens = detect_android_screens(root, text_index=text_index, screenshots=screenshots)
    models = detect_models(root, text_index)
    services = detect_services(root, text_index)
    dependencies = _parse_dependencies(gradle_files, root)
    manifest_info = _parse_manifest(root)
    usage = _detect_stack_usage(text_index, dependencies, readme_files)

    return {
        "repo_root": str(root),
        "total_files_scanned": len(files),
        "file_type_counts": _file_type_counts(files),
        "kotlin_java_source_files": _relative_paths(root, source_files),
        "xml_layout_files": _relative_paths(root, _layout_files(xml_files)),
        "xml_files": _relative_paths(root, xml_files),
        "manifest_info": manifest_info,
        "dependencies": dependencies,
        "detected_firebase_usage": usage["firebase"],
        "detected_room_usage": usage["room"],
        "detected_glide_image_loading_usage": usage["glide"],
        "detected_screens": screens,
        "detected_models_entities": models,
        "detected_repositories_services": services,
        "detected_screenshots": screenshots,
        "resource_files": {
            "res_layout": _relative_paths(root, [path for path in files if "/res/layout" in _posix(path.relative_to(root))]),
            "res_drawable": _relative_paths(root, [path for path in files if "/res/drawable" in _posix(path.relative_to(root))]),
            "res_mipmap": _relative_paths(root, [path for path in files if "/res/mipmap" in _posix(path.relative_to(root))]),
            "res_values": _relative_paths(root, [path for path in files if "/res/values" in _posix(path.relative_to(root))]),
            "assets": _relative_paths(root, [path for path in files if "/assets/" in _posix(path.relative_to(root)) or _posix(path.relative_to(root)).startswith("assets/")]),
        },
    }


def resolve_repo_screenshots(repo_path: Path, explicit_paths: list[str] | None = None) -> list[dict[str, Any]]:
    root = repo_path.resolve()
    candidates: list[tuple[str, str]] = []
    for readme in sorted(path for path in root.rglob("*") if path.is_file() and path.name.lower() in README_NAMES and not _ignored(path, root)):
        text = readme.read_text(encoding="utf-8", errors="ignore")
        for match in README_IMAGE_RE.finditer(text):
            raw = (match.group(1) or match.group(2) or "").strip()
            resolved = _resolve_screenshot_reference(root, readme.parent, raw)
            if resolved:
                candidates.append((raw, str(resolved)))
    for raw in explicit_paths or []:
        resolved = _resolve_screenshot_reference(root, root, raw)
        if resolved:
            candidates.append((raw, str(resolved)))
    for folder_name in ("snapshots", "screenshots", "screenshot"):
        for folder in sorted(path for path in root.rglob(folder_name) if path.is_dir() and not _ignored(path, root)):
            for image in sorted(path for path in folder.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS):
                candidates.append((_posix(image.relative_to(root)), str(image)))

    seen: set[str] = set()
    screenshots: list[dict[str, Any]] = []
    for raw, value in candidates:
        path = Path(value)
        key = str(path.resolve()).lower()
        if key in seen:
            continue
        seen.add(key)
        exists = path.exists() and path.is_file()
        width, height = _image_dimensions(path) if exists else (None, None)
        rel = _safe_relative(root, path)
        inferred_name = infer_screen_name_from_reference(rel or raw)
        screenshots.append(
            {
                "path": rel or str(path),
                "source_reference": raw,
                "exists": exists,
                "width": width,
                "height": height,
                "dimensions": f"{width}x{height}" if width and height else None,
                "inferred_screen_name": inferred_name,
                "mapped_swiftui_view_name": screenshot_to_view_name(rel or raw),
            }
        )
    return sorted(screenshots, key=lambda item: item["path"])


def detect_android_screens(
    repo_path: Path,
    *,
    text_index: dict[str, str] | None = None,
    screenshots: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    root = repo_path.resolve()
    index = text_index or _text_index(_candidate_files(root), root)
    by_view: dict[str, dict[str, Any]] = {}

    for rel, text in index.items():
        if not rel.endswith((".kt", ".java")):
            continue
        for class_name in CLASS_RE.findall(text):
            if not class_name.endswith(("Activity", "Fragment")):
                continue
            for view_name in android_class_to_view_names(class_name, rel, text):
                _merge_screen(
                    by_view,
                    view_name,
                    android_name=class_name,
                    kind="activity" if class_name.endswith("Activity") else "fragment",
                    source_files=[rel],
                    layout_files=_layout_candidates_for_class(root, class_name),
                    evidence=[f"class:{class_name}", rel],
                    confidence=0.74,
                )

    for rel, text in index.items():
        if "/res/navigation/" not in f"/{rel}" or not rel.endswith(".xml"):
            continue
        for item in _navigation_fragments(text):
            class_name = item["class_name"]
            for view_name in android_class_to_view_names(class_name, rel, text):
                _merge_screen(
                    by_view,
                    view_name,
                    android_name=class_name.rsplit(".", 1)[-1],
                    kind="navigation_destination",
                    source_files=[rel],
                    layout_files=[item["layout"]] if item.get("layout") else [],
                    route=item.get("id"),
                    evidence=[f"navigation:{item.get('id')}", rel],
                    confidence=0.82,
                )

    for rel in sorted(index):
        if "/res/layout/" not in f"/{rel}" or not rel.endswith(".xml"):
            continue
        name = Path(rel).stem
        view_name = layout_name_to_view_name(name)
        if view_name:
            _merge_screen(
                by_view,
                view_name,
                android_name=name,
                kind="xml_layout",
                source_files=[rel],
                layout_files=[rel],
                evidence=[f"layout:{name}", rel],
                confidence=0.58,
            )

    for screenshot in screenshots or []:
        view_name = screenshot.get("mapped_swiftui_view_name")
        if not view_name:
            continue
        _merge_screen(
            by_view,
            view_name,
            android_name=screenshot.get("inferred_screen_name") or Path(screenshot.get("path", "")).stem,
            kind="screenshot",
            source_files=[screenshot.get("path", "")],
            layout_files=[],
            evidence=[f"screenshot:{screenshot.get('path')}"],
            confidence=0.64 if screenshot.get("exists") else 0.35,
        )

    return sorted(by_view.values(), key=lambda item: (item["swiftui_view_name"], item["android_name"]))


def detect_models(repo_path: Path, text_index: dict[str, str] | None = None) -> list[dict[str, Any]]:
    root = repo_path.resolve()
    index = text_index or _text_index(_candidate_files(root), root)
    models: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for rel, text in index.items():
        if not rel.endswith((".kt", ".java")):
            continue
        for match in DATA_CLASS_RE.finditer(text):
            name = match.group(1)
            key = (rel, name)
            if key in seen:
                continue
            seen.add(key)
            entity = "@Entity" in text[max(0, match.start() - 300) : match.start() + 300]
            models.append(
                {
                    "name": name,
                    "source_file": rel,
                    "is_room_entity": entity,
                    "mapped_swift_file": f"Models/{model_to_swift_name(name)}.swift",
                }
            )
    return models


def detect_services(repo_path: Path, text_index: dict[str, str] | None = None) -> list[dict[str, Any]]:
    root = repo_path.resolve()
    index = text_index or _text_index(_candidate_files(root), root)
    services: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    suffixes = ("Repository", "RepoInterface", "DataSource", "Service", "Dao", "Database", "ViewModel", "Adapter")
    for rel, text in index.items():
        if not rel.endswith((".kt", ".java")):
            continue
        for class_name in CLASS_RE.findall(text):
            if not class_name.endswith(suffixes):
                continue
            key = (rel, class_name)
            if key in seen:
                continue
            seen.add(key)
            services.append(
                {
                    "name": class_name,
                    "source_file": rel,
                    "kind": _service_kind(class_name),
                    "mapped_swift_file": service_to_swift_file(class_name),
                }
            )
    return services


def android_class_to_view_names(class_name: str, rel: str = "", text: str = "") -> list[str]:
    key = class_name.lower()
    special = {
        "launchactivity": ["SplashView"],
        "loginfragment": ["LoginView"],
        "signupfragment": ["SignupView"],
        "otpactivity": ["OTPVerificationView"],
        "homefragment": ["HomeCustomerView", "HomeSellerView"],
        "productdetailsfragment": ["ProductDetailView"],
        "cartfragment": ["CartView"],
        "selectaddressfragment": ["AddressSelectionView"],
        "selectpaymentfragment": ["PaymentMethodView"],
        "ordersfragment": ["OrdersView"],
        "orderdetailsfragment": ["OrderDetailView"],
        "ordersdetailsfragment": ["OrderDetailView"],
        "ordersuccessfragment": ["OrderSuccessView"],
        "addeditproductfragment": ["AddProductView"],
        "profilefragment": ["ProfileView"],
        "accountfragment": ["SignOutView"],
    }
    if key in special:
        return special[key]
    base = re.sub(r"(Fragment|Activity)$", "", class_name)
    base = base.replace("Details", "Detail").replace("AddEdit", "Add")
    if base.lower() == "address":
        base = "AddressSelection"
    if base.lower() == "favorites":
        base = "HomeCustomer"
    return [f"{base}View"] if base else []


def layout_name_to_view_name(layout_name: str) -> str | None:
    name = layout_name.lower()
    special = {
        "activity_launch": "SplashView",
        "activity_otp": "OTPVerificationView",
        "fragment_login": "LoginView",
        "fragment_signup": "SignupView",
        "fragment_home": "HomeCustomerView",
        "fragment_product_details": "ProductDetailView",
        "fragment_cart": "CartView",
        "fragment_select_address": "AddressSelectionView",
        "fragment_select_payment": "PaymentMethodView",
        "fragment_order_success": "OrderSuccessView",
        "fragment_add_edit_product": "AddProductView",
        "fragment_orders": "OrdersView",
        "fragment_order_details": "OrderDetailView",
        "fragment_profile": "ProfileView",
        "fragment_account": "SignOutView",
    }
    if name in special:
        return special[name]
    if not name.startswith(("fragment_", "activity_")):
        return None
    base = re.sub(r"^(fragment|activity)_", "", name)
    return _pascal(base) + "View"


def screenshot_to_view_name(reference: str) -> str:
    stem = Path(reference.split("#", 1)[0].split("?", 1)[0]).stem.lower()
    stem = stem.replace("shopping-", "")
    special = {
        "launcher": "SplashView",
        "splash": "SplashView",
        "home-customer": "HomeCustomerView",
        "home-seller": "HomeSellerView",
        "product": "ProductDetailView",
        "cart": "CartView",
        "select-address": "AddressSelectionView",
        "choose-pay": "PaymentMethodView",
        "payment": "PaymentMethodView",
        "order-success": "OrderSuccessView",
        "add-product": "AddProductView",
        "orders": "OrdersView",
        "order-detail": "OrderDetailView",
        "login": "LoginView",
        "sign-up": "SignupView",
        "signup": "SignupView",
        "otp": "OTPVerificationView",
        "profile": "ProfileView",
        "sign-out": "SignOutView",
        "signout": "SignOutView",
    }
    return special.get(stem, _pascal(stem) + "View")


def infer_screen_name_from_reference(reference: str) -> str:
    view_name = screenshot_to_view_name(reference)
    return re.sub(r"(?<!^)([A-Z])", r" \1", view_name.removesuffix("View")).replace("O T P", "OTP")


def model_to_swift_name(name: str) -> str:
    return {
        "UserData": "User",
        "OrderItem": "Order",
    }.get(name, name)


def service_to_swift_file(class_name: str) -> str:
    lowered = class_name.lower()
    if "auth" in lowered:
        return "Services/MockAuthService.swift"
    if "order" in lowered:
        return "Services/MockOrderService.swift"
    if "product" in lowered:
        return "Services/MockProductService.swift"
    if "address" in lowered or "user" in lowered:
        return "Services/MockAuthService.swift"
    if "adapter" in lowered:
        return "Views/" + class_name.removesuffix("Adapter") + "Row.swift"
    return "Services/MockProductService.swift"


def _candidate_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file() or _ignored(path, root):
            continue
        rel = _posix(path.relative_to(root))
        suffix = path.suffix.lower()
        if (
            suffix in SOURCE_EXTENSIONS
            or suffix in XML_EXTENSIONS
            or suffix in IMAGE_EXTENSIONS
            or path.name in GRADLE_NAMES
            or path.name.lower() in README_NAMES
            or rel.startswith("assets/")
            or "/assets/" in f"/{rel}"
        ):
            files.append(path)
    return sorted(files)


def _ignored(path: Path, root: Path) -> bool:
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        parts = path.parts
    return any(part in IGNORED_DIRS for part in parts)


def _text_index(files: list[Path], root: Path) -> dict[str, str]:
    index: dict[str, str] = {}
    for path in files:
        if path.suffix.lower() in IMAGE_EXTENSIONS:
            continue
        if path.suffix.lower() not in {".kt", ".java", ".xml", ".md", ".markdown", ".gradle", ".kts"} and path.name not in GRADLE_NAMES:
            continue
        try:
            index[_posix(path.relative_to(root))] = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
    return index


def _file_type_counts(files: list[Path]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for path in files:
        key = path.suffix.lower().lstrip(".") or path.name.lower()
        if path.name in GRADLE_NAMES:
            key = "gradle"
        elif path.name.lower() in README_NAMES:
            key = "readme"
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def _layout_files(xml_files: list[Path]) -> list[Path]:
    return [path for path in xml_files if "/res/layout/" in _posix(path)]


def _relative_paths(root: Path, files: list[Path]) -> list[str]:
    return [_posix(path.relative_to(root)) for path in sorted(files)]


def _parse_dependencies(gradle_files: list[Path], root: Path) -> list[dict[str, str | None]]:
    deps: list[dict[str, str | None]] = []
    seen: set[tuple[str, str]] = set()
    for path in gradle_files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        rel = _posix(path.relative_to(root))
        for value in GRADLE_DEP_RE.findall(text):
            parts = value.split(":")
            name = ":".join(parts[:2]) if len(parts) >= 2 else value
            version = parts[2] if len(parts) >= 3 else None
            key = (rel, value)
            if key not in seen:
                deps.append({"name": name, "version": version, "source_file": rel, "raw": value})
                seen.add(key)
    return deps


def _parse_manifest(root: Path) -> dict[str, Any]:
    manifests: list[dict[str, Any]] = []
    android_ns = "{http://schemas.android.com/apk/res/android}"
    for path in root.rglob("AndroidManifest.xml"):
        if _ignored(path, root):
            continue
        rel = _posix(path.relative_to(root))
        try:
            tree = ET.parse(path)
        except ET.ParseError:
            manifests.append({"source_file": rel, "parse_error": True})
            continue
        manifest = tree.getroot()
        permissions = []
        activities = []
        services = []
        for element in manifest.iter():
            tag = element.tag.rsplit("}", 1)[-1]
            name = element.attrib.get(android_ns + "name") or element.attrib.get("android:name")
            if tag == "uses-permission" and name:
                permissions.append(name)
            elif tag == "activity" and name:
                activities.append({"name": name, "exported": element.attrib.get(android_ns + "exported")})
            elif tag == "service" and name:
                services.append({"name": name})
        manifests.append(
            {
                "source_file": rel,
                "package": manifest.attrib.get("package"),
                "permissions": sorted(permissions),
                "activities": activities,
                "services": services,
            }
        )
    return {"manifests": manifests}


def _detect_stack_usage(index: dict[str, str], dependencies: list[dict[str, str | None]], readme_files: list[Path]) -> dict[str, dict[str, Any]]:
    dep_blob = " ".join(str(dep.get("raw") or dep.get("name") or "") for dep in dependencies).lower()
    evidence = {"firebase": set(), "room": set(), "glide": set()}
    for rel, text in index.items():
        lowered = text.lower()
        if "firebase" in lowered or "google-services" in lowered:
            evidence["firebase"].add(rel)
        if "androidx.room" in lowered or "@entity" in lowered or "@dao" in lowered or "room-runtime" in lowered:
            evidence["room"].add(rel)
        if "glide" in lowered or "bumptech" in lowered:
            evidence["glide"].add(rel)
    if "firebase" in dep_blob:
        evidence["firebase"].add("Gradle dependencies")
    if "room" in dep_blob:
        evidence["room"].add("Gradle dependencies")
    if "glide" in dep_blob or "bumptech" in dep_blob:
        evidence["glide"].add("Gradle dependencies")
    for readme in readme_files:
        text = readme.read_text(encoding="utf-8", errors="ignore").lower()
        rel = readme.name
        if "firebase" in text:
            evidence["firebase"].add(rel)
        if "room" in text:
            evidence["room"].add(rel)
        if "glide" in text:
            evidence["glide"].add(rel)
    return {
        key: {"detected": bool(values), "evidence": sorted(values)}
        for key, values in evidence.items()
    }


def _navigation_fragments(text: str) -> list[dict[str, str | None]]:
    items: list[dict[str, str | None]] = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return items
    android_ns = "{http://schemas.android.com/apk/res/android}"
    tools_ns = "{http://schemas.android.com/tools}"
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1] != "fragment":
            continue
        class_name = element.attrib.get(android_ns + "name") or element.attrib.get("android:name") or ""
        if not class_name:
            continue
        layout = element.attrib.get(tools_ns + "layout") or element.attrib.get("tools:layout")
        if layout and layout.startswith("@layout/"):
            layout = "app/src/main/res/layout/" + layout.removeprefix("@layout/") + ".xml"
        items.append(
            {
                "id": (element.attrib.get(android_ns + "id") or element.attrib.get("android:id") or "").removeprefix("@+id/").removeprefix("@id/"),
                "class_name": class_name,
                "layout": layout,
            }
        )
    return items


def _layout_candidates_for_class(root: Path, class_name: str) -> list[str]:
    base = re.sub(r"(Fragment|Activity)$", "", class_name)
    snake = re.sub(r"(?<!^)([A-Z])", r"_\1", base).lower()
    prefixes = ["fragment", "activity"]
    candidates = [f"{prefix}_{snake}.xml" for prefix in prefixes]
    candidates.extend(
        {
            "product_details": "fragment_product_details.xml",
            "order_details": "fragment_order_details.xml",
            "order_success": "fragment_order_success.xml",
            "select_address": "fragment_select_address.xml",
            "select_payment": "fragment_select_payment.xml",
            "add_edit_product": "fragment_add_edit_product.xml",
        }.get(snake, "")
        for _ in [0]
    )
    found = []
    for candidate in [item for item in candidates if item]:
        for path in root.rglob(candidate):
            if "/res/layout/" in _posix(path):
                found.append(_posix(path.relative_to(root)))
    return sorted(set(found))


def _merge_screen(
    by_view: dict[str, dict[str, Any]],
    view_name: str,
    *,
    android_name: str,
    kind: str,
    source_files: list[str],
    layout_files: list[str],
    evidence: list[str],
    confidence: float,
    route: str | None = None,
) -> None:
    existing = by_view.get(view_name)
    if not existing:
        by_view[view_name] = {
            "android_name": android_name,
            "swiftui_view_name": view_name,
            "kind": kind,
            "source_files": sorted(set(filter(None, source_files))),
            "layout_files": sorted(set(filter(None, layout_files))),
            "route": route,
            "evidence": sorted(set(filter(None, evidence))),
            "confidence": confidence,
        }
        return
    existing["source_files"] = sorted(set(existing["source_files"] + list(filter(None, source_files))))
    existing["layout_files"] = sorted(set(existing["layout_files"] + list(filter(None, layout_files))))
    existing["evidence"] = sorted(set(existing["evidence"] + list(filter(None, evidence))))
    existing["confidence"] = round(max(existing["confidence"], confidence), 2)
    if route and not existing.get("route"):
        existing["route"] = route
    if kind == "navigation_destination":
        existing["kind"] = kind


def _resolve_screenshot_reference(root: Path, base_dir: Path, raw: str) -> Path | None:
    value = raw.strip().strip('"').strip("'")
    if not value or value.startswith("{") or value.startswith("[") or "\n" in value:
        return None
    value = value.split(" ", 1)[0]
    parsed = urlparse(value)
    if parsed.scheme in {"http", "https", "data"}:
        return None
    if parsed.scheme and parsed.scheme not in {"file"}:
        return None
    cleaned = unquote(parsed.path or value).split("#", 1)[0].split("?", 1)[0]
    if not Path(cleaned).suffix.lower() in IMAGE_EXTENSIONS:
        return None
    path = Path(cleaned)
    if path.is_absolute():
        return path
    root_candidate = (root / path).resolve()
    base_candidate = (base_dir / path).resolve()
    if root_candidate.exists() or str(path).replace("\\", "/").startswith(("snapshots/", "screenshots/", "screenshot/")):
        return root_candidate
    return base_candidate


def _image_dimensions(path: Path) -> tuple[int | None, int | None]:
    try:
        from PIL import Image
    except ModuleNotFoundError:
        return None, None
    try:
        with Image.open(path) as image:
            return image.size
    except Exception:
        return None, None


def _safe_relative(root: Path, path: Path) -> str | None:
    try:
        return _posix(path.resolve().relative_to(root))
    except ValueError:
        return None


def _service_kind(class_name: str) -> str:
    lowered = class_name.lower()
    if "repository" in lowered or lowered.endswith("repointerface"):
        return "repository"
    if "datasource" in lowered:
        return "data_source"
    if lowered.endswith("dao"):
        return "room_dao"
    if lowered.endswith("database"):
        return "room_database"
    if lowered.endswith("viewmodel"):
        return "view_model"
    if lowered.endswith("adapter"):
        return "adapter"
    return "service"


def _pascal(value: str) -> str:
    parts = re.findall(r"[A-Za-z0-9]+", value)
    return "".join(part[:1].upper() + part[1:] for part in parts) or "Generated"


def _posix(path: Path | str) -> str:
    return str(path).replace("\\", "/")
