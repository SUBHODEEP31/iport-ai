import re
from pathlib import Path

from app.analyzers.backend_api_analyzer import detect_literal_endpoints
from app.schemas.app_ir import AppIR, DataModel, Dependency, DetectedSourceType, Screen, ScreenType, UIComponent, UIComponentType

WIDGET_RE = re.compile(r"class\s+([A-Z][A-Za-z0-9_]*)\s+extends\s+(StatelessWidget|StatefulWidget)")
ROUTE_RE = re.compile(r"['\"](/[^'\"]*)['\"]\s*:")
CLASS_RE = re.compile(r"class\s+([A-Z][A-Za-z0-9_]*)")
BUSINESS_FUNC_RE = re.compile(r"\b(?:Future<[^>]+>\s+|[A-Za-z0-9_<>,?]+\s+)?([A-Za-z_][A-Za-z0-9_]*(?:calculate|validate|total|score|eligible|discount)[A-Za-z0-9_]*)\s*\(", re.IGNORECASE)


def analyze_flutter_repo(repo_path: Path) -> AppIR:
    dart_files = list((repo_path / "lib").rglob("*.dart")) if (repo_path / "lib").exists() else []
    screens: list[Screen] = []
    models: list[DataModel] = []
    routes: set[str] = set()
    storage: set[str] = set()
    auth: set[str] = set()
    features: set[str] = set()
    state_management: set[str] = set()
    business_logic_items: set[str] = set()

    for path in dart_files:
        rel = str(path.relative_to(repo_path)).replace("\\", "/")
        text = path.read_text(encoding="utf-8", errors="ignore")
        for name, _kind in WIDGET_RE.findall(text):
            screens.append(
                Screen(
                    name=name,
                    type=_infer_screen_type(name, text),
                    source_files=[rel],
                    route=_route_for_name(name, text),
                    ui_components=_infer_flutter_components(text),
                    data_dependencies=[],
                )
            )
        for name, body in re.findall(r"class\s+([A-Z][A-Za-z0-9_]*)\s*\{(.*?)\n?\s*\}", text, re.DOTALL):
            if "Widget build(" not in body:
                fields = re.findall(r"(?:final\s+)?(?:String|int|double|bool|DateTime)\s+([A-Za-z_][A-Za-z0-9_]*)", body)
                if fields:
                    models.append(DataModel(name=name, fields=fields, source_files=[rel]))
        routes.update(match for match in ROUTE_RE.findall(text))
        routes.update(re.findall(r"Navigator\.(?:pushNamed|restorablePushNamed)\s*\([^,]+,\s*['\"]([^'\"]+)['\"]", text))
        routes.update(re.findall(r"MaterialPageRoute\s*\([^)]*builder:\s*\([^)]*\)\s*=>\s*([A-Z][A-Za-z0-9_]*)", text))
        state_management.update(_state_management_from_text(text))
        business_logic_items.update(_business_logic_items(text, rel))
        if "shared_preferences" in text:
            storage.add("shared_preferences")
        if "firebase_auth" in text:
            auth.add("Firebase Auth")
        if "package:http" in text or "package:dio" in text or "Dio(" in text:
            features.add("api_client")
        for marker, feature in {
            "camera": "camera",
            "google_maps_flutter": "maps",
            "in_app_purchase": "payments",
            "firebase_messaging": "push_notifications",
        }.items():
            if marker in text:
                features.add(feature)

    dependencies = _parse_pubspec(repo_path / "pubspec.yaml")
    dep_names = {dep.name for dep in dependencies}
    state_management.update(_state_management_from_dependencies(dep_names))
    if "http" in dep_names or "dio" in dep_names:
        features.add("api_client")

    return AppIR(
        app_name=repo_path.name,
        detected_source_type=DetectedSourceType.flutter,
        source_frameworks=["Flutter"],
        screens=_dedupe_screens(screens),
        navigation=sorted(routes),
        models=_dedupe_models(models),
        api_endpoints=detect_literal_endpoints(dart_files, repo_path),
        business_rules=sorted(business_logic_items),
        business_logic_items=sorted(business_logic_items),
        state_management=sorted(state_management),
        dependencies=dependencies,
        permissions=[],
        assets=_detect_flutter_assets(repo_path),
        platform_features=sorted(features),
        platform_risks=_risk_items(dependencies, features),
        storage=sorted(storage),
        auth=sorted(auth),
        kmp_candidates=_kmp_candidates(models, business_logic_items),
        risk_items=_risk_items(dependencies, features),
    )


def _parse_pubspec(path: Path) -> list[Dependency]:
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8", errors="ignore")
    dependencies = _load_dependencies(text)
    output: list[Dependency] = []
    for name, version in dependencies.items():
        if name == "flutter":
            continue
        output.append(Dependency(name=name, version=str(version) if isinstance(version, str) else None, source_file="pubspec.yaml"))
    return output


def _load_dependencies(text: str) -> dict[str, str | None]:
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(text) or {}
        deps = data.get("dependencies", {}) or {}
        return {str(name): version if isinstance(version, str) else None for name, version in deps.items()}
    except ModuleNotFoundError:
        deps: dict[str, str | None] = {}
        in_dependencies = False
        for line in text.splitlines():
            if line.startswith("dependencies:"):
                in_dependencies = True
                continue
            if in_dependencies and line and not line.startswith(" ") and not line.startswith("\t"):
                break
            if in_dependencies:
                match = re.match(r"\s{2}([A-Za-z0-9_-]+):\s*(.*)?$", line)
                if match:
                    deps[match.group(1)] = match.group(2).strip() or None
        return deps


def _infer_screen_type(name: str, text: str) -> ScreenType:
    haystack = f"{name} {text[:800]}".lower()
    if "login" in haystack:
        return ScreenType.login
    if "onboarding" in haystack:
        return ScreenType.onboarding
    if "listview" in haystack or "list" in haystack:
        return ScreenType.list
    if "form" in haystack or "textfield" in haystack:
        return ScreenType.form
    if "profile" in haystack:
        return ScreenType.profile
    if "setting" in haystack:
        return ScreenType.settings
    return ScreenType.unknown


def _route_for_name(name: str, text: str) -> str | None:
    lowered = name.replace("Screen", "").replace("Page", "").lower()
    match = re.search(rf"['\"](/[^'\"]*{lowered}[^'\"]*)['\"]", text, re.IGNORECASE)
    return match.group(1) if match else None


def _infer_flutter_components(text: str) -> list[UIComponent]:
    mapping = {
        "Text(": UIComponentType.text,
        "ElevatedButton(": UIComponentType.button,
        "TextField(": UIComponentType.textfield,
        "Image(": UIComponentType.image,
        "ListView": UIComponentType.list,
        "Card(": UIComponentType.card,
        "BottomNavigationBar": UIComponentType.tabbar,
        "AppBar(": UIComponentType.navbar,
        "Form(": UIComponentType.form,
        "GridView": UIComponentType.list,
        "Scaffold(": UIComponentType.navbar,
    }
    return [UIComponent(type=kind, confidence=0.7) for marker, kind in mapping.items() if marker in text]


def _state_management_from_text(text: str) -> set[str]:
    hints = set()
    lowered = text.lower()
    for marker, name in {
        "provider": "provider",
        "bloc": "bloc",
        "riverpod": "riverpod",
        "getx": "getx",
        "get.put": "getx",
    }.items():
        if marker in lowered:
            hints.add(name)
    return hints


def _state_management_from_dependencies(dep_names: set[str]) -> set[str]:
    hints = set()
    for dep in dep_names:
        lowered = dep.lower()
        if lowered in {"provider", "flutter_bloc", "bloc", "riverpod", "flutter_riverpod", "get", "getx"}:
            hints.add(lowered)
    return hints


def _business_logic_items(text: str, rel: str) -> set[str]:
    items = {f"{name}() in {rel}" for name in BUSINESS_FUNC_RE.findall(text) if name not in {"if", "for", "while"}}
    for match in re.finditer(r"\bif\s*\(([^)\n]*(?:eligible|discount|amount|score|total|valid)[^)\n]*)\)", text, re.IGNORECASE):
        items.add(f"conditional rule in {rel}: {match.group(1).strip()}")
    return items


def _kmp_candidates(models: list[DataModel], business_logic_items: set[str]) -> list[str]:
    candidates = [f"model:{model.name}" for model in models]
    if business_logic_items:
        candidates.append("business:validation-and-rules")
    return candidates


def _detect_flutter_assets(root: Path) -> list[str]:
    pubspec = root / "pubspec.yaml"
    if not pubspec.exists():
        return []
    text = pubspec.read_text(encoding="utf-8", errors="ignore")
    return sorted(set(re.findall(r"^\s+-\s+([A-Za-z0-9_./-]+)$", text, re.MULTILINE)))


def _risk_items(dependencies: list[Dependency], features: set[str]) -> list[str]:
    risks = ["Flutter to native is a rewrite guided by extracted structure, not a direct code conversion."]
    risky = {"firebase_auth", "google_maps_flutter", "in_app_purchase", "camera", "firebase_messaging"}
    for dep in dependencies:
        if dep.name in risky:
            risks.append(f"Flutter plugin requires native migration review: {dep.name}")
    for feature in sorted(features - {"api_client"}):
        risks.append(f"Platform-specific Flutter feature needs native review: {feature}")
    return risks


def _dedupe_screens(screens: list[Screen]) -> list[Screen]:
    seen = set()
    result = []
    for screen in screens:
        if screen.name not in seen:
            seen.add(screen.name)
            result.append(screen)
    return result


def _dedupe_models(models: list[DataModel]) -> list[DataModel]:
    seen = set()
    result = []
    for model in models:
        if model.name not in seen:
            seen.add(model.name)
            result.append(model)
    return result
