import re
from pathlib import Path

from app.analyzers.backend_api_analyzer import detect_literal_endpoints
from app.schemas.app_ir import AppIR, DataModel, DetectedSourceType, Screen, ScreenType, UIComponent, UIComponentType

VIEW_RE = re.compile(r"struct\s+([A-Z][A-Za-z0-9_]*)\s*:\s*View")
CODABLE_RE = re.compile(r"(?:struct|class)\s+([A-Z][A-Za-z0-9_]*)\s*:\s*([^{]+)\{(.*?)\n?\s*\}", re.DOTALL)
VIEWMODEL_RE = re.compile(r"(?:class|final\s+class)\s+([A-Z][A-Za-z0-9_]*(?:ViewModel|Store))\s*:\s*[^{}\n]*(?:ObservableObject|@Observable)")
BUSINESS_FUNC_RE = re.compile(r"\bfunc\s+([A-Za-z_][A-Za-z0-9_]*(?:calculate|validate|total|amount|score|eligible|discount)[A-Za-z0-9_]*)\s*\(", re.IGNORECASE)


def analyze_ios_repo(repo_path: Path) -> AppIR:
    swift_files = list(repo_path.rglob("*.swift"))
    screens: list[Screen] = []
    models: list[DataModel] = []
    navigation: set[str] = set()
    storage: set[str] = set()
    auth: set[str] = set()
    features: set[str] = set()
    view_models: set[str] = set()
    business_logic_items: set[str] = set()

    for path in swift_files:
        rel = str(path.relative_to(repo_path)).replace("\\", "/")
        text = path.read_text(encoding="utf-8", errors="ignore")
        for name in VIEW_RE.findall(text):
            screens.append(
                Screen(
                    name=name,
                    type=_infer_screen_type(name, text),
                    source_files=[rel],
                    route=name,
                    ui_components=_infer_swiftui_components(text),
                    data_dependencies=_infer_data_dependencies(text),
                )
            )
        for name, protocols, body in CODABLE_RE.findall(text):
            if "Codable" in protocols or "Decodable" in protocols or "Encodable" in protocols:
                fields = re.findall(r"(?:let|var)\s+([A-Za-z_][A-Za-z0-9_]*)\s*:", body)
                models.append(DataModel(name=name, fields=fields, source_files=[rel]))
        for destination in re.findall(r"NavigationLink\s*\([^)]*destination:\s*([A-Z][A-Za-z0-9_]*)", text):
            navigation.add(destination)
        if "NavigationStack" in text:
            navigation.add("NavigationStack")
        if "TabView" in text:
            navigation.add("TabView")
        view_models.update(VIEWMODEL_RE.findall(text))
        business_logic_items.update(_business_logic_items(text, rel))
        if "UserDefaults" in text:
            storage.add("UserDefaults")
        if "Keychain" in text:
            storage.add("Keychain")
        if "URLSession" in text:
            features.add("api_client")
        if "FirebaseAuth" in text:
            auth.add("Firebase Auth")
        for marker, feature in {
            "AVCapture": "camera",
            "MapKit": "maps",
            "StoreKit": "payments",
            "UserNotifications": "push_notifications",
            "UNUserNotificationCenter": "push_notifications",
            "BackgroundTasks": "background_services",
            "CLLocation": "location",
            "HealthKit": "healthkit",
            "HKHealthStore": "healthkit",
            "Keychain": "keychain",
        }.items():
            if marker in text:
                features.add(feature)
        if "URLSession" in text or ".dataTask(" in text:
            features.add("api_client")

    platform_risks = _risk_items(features)
    return AppIR(
        app_name=repo_path.name,
        detected_source_type=DetectedSourceType.ios,
        source_frameworks=["SwiftUI"] if screens else ["iOS"],
        screens=_dedupe_screens(screens),
        navigation=sorted(navigation),
        models=_dedupe_models(models),
        api_endpoints=detect_literal_endpoints(swift_files, repo_path),
        business_rules=sorted(business_logic_items),
        business_logic_items=sorted(business_logic_items),
        view_models=sorted(view_models),
        state_management=["ObservableObject"] if view_models else [],
        dependencies=_detect_dependencies(repo_path),
        permissions=[],
        assets=_detect_assets(repo_path),
        platform_features=sorted(features),
        platform_risks=platform_risks,
        storage=sorted(storage),
        auth=sorted(auth),
        kmp_candidates=_kmp_candidates(models, business_logic_items),
        risk_items=platform_risks,
    )


def _infer_screen_type(name: str, text: str) -> ScreenType:
    haystack = f"{name} {text[:800]}".lower()
    for marker, screen_type in {
        "login": ScreenType.login,
        "onboarding": ScreenType.onboarding,
        "dashboard": ScreenType.dashboard,
        "list": ScreenType.list,
        "detail": ScreenType.detail,
        "form": ScreenType.form,
        "profile": ScreenType.profile,
        "setting": ScreenType.settings,
    }.items():
        if marker in haystack:
            return screen_type
    return ScreenType.unknown


def _infer_swiftui_components(text: str) -> list[UIComponent]:
    mapping = {
        "Text(": UIComponentType.text,
        "Button(": UIComponentType.button,
        "TextField(": UIComponentType.textfield,
        "SecureField(": UIComponentType.textfield,
        "Image(": UIComponentType.image,
        "List": UIComponentType.list,
        "TabView": UIComponentType.tabbar,
        "NavigationStack": UIComponentType.navbar,
        "NavigationLink": UIComponentType.navbar,
        "Form": UIComponentType.form,
    }
    return [UIComponent(type=kind, confidence=0.72) for marker, kind in mapping.items() if marker in text]


def _infer_data_dependencies(text: str) -> list[str]:
    return sorted(set(re.findall(r"\b([A-Z][A-Za-z0-9]*(?:ViewModel|Service|Repository|Store))\b", text)))


def _detect_dependencies(root: Path):
    from app.schemas.app_ir import Dependency

    deps = []
    package = root / "Package.swift"
    if package.exists():
        text = package.read_text(encoding="utf-8", errors="ignore")
        for name in re.findall(r"\.package\s*\([^)]*url:\s*\"([^\"]+)\"", text):
            deps.append(Dependency(name=name, source_file="Package.swift"))
    return deps


def _detect_assets(root: Path) -> list[str]:
    return sorted(
        str(path.relative_to(root)).replace("\\", "/")
        for path in root.rglob("*")
        if path.is_file() and (".xcassets" in str(path) or path.suffix.lower() in {".png", ".jpg", ".jpeg"})
    )


def _business_logic_items(text: str, rel: str) -> set[str]:
    items = {f"{name}() in {rel}" for name in BUSINESS_FUNC_RE.findall(text)}
    for match in re.finditer(r"\bif\s+([^{}\n]*(?:eligible|discount|amount|score|total|valid)[^{}\n]*)\s*\{", text, re.IGNORECASE):
        items.add(f"conditional rule in {rel}: {match.group(1).strip()}")
    for match in re.finditer(r"\b(?:precondition|assert)\s*\(([^)\n]{1,120})\)", text):
        items.add(f"validation rule in {rel}: {match.group(1).strip()}")
    return items


def _kmp_candidates(models: list[DataModel], business_logic_items: set[str]) -> list[str]:
    candidates = [f"model:{model.name}" for model in models]
    if business_logic_items:
        candidates.append("business:validation-and-rules")
    return candidates


def _risk_items(features: set[str]) -> list[str]:
    risks = []
    for feature in sorted(features - {"api_client"}):
        risks.append(f"iOS platform-specific feature needs Android migration review: {feature}")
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
