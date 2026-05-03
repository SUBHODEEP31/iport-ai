import re
from dataclasses import dataclass
from pathlib import Path

from app.core.paths import ensure_dir
from app.generators.swift_naming import sanitizeSwiftTypeName, sanitize_swift_file_stem, sanitize_swift_type_reference
from app.generators.shopping_swiftui_template import shopping_template_files
from app.schemas.app_ir import AppIR, DataField, DataModel, Screen, ScreenRole, ScreenType
from app.schemas.reports import GeneratedFile, GeneratedRepoManifest
from app.services.filesystem import write_json, write_text
from app.ui.ui_parity_models import ScreenBlueprint


@dataclass(frozen=True)
class TranslationPlan:
    screens: list[Screen]
    primary_model: DataModel | None
    repository_name: str
    list_screen: Screen | None
    detail_screen: Screen | None
    create_screen: Screen | None
    edit_screen: Screen | None
    actions: set[str]
    screen_view_models: dict[str, str]


def generate_swiftui_app(app_ir: AppIR, output_dir: Path, ui_blueprints: list[ScreenBlueprint] | None = None) -> GeneratedRepoManifest:
    root = ensure_dir(output_dir / "swiftui_app")
    files: list[GeneratedFile] = []
    app_ir = _swift_safe_app_ir(app_ir)
    blueprints = {sanitizeSwiftTypeName(blueprint.screen_name, fallback="ScreenView"): blueprint for blueprint in (ui_blueprints or [])}
    plan = _translation_plan(app_ir)
    app_sources = _all_source_files(app_ir)
    template_mode = _should_generate_shopping_template(app_ir)

    _add(files, write_text(root / "PortPilotGeneratedApp.swift", _with_header(_app_entry(), app_sources, ["SwiftUI app entry point", f"source_grounded_translation={app_ir.source_grounded_translation}"], "medium")), "SwiftUI app entry point")
    _add(files, write_text(root / "ContentView.swift", _with_header(_content_view(app_ir, plan), app_sources, _navigation_evidence(app_ir, plan), "medium")), "Root navigation view", True)
    _add(files, write_text(root / "AppTheme.swift", _with_header(_app_theme(ui_blueprints or []), app_sources, ["shared SwiftUI theme generated for source-grounded translation"], "medium")), "SwiftUI design tokens and theme")
    _add(files, write_text(root / "Components" / "PrimaryButton.swift", _with_header(_primary_button(), app_sources, ["reusable component for Compose Button mappings"], "medium")), "Reusable primary button")
    _add(files, write_text(root / "Components" / "AppCard.swift", _with_header(_app_card(), app_sources, ["reusable component for Compose Card mappings"], "medium")), "Reusable card container")
    _add(files, write_text(root / "Components" / "AppTextField.swift", _with_header(_app_text_field(), app_sources, ["reusable component for Compose TextField mappings"], "medium")), "Reusable text field")
    _add(files, write_text(root / "Components" / "EmptyStateView.swift", _with_header(_empty_state_view(), app_sources, ["empty-state support for source list screens"], "medium")), "Reusable empty state")
    _add(files, write_text(root / "PreviewData.swift", _with_header(_preview_data(app_ir, plan), app_sources, ["mock data for offline preview only"], "medium")), "SwiftUI preview sample data")
    _add(files, write_text(root / "PREVIEW_GUIDE.md", _preview_guide()), "SwiftUI preview guide")

    if app_ir.api_endpoints:
        endpoint_sources = sorted({endpoint.source_file for endpoint in app_ir.api_endpoints if endpoint.source_file})
        _add(files, write_text(root / "Services" / "APIService.swift", _with_header(_api_service(app_ir), endpoint_sources, [f"{endpoint.method} {endpoint.path}" for endpoint in app_ir.api_endpoints], "medium")), "Evidence-backed async API service stubs", True)

    if _should_generate_repository(app_ir, plan):
        repo_sources = _repository_sources(app_ir) or app_sources
        _add(files, write_text(root / "Repositories" / f"{sanitize_swift_file_stem(plan.repository_name)}.swift", _with_header(_repository(app_ir, plan), repo_sources, _repository_evidence(app_ir, plan), "medium")), "Source-grounded repository equivalent", True)

    for model in app_ir.models:
        model_name = sanitize_swift_file_stem(model.name, fallback="GeneratedModel")
        _add(files, write_text(root / "Models" / f"{model_name}.swift", _with_header(_model_content(model), model.source_files, [f"data class/entity:{model.name}", "fields:" + ", ".join(model.fields)], "high")), f"Model scaffold for {model.name}", True)

    if not app_ir.models:
        fallback_model = "import Foundation\n\nstruct GeneratedModel: Identifiable, Codable {\n    var id: String = UUID().uuidString\n}\n"
        _add(files, write_text(root / "Models" / "GeneratedModel.swift", _with_header(fallback_model, app_sources, ["No source data model detected; generated minimal identity model."], "low")), "Fallback generated model", True)

    for view_model_name, source_screen in _view_models_to_generate(app_ir, plan).items():
        safe_view_model_name = sanitizeSwiftTypeName(view_model_name, fallback="ScreenViewModel")
        _add(files, write_text(root / "ViewModels" / f"{sanitize_swift_file_stem(safe_view_model_name)}.swift", _with_header(_view_model_content(safe_view_model_name, source_screen, app_ir, plan), _screen_sources(app_ir, source_screen.name) or app_sources, _view_model_evidence(safe_view_model_name, source_screen, app_ir, plan), _confidence_for_screen(source_screen))), f"ObservableObject equivalent for {safe_view_model_name}", True)

    if template_mode:
        _add_shopping_template_files(root, files, app_ir)
    else:
        for screen in plan.screens or [_fallback_screen()]:
            screen_name = sanitize_swift_file_stem(screen.name, fallback="ScreenView")
            _add(files, write_text(root / "Screens" / f"{screen_name}.swift", _screen_view(screen, app_ir, plan, blueprints.get(screen.name))), f"Source-grounded SwiftUI screen for {screen.name}", True)

    manifest = GeneratedRepoManifest(generator="swiftui_generator", target_type="ios_swiftui", files=files)
    write_json(root / "generated_repo_manifest.json", manifest)
    return manifest


def _add(files: list[GeneratedFile], path: Path, purpose: str, manual: bool = False) -> None:
    files.append(GeneratedFile(path=str(path), purpose=purpose, manual_review_required=manual))


def _should_generate_shopping_template(app_ir: AppIR) -> bool:
    haystack = " ".join(
        [app_ir.app_name]
        + [screen.name for screen in app_ir.screens]
        + [model.name for model in app_ir.models]
        + app_ir.repositories
        + app_ir.view_models
        + app_ir.platform_features
    ).lower()
    return "product" in haystack and ("cart" in haystack or "shopping" in haystack) and ("firebase" in haystack or "order" in haystack)


def _add_shopping_template_files(root: Path, files: list[GeneratedFile], app_ir: AppIR) -> None:
    for relative_path, content in shopping_template_files(app_ir).items():
        manual = relative_path.endswith(".md") or relative_path.startswith(".github/")
        _add(files, write_text(root / relative_path, content), "Mock-first shopping SwiftUI project file", manual)


def _swift_safe_app_ir(app_ir: AppIR) -> AppIR:
    screen_names: dict[str, str] = {}
    model_names: dict[str, str] = {}
    used_screens: set[str] = set()
    used_models: set[str] = set()

    screens = []
    for screen in app_ir.screens:
        safe_name = _unique_swift_name(sanitizeSwiftTypeName(screen.name, fallback="ScreenView"), used_screens)
        screen_names[screen.name] = safe_name
        screens.append(screen.model_copy(update={"name": safe_name}))

    for model in app_ir.models:
        safe_name = _unique_swift_name(sanitizeSwiftTypeName(model.name, fallback="GeneratedModel"), used_models)
        model_names[model.name] = safe_name
    models = []
    for model in app_ir.models:
        safe_name = model_names[model.name]
        typed_fields = [
            field.model_copy(update={"swift_type": sanitize_swift_type_reference(_replace_type_name(field.swift_type, model_names))})
            for field in model.typed_fields
        ]
        models.append(model.model_copy(update={"name": safe_name, "typed_fields": typed_fields}))

    return app_ir.model_copy(
        update={
            "screens": screens,
            "models": models,
            "view_models": _dedupe_strings([sanitizeSwiftTypeName(name, fallback="ScreenViewModel") for name in app_ir.view_models]),
            "repositories": _dedupe_strings([sanitizeSwiftTypeName(name, fallback="AppRepository") for name in app_ir.repositories]),
            "use_cases": _dedupe_strings([sanitizeSwiftTypeName(name, fallback="UseCase") for name in app_ir.use_cases]),
            "database_entities": _dedupe_strings([sanitizeSwiftTypeName(model_names.get(name, name), fallback="Entity") for name in app_ir.database_entities]),
        }
    )


def _replace_type_name(value: str | None, replacements: dict[str, str]) -> str | None:
    if not value:
        return value
    result = value
    for source, target in replacements.items():
        result = re.sub(rf"\b{re.escape(source)}\b", target, result)
    return result


def _unique_swift_name(name: str, used: set[str]) -> str:
    candidate = name
    index = 2
    while candidate in used:
        candidate = f"{name}{index}"
        index += 1
    used.add(candidate)
    return candidate


def _translation_plan(app_ir: AppIR) -> TranslationPlan:
    screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    primary_model = _primary_model(app_ir)
    repository_name = sanitizeSwiftTypeName(f"{primary_model.name}Repository" if primary_model else "AppRepository", fallback="AppRepository")
    list_screen = _first_screen(screens, lambda screen: _is_list_screen(screen))
    detail_screen = _first_screen(screens, lambda screen: screen.type == ScreenType.detail or _name_has(screen, ["detail"]))
    create_screen = _first_screen(screens, lambda screen: _is_crud_form_screen(screen) and _name_has(screen, ["add", "create", "entry", "new"]))
    edit_screen = _first_screen(screens, lambda screen: _is_crud_form_screen(screen) and _name_has(screen, ["edit", "update"]))
    if create_screen is None:
        create_screen = _first_screen(screens, lambda screen: _is_crud_form_screen(screen) and screen != edit_screen)
    actions = _detected_actions(app_ir)
    screen_view_models = {screen.name: sanitizeSwiftTypeName(_view_model_name_for_screen(screen, app_ir), fallback="ScreenViewModel") for screen in screens}
    return TranslationPlan(
        screens=screens,
        primary_model=primary_model,
        repository_name=repository_name,
        list_screen=list_screen,
        detail_screen=detail_screen,
        create_screen=create_screen,
        edit_screen=edit_screen,
        actions=actions,
        screen_view_models=screen_view_models,
    )


def _primary_model(app_ir: AppIR) -> DataModel | None:
    if not app_ir.models:
        return None
    entity_names = set(app_ir.database_entities)
    for model in app_ir.models:
        if model.name in entity_names and _form_fields(model):
            return model
    for model in app_ir.models:
        lowered = model.name.lower()
        if not lowered.endswith(("uistate", "state", "details")) and _form_fields(model):
            return model
    return next((model for model in app_ir.models if _form_fields(model)), app_ir.models[0])


def _main_model_name(plan: TranslationPlan) -> str:
    return sanitizeSwiftTypeName(plan.primary_model.name if plan.primary_model else "GeneratedModel", fallback="GeneratedModel")


def _first_screen(screens: list[Screen], predicate) -> Screen | None:
    return next((screen for screen in screens if predicate(screen)), None)


def _name_has(screen: Screen, parts: list[str]) -> bool:
    haystack = f"{screen.name} {screen.route or ''}".lower()
    return any(part in haystack for part in parts)


def _is_list_screen(screen: Screen) -> bool:
    node_types = {node.type for node in screen.compose_ui_tree}
    return screen.type in {ScreenType.list, ScreenType.dashboard} or "LazyColumn" in node_types


def _is_form_screen(screen: Screen) -> bool:
    node_types = {node.type for node in screen.compose_ui_tree}
    return screen.type in {ScreenType.form, ScreenType.login, ScreenType.profile, ScreenType.settings} or bool(node_types & {"TextField", "OutlinedTextField"})


def _is_crud_form_screen(screen: Screen) -> bool:
    return screen.type == ScreenType.form or _name_has(screen, ["add", "create", "entry", "new", "edit", "update", "form"])


def _detected_actions(app_ir: AppIR) -> set[str]:
    text = " ".join(
        app_ir.business_logic_items
        + app_ir.view_models
        + app_ir.repositories
        + [tree.function_name for tree in app_ir.compose_ui_tree]
        + [action for tree in app_ir.compose_ui_tree for action in tree.actions]
        + [node.action or "" for screen in app_ir.screens for node in screen.compose_ui_tree]
    ).lower()
    action_markers = {
        "add": ["add", "create", "insert", "new"],
        "update": ["edit", "update"],
        "delete": ["delete", "remove"],
        "decrement": ["sell", "decrement", "decrease", "reduce"],
        "increment": ["increment", "increase"],
        "validate": ["validate", "valid"],
        "calculate": ["calculate", "total", "amount", "score", "discount"],
        "submit": ["submit", "save", "login", "signin", "sign in"],
    }
    return {action for action, markers in action_markers.items() if any(marker in text for marker in markers)}


def _view_model_name_for_screen(screen: Screen, app_ir: AppIR) -> str:
    screen_name = sanitizeSwiftTypeName(screen.name, fallback="ScreenView")
    base = screen_name.removesuffix("Screen")
    candidates = [f"{base}ViewModel", f"{screen_name}ViewModel"]
    for candidate in candidates:
        if candidate in app_ir.view_models:
            return sanitizeSwiftTypeName(candidate, fallback="ScreenViewModel")
    lowered_base = base.lower()
    for name in app_ir.view_models:
        if lowered_base and lowered_base in name.lower():
            return sanitizeSwiftTypeName(name, fallback="ScreenViewModel")
    return sanitizeSwiftTypeName(f"{base or screen_name}ViewModel", fallback="ScreenViewModel")


def _view_models_to_generate(app_ir: AppIR, plan: TranslationPlan) -> dict[str, Screen]:
    output: dict[str, Screen] = {}
    fallback = plan.screens[0] if plan.screens else _fallback_screen()
    for screen in plan.screens or [fallback]:
        output[sanitizeSwiftTypeName(plan.screen_view_models.get(screen.name, _view_model_name_for_screen(screen, app_ir)), fallback="ScreenViewModel")] = screen
    for source_view_model in app_ir.view_models:
        output.setdefault(sanitizeSwiftTypeName(source_view_model, fallback="ScreenViewModel"), fallback)
    return output


def _should_generate_repository(app_ir: AppIR, plan: TranslationPlan) -> bool:
    return bool(plan.primary_model or app_ir.repositories or app_ir.storage or app_ir.api_endpoints)


def _with_header(content: str, source_files: list[str], evidence: list[str], confidence: str = "medium") -> str:
    sources = source_files or ["No direct source file recorded"]
    source_lines = "\n".join(f"// - {source}" for source in _dedupe_strings(sources))
    evidence_lines = "\n".join(f"// - {item}" for item in _dedupe_strings([item for item in evidence if item])[:10]) or "// - Source evidence unavailable"
    return f"""// Generated from:
{source_lines}
// Evidence:
{evidence_lines}
// Confidence: {confidence}

{content.lstrip()}"""


def _all_source_files(app_ir: AppIR) -> list[str]:
    files: list[str] = []
    for screen in app_ir.screens:
        files.extend(screen.source_files)
    for model in app_ir.models:
        files.extend(model.source_files)
    for endpoint in app_ir.api_endpoints:
        if endpoint.source_file:
            files.append(endpoint.source_file)
    return _dedupe_strings(files)


def _screen_sources(app_ir: AppIR, name: str) -> list[str]:
    return _dedupe_strings([source for screen in app_ir.screens if screen.name == name for source in screen.source_files])


def _repository_sources(app_ir: AppIR) -> list[str]:
    markers = tuple(repository.lower().replace("repository", "") for repository in app_ir.repositories)
    model_sources = {source for model in app_ir.models for source in model.source_files if model.name in app_ir.database_entities}
    repo_like_sources = {
        source
        for screen in app_ir.screens
        for source in screen.source_files
        if markers and any(marker and marker in source.lower() for marker in markers)
    }
    return _dedupe_strings(sorted(model_sources | repo_like_sources))


def _navigation_evidence(app_ir: AppIR, plan: TranslationPlan) -> list[str]:
    start = _start_screen(plan)
    evidence = [f"start:{start.name}"]
    evidence.extend(f"route:{item}" for item in app_ir.navigation[:8])
    evidence.extend(f"screen:{screen.name}" for screen in plan.screens[:8])
    return evidence


def _screen_evidence(screen: Screen) -> list[str]:
    evidence = [f"composable:{screen.name}", f"role:{screen.role.value}", f"type:{screen.type.value}"]
    if screen.route:
        evidence.append(f"route:{screen.route}")
    evidence.extend(f"compose:{node.type}" for node in screen.compose_ui_tree[:8])
    evidence.extend(f"action:{node.action}" for node in screen.compose_ui_tree if node.action)
    return evidence


def _repository_evidence(app_ir: AppIR, plan: TranslationPlan) -> list[str]:
    evidence = ["repository equivalent generated from source evidence"]
    if plan.primary_model:
        evidence.append(f"model:{plan.primary_model.name}")
    evidence.extend(f"repository:{name}" for name in app_ir.repositories[:4])
    evidence.extend(f"storage:{item}" for item in app_ir.storage[:4])
    evidence.extend(f"api:{endpoint.method} {endpoint.path}" for endpoint in app_ir.api_endpoints[:4])
    if app_ir.storage:
        evidence.append("SwiftData/CoreData migration marked manual; MVP uses in-memory state.")
    return evidence


def _view_model_evidence(view_model_name: str, screen: Screen, app_ir: AppIR, plan: TranslationPlan) -> list[str]:
    evidence = [f"viewModel:{view_model_name}", f"screen:{screen.name}"]
    if view_model_name in app_ir.view_models:
        evidence.append("source ViewModel name matched")
    if plan.primary_model:
        evidence.append(f"model:{plan.primary_model.name}")
    evidence.extend(f"action:{action}" for action in sorted(plan.actions))
    return evidence + _screen_evidence(screen)


def _confidence_for_screen(screen: Screen) -> str:
    if screen.source_files and screen.compose_ui_tree:
        return "high"
    if screen.source_files:
        return "medium"
    return "low"


def _dedupe_strings(values) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            output.append(value)
    return output


def _app_entry() -> str:
    return """import SwiftUI

struct PortPilotGeneratedApp: App {
    var body: some Scene {
        WindowGroup {
            ContentView()
        }
    }
}
"""


def _content_view(app_ir: AppIR, plan: TranslationPlan) -> str:
    start = _start_screen(plan)
    return f"""import SwiftUI

struct ContentView: View {{
    var body: some View {{
        NavigationStack {{
            {_screen_invocation(start, plan)}
        }}
        .tint(AppTheme.primaryColor)
    }}
}}

#Preview("App Navigation") {{
    ContentView()
}}
"""


def _start_screen(plan: TranslationPlan) -> Screen:
    return plan.list_screen or _first_screen(plan.screens, lambda screen: screen.type in {ScreenType.login, ScreenType.dashboard, ScreenType.profile, ScreenType.settings}) or plan.create_screen or (plan.screens[0] if plan.screens else _fallback_screen())


def _screen_invocation(screen: Screen, plan: TranslationPlan) -> str:
    screen_name = sanitizeSwiftTypeName(screen.name, fallback="ScreenView")
    if _screen_requires_model(screen, plan):
        return f"{screen_name}(item: PreviewData.{_sample_array_name(plan.primary_model)}[0])"
    return f"{screen_name}()"


def _screen_requires_model(screen: Screen, plan: TranslationPlan) -> bool:
    return bool(plan.primary_model and screen.name in {getattr(plan.detail_screen, "name", None), getattr(plan.edit_screen, "name", None)})


def _model_content(model: DataModel) -> str:
    fields = _model_fields(model)
    has_id = any(field.name == "id" for field in fields)
    model_name = sanitizeSwiftTypeName(model.name, fallback="GeneratedModel")
    lines = ["import Foundation", "", f"struct {model_name}: Identifiable, Codable {{"]
    if not has_id:
        lines.append("    var id: String = UUID().uuidString")
    for field in fields:
        lines.append(_swift_property(field))
    lines.append("}")
    return "\n".join(lines) + "\n"


def _model_fields(model: DataModel | None) -> list[DataField]:
    if not model:
        return []
    if model.typed_fields:
        return _dedupe_fields(model.typed_fields)
    return _dedupe_fields([DataField(name=field, swift_type="String", nullable=True) for field in model.fields])


def _form_fields(model: DataModel | None) -> list[DataField]:
    return [
        field
        for field in _model_fields(model)
        if field.name != "id" and _base_swift_type(field) in {"String", "Int", "Int64", "Double", "Bool"}
    ]


def _display_fields(model: DataModel | None) -> list[DataField]:
    fields = [field for field in _model_fields(model) if field.name != "id"]
    return fields[:4] if fields else []


def _id_field(model: DataModel | None) -> DataField | None:
    return next((field for field in _model_fields(model) if field.name == "id"), None)


def _id_type(model: DataModel | None) -> str:
    field = _id_field(model)
    return field.swift_type if field and field.swift_type else "String"


def _base_swift_type(field: DataField) -> str:
    return sanitize_swift_type_reference(field.swift_type or "String").rstrip("?")


def _dedupe_fields(fields: list[DataField]) -> list[DataField]:
    seen: set[str] = set()
    output: list[DataField] = []
    for field in fields:
        if field.name not in seen:
            seen.add(field.name)
            output.append(field)
    return output


def _swift_property(field: DataField) -> str:
    swift_type = sanitize_swift_type_reference(field.swift_type or "String")
    suffix = "?"
    default = " = nil"
    if not field.nullable:
        suffix = ""
        default = _swift_default(field)
    if field.name == "id" and swift_type in {"Int", "Int64"} and not default:
        default = " = 0"
    if field.name == "id" and swift_type == "String" and not default:
        default = ' = ""'
    return f"    var {field.name}: {swift_type}{suffix}{default}"


def _swift_default(field: DataField) -> str:
    if field.default_value is None:
        return ""
    value = field.default_value.strip()
    swift_type = sanitize_swift_type_reference(field.swift_type or "String")
    if value in {"null", "nil"}:
        return " = nil" if field.nullable else ""
    if value in {"listOf()", "mutableListOf()", "arrayListOf()", "ArrayList()", "emptyArray()"} or value.startswith(("emptyList", "emptySet", "emptyMap")):
        return " = []"
    if re.fullmatch(r"(?:ArrayList|HashSet|LinkedList|MutableList|listOf|mutableListOf|arrayListOf)<[^>]*>\(\)", value):
        return " = []"
    if re.fullmatch(r"(?:hashMapOf|mapOf|mutableMapOf|HashMap)<[^>]*>\(\)", value):
        return " = [:]"
    if swift_type == "String":
        return f" = {value}" if value.startswith('"') else f' = "{_swift_string(value)}"'
    if swift_type == "Bool" and value.lower() in {"true", "false"}:
        return f" = {value.lower()}"
    if swift_type in {"Int", "Int64", "Double"} and _is_number(value):
        return f" = {value}"
    if re.fullmatch(r"[A-Z][A-Za-z0-9_]*\([^)]*\)", value):
        return f" = {value}"
    return ""


def _is_number(value: str) -> bool:
    try:
        float(value)
        return True
    except ValueError:
        return False


def _screen_view(screen: Screen, app_ir: AppIR, plan: TranslationPlan, blueprint: ScreenBlueprint | None = None) -> str:
    screen_name = sanitizeSwiftTypeName(screen.name, fallback="ScreenView")
    body = _screen_body(screen, app_ir, plan)
    preview_name = _preview_name(screen)
    evidence = "; ".join(blueprint.source_evidence if blueprint else [f"AppIR screen:{screen.name}"])
    confidence = blueprint.confidence if blueprint else 0.45
    view_model_name = sanitizeSwiftTypeName(plan.screen_view_models.get(screen.name, _view_model_name_for_screen(screen, app_ir)), fallback="ScreenViewModel")
    item_param = ""
    init_block = ""
    preview_call = f"{screen_name}()"
    if _screen_requires_model(screen, plan) and plan.primary_model:
        item_param = f"    let item: {sanitizeSwiftTypeName(plan.primary_model.name, fallback='GeneratedModel')}\n\n"
    content = f"""import SwiftUI

// Source evidence: {evidence}
// UI parity confidence: {confidence:.2f}
// Source-grounded scaffold; source actions that cannot be completed locally are marked as stubs.
struct {screen_name}: View {{
{item_param}    @StateObject private var viewModel = {view_model_name}()
{init_block}
    var body: some View {{
{body}
    }}
}}

#Preview("{preview_name}") {{
    NavigationStack {{
        {preview_call}
    }}
}}
"""
    if item_param:
        content = content.replace(f"    @StateObject private var viewModel = {view_model_name}()\n", "")
        vm_name = view_model_name
        model_name = sanitizeSwiftTypeName(plan.primary_model.name, fallback="GeneratedModel")
        content = content.replace(
            f"struct {screen_name}: View {{\n{item_param}",
            f"struct {screen_name}: View {{\n{item_param}    @StateObject private var viewModel: {vm_name}\n\n    init(item: {model_name} = PreviewData.{_sample_array_name(plan.primary_model)}[0]) {{\n        self.item = item\n        _viewModel = StateObject(wrappedValue: {vm_name}(item: item))\n    }}\n\n",
        )
    return _with_header(content, screen.source_files, _screen_evidence(screen), _confidence_for_screen(screen))


def _screen_body(screen: Screen, app_ir: AppIR, plan: TranslationPlan) -> str:
    if plan.primary_model and screen == plan.list_screen:
        return _list_body(screen, plan)
    if plan.primary_model and screen == plan.detail_screen:
        return _detail_body(plan)
    if screen.type == ScreenType.login:
        return _login_body(screen, plan)
    if screen.type in {ScreenType.profile, ScreenType.settings}:
        return _settings_body(screen)
    if plan.primary_model and screen.name in {getattr(plan.create_screen, "name", None), getattr(plan.edit_screen, "name", None)}:
        return _form_body(screen, plan, is_edit=screen == plan.edit_screen)
    if screen.type == ScreenType.dashboard or _name_has(screen, ["dashboard"]):
        return _dashboard_body(screen)
    mapped = _compose_tree_body(screen)
    if mapped:
        return mapped
    title = _title(screen)
    return f"""        VStack(alignment: .leading, spacing: 16) {{
            Text("{_swift_string(title)}")
                .font(.headline)
            Text("Source evidence was incomplete for this screen.")
                .font(.footnote)
                .foregroundStyle(.secondary)
        }}
        .padding()
        .navigationTitle("{_swift_string(title)}")"""


def _list_body(screen: Screen, plan: TranslationPlan) -> str:
    model = plan.primary_model
    assert model is not None
    detail_link_start = ""
    detail_link_end = ""
    if plan.detail_screen:
        detail_link_start = f"""                NavigationLink {{
                    {sanitizeSwiftTypeName(plan.detail_screen.name, fallback="DetailView")}(item: item)
                }} label: {{
"""
        detail_link_end = "                }\n"
    create_toolbar = ""
    if plan.create_screen:
        create_toolbar = f"""
        .toolbar {{
            ToolbarItem(placement: .navigationBarTrailing) {{
                NavigationLink {{
                    {sanitizeSwiftTypeName(plan.create_screen.name, fallback="FormView")}()
                }} label: {{
                    Image(systemName: "plus")
                }}
                .accessibilityLabel("Add")
            }}
        }}"""
    return f"""        List {{
            ForEach(viewModel.items) {{ item in
{detail_link_start}{_model_row("item", model, 20 if detail_link_start else 16)}
{detail_link_end}            }}
        }}
        .overlay {{
            if viewModel.items.isEmpty {{
                EmptyStateView(title: "No Items", message: "No source records are available in the generated in-memory repository.")
            }}
        }}
        .navigationTitle("{_swift_string(_title(screen))}"){create_toolbar}"""


def _model_row(variable: str, model: DataModel, indent: int) -> str:
    fields = _display_fields(model)
    pad = " " * indent
    if not fields:
        return f'{pad}Text("Record")'
    first = fields[0]
    lines = [f"{pad}VStack(alignment: .leading, spacing: AppTheme.smallSpacing) {{"]
    lines.append(f"{pad}    Text({_value_text(variable, first)})")
    lines.append(f"{pad}        .font(.headline)")
    for field in fields[1:3]:
        lines.append(f"{pad}    Text({_value_text(variable, field)})")
        lines.append(f"{pad}        .font(.subheadline)")
        lines.append(f"{pad}        .foregroundStyle(.secondary)")
    lines.append(f"{pad}}}")
    return "\n".join(lines)


def _detail_body(plan: TranslationPlan) -> str:
    model = plan.primary_model
    assert model is not None
    rows = "\n".join(f'                LabeledContent("{_label(field.name)}", value: {_value_text("viewModel.item", field)})' for field in _display_fields(model))
    edit_link = f"""

                NavigationLink("Edit") {{
                    {sanitizeSwiftTypeName(plan.edit_screen.name, fallback="EditView")}(item: viewModel.item)
                }}""" if plan.edit_screen else ""
    delete_button = """
                Button("Delete", role: .destructive) {
                    viewModel.deleteItem()
                }""" if "delete" in plan.actions else ""
    decrement_button = """
                Button("Decrement") {
                    viewModel.decrementItem()
                }""" if "decrement" in plan.actions and _numeric_mutation_field(model) else ""
    increment_button = """
                Button("Increment") {
                    viewModel.incrementItem()
                }""" if "increment" in plan.actions and _numeric_mutation_field(model) else ""
    return f"""        List {{
            Section("Details") {{
{rows or '                Text("No display fields were detected.")'}
            }}
            Section {{
{decrement_button}{increment_button}{edit_link}
{delete_button}
            }}
        }}
        .navigationTitle("Details")"""


def _form_body(screen: Screen, plan: TranslationPlan, *, is_edit: bool) -> str:
    model = plan.primary_model
    assert model is not None
    fields = _form_fields(model)
    field_lines = "\n".join(_form_field_line(field) for field in fields)
    method = "saveExisting" if is_edit else "saveNew"
    title = _title(screen)
    return f"""        Form {{
            Section("{_swift_string(model.name)}") {{
{field_lines or '                Text("No editable fields were detected in the source model.")'}
            }}
            if let validationMessage = viewModel.validationMessage {{
                Text(validationMessage)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }}
            Button("Save") {{
                _ = viewModel.{method}()
            }}
            .disabled(!viewModel.isValid)
        }}
        .navigationTitle("{_swift_string(title)}")"""


def _form_field_line(field: DataField) -> str:
    label = _label(field.name)
    if _base_swift_type(field) == "Bool":
        return f"""                Toggle("{_swift_string(label)}", isOn: $viewModel.{field.name}Value)"""
    keyboard = ".decimalPad" if _base_swift_type(field) == "Double" else ".numberPad" if _base_swift_type(field) in {"Int", "Int64"} else None
    suffix = f"\n                    .keyboardType({keyboard})" if keyboard else ""
    return f"""                TextField("{_swift_string(label)}", text: $viewModel.{field.name}){suffix}"""


def _login_body(screen: Screen, plan: TranslationPlan) -> str:
    fields = _compose_field_labels(screen) or ["Email", "Password"]
    lines = []
    for label in _dedupe_strings(fields):
        if "password" in label.lower():
            lines.append(f'            SecureField("{_swift_string(label)}", text: $viewModel.password)')
        else:
            property_name = _safe_property(label)
            lines.append(f'            TextField("{_swift_string(label)}", text: $viewModel.{property_name})')
    return f"""        Form {{
{chr(10).join(lines)}
            Button("Submit") {{
                viewModel.submit()
            }}
        }}
        .navigationTitle("{_swift_string(_title(screen))}")"""


def _settings_body(screen: Screen) -> str:
    labels = _compose_text_labels(screen)[:5]
    rows = "\n".join(f'                LabeledContent("{_swift_string(label)}", value: "")' for label in labels)
    return f"""        Form {{
            Section("{_swift_string(_title(screen))}") {{
{rows or '                Toggle("Enabled", isOn: .constant(true))'}
            }}
        }}
        .navigationTitle("{_swift_string(_title(screen))}")"""


def _dashboard_body(screen: Screen) -> str:
    labels = _compose_text_labels(screen) or [_title(screen)]
    cards = "\n".join(
        f"""            AppCard {{
                Text("{_swift_string(label)}")
                    .font(.headline)
            }}"""
        for label in labels[:6]
    )
    return f"""        ScrollView {{
            VStack(spacing: AppTheme.spacing) {{
{cards}
            }}
            .padding()
        }}
        .navigationTitle("{_swift_string(_title(screen))}")"""


def _compose_tree_body(screen: Screen) -> str | None:
    node_types = [node.type for node in screen.compose_ui_tree]
    text_labels = _compose_text_labels(screen)
    field_labels = _compose_field_labels(screen)
    button_nodes = [node for node in screen.compose_ui_tree if node.type in {"Button", "OutlinedButton", "FloatingActionButton"}]
    title = _title(screen)
    if "LazyColumn" in node_types:
        return f"""        List {{
            ForEach(PreviewData.sampleItems) {{ item in
                VStack(alignment: .leading, spacing: AppTheme.smallSpacing) {{
                    Text(item.title)
                        .font(.headline)
                    Text(item.subtitle)
                        .foregroundStyle(.secondary)
                }}
            }}
        }}
        .navigationTitle("{_swift_string(title)}")"""
    if field_labels:
        fields = "\n".join(f'            AppTextField(title: "{_swift_string(label)}", text: $viewModel.{_safe_property(label)})' for label in _dedupe_strings(field_labels))
        return f"""        Form {{
{fields}
            Button("{_swift_string(button_nodes[0].label if button_nodes and button_nodes[0].label else "Submit")}") {{
                viewModel.submit()
            }}
        }}
        .navigationTitle("{_swift_string(title)}")"""
    if text_labels or button_nodes:
        texts = "\n".join(f'            Text("{_swift_string(label)}")' for label in text_labels[:6])
        buttons = "\n".join(
            f"""            PrimaryButton(title: "{_swift_string(node.label or "Continue")}") {{
                viewModel.submit()
            }}"""
            for node in button_nodes[:2]
        )
        container = _swiftui_container_for_nodes(node_types)
        return f"""        {container} {{
{texts or f'            Text("{_swift_string(title)}")'}
{buttons}
        }}
        .padding()
        .navigationTitle("{_swift_string(title)}")"""
    return None


def _swiftui_container_for_nodes(node_types: list[str]) -> str:
    if "Box" in node_types:
        return "ZStack(alignment: .center)"
    if "Row" in node_types:
        return "HStack(alignment: .center, spacing: AppTheme.spacing)"
    return "VStack(alignment: .leading, spacing: AppTheme.spacing)"


def _compose_text_labels(screen: Screen) -> list[str]:
    return [node.label for node in screen.compose_ui_tree if node.type == "Text" and node.label]


def _compose_field_labels(screen: Screen) -> list[str]:
    return [node.label for node in screen.compose_ui_tree if node.type in {"TextField", "OutlinedTextField"} and node.label]


def _app_theme(blueprints: list[ScreenBlueprint]) -> str:
    token = blueprints[0].design_tokens_used if blueprints else None
    primary = token.primary_color if token else "#0f766e"
    background = token.background_color if token else "#f8fafc"
    text = token.text_color if token else "#111827"
    return f"""import SwiftUI

enum AppTheme {{
    static let primaryColor = Color(hex: "{primary}") ?? .teal
    static let backgroundColor = Color(hex: "{background}") ?? Color(.systemGroupedBackground)
    static let textColor = Color(hex: "{text}") ?? .primary
    static let cornerRadius: CGFloat = 8
    static let spacing: CGFloat = 16
    static let smallSpacing: CGFloat = 8
}}

extension Color {{
    init?(hex: String) {{
        let cleaned = hex.trimmingCharacters(in: CharacterSet.alphanumerics.inverted)
        guard let value = Int(cleaned, radix: 16) else {{ return nil }}
        let red = Double((value >> 16) & 0xff) / 255
        let green = Double((value >> 8) & 0xff) / 255
        let blue = Double(value & 0xff) / 255
        self.init(red: red, green: green, blue: blue)
    }}
}}
"""


def _primary_button() -> str:
    return """import SwiftUI

struct PrimaryButton: View {
    let title: String
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .fontWeight(.semibold)
                .frame(maxWidth: .infinity)
                .padding()
                .background(AppTheme.primaryColor)
                .foregroundStyle(.white)
                .clipShape(RoundedRectangle(cornerRadius: AppTheme.cornerRadius))
        }
    }
}

#Preview {
    PrimaryButton(title: "Continue") {}
        .padding()
}
"""


def _app_card() -> str:
    return """import SwiftUI

struct AppCard<Content: View>: View {
    @ViewBuilder var content: Content

    var body: some View {
        content
            .padding()
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(.background)
            .clipShape(RoundedRectangle(cornerRadius: AppTheme.cornerRadius))
            .shadow(color: .black.opacity(0.05), radius: 8, y: 3)
    }
}
"""


def _app_text_field() -> str:
    return """import SwiftUI

struct AppTextField: View {
    let title: String
    @Binding var text: String

    var body: some View {
        TextField(title, text: $text)
            .textFieldStyle(.roundedBorder)
            .textInputAutocapitalization(.never)
    }
}
"""


def _empty_state_view() -> str:
    return """import SwiftUI

struct EmptyStateView: View {
    let title: String
    let message: String

    var body: some View {
        VStack(spacing: AppTheme.smallSpacing) {
            Text(title).font(.headline)
            Text(message).font(.footnote).foregroundStyle(.secondary)
        }
        .multilineTextAlignment(.center)
        .frame(maxWidth: .infinity)
        .padding()
    }
}
"""


def _repository(app_ir: AppIR, plan: TranslationPlan) -> str:
    model = plan.primary_model
    if not model:
        api_line = "    private let apiService = APIService()\n" if app_ir.api_endpoints else ""
        return f"""import Foundation

final class {sanitizeSwiftTypeName(plan.repository_name, fallback="AppRepository")} {{
{api_line}    func loadMockItems() -> [PreviewItem] {{
        PreviewData.sampleItems
    }}
}}
"""
    model_name = sanitizeSwiftTypeName(model.name, fallback="GeneratedModel")
    id_type = _id_type(model)
    id_field = _id_field(model)
    next_id_storage = ""
    next_id_init = ""
    next_id_func = ""
    if id_type in {"Int", "Int64"}:
        next_id_storage = "\n    private var nextNumericID: Int"
        next_id_init = "\n        self.nextNumericID = (items.map(\\.id).max() ?? 0) + 1"
        next_id_func = f"""

    func nextID() -> {id_type} {{
        let value = nextNumericID
        nextNumericID += 1
        return value
    }}"""
    else:
        next_id_func = f"""

    func nextID() -> {id_type} {{
        UUID().uuidString
    }}"""
    mutation_field = _numeric_mutation_field(model)
    decrement = ""
    increment = ""
    if mutation_field:
        decrement = f"""

    func decrement(id: {id_type}) {{
        guard let index = items.firstIndex(where: {{ $0.id == id }}), items[index].{mutation_field.name} > 0 else {{ return }}
        items[index].{mutation_field.name} -= 1
    }}"""
        increment = f"""

    func increment(id: {id_type}) {{
        guard let index = items.firstIndex(where: {{ $0.id == id }}) else {{ return }}
        items[index].{mutation_field.name} += 1
    }}"""
    id_helpers = ""
    if id_field or True:
        id_helpers = f"""

    func item(id: {id_type}) -> {model_name}? {{
        items.first {{ $0.id == id }}
    }}"""
    return f"""import Combine
import Foundation

@MainActor
final class {sanitizeSwiftTypeName(plan.repository_name, fallback="AppRepository")}: ObservableObject {{
    static let shared = {sanitizeSwiftTypeName(plan.repository_name, fallback="AppRepository")}()

    @Published private(set) var items: [{model_name}]{next_id_storage}

    init(items: [{model_name}] = PreviewData.{_sample_array_name(model)}) {{
        self.items = items{next_id_init}
    }}{next_id_func}{id_helpers}

    func add(_ item: {model_name}) {{
        items.append(item)
    }}

    func update(_ item: {model_name}) {{
        guard let index = items.firstIndex(where: {{ $0.id == item.id }}) else {{ return }}
        items[index] = item
    }}

    func delete(_ item: {model_name}) {{
        items.removeAll {{ $0.id == item.id }}
    }}

    func delete(id: {id_type}) {{
        items.removeAll {{ $0.id == id }}
    }}{decrement}{increment}
}}
"""


def _view_model_content(view_model_name: str, screen: Screen, app_ir: AppIR, plan: TranslationPlan) -> str:
    if plan.primary_model and screen == plan.list_screen:
        return _list_view_model(view_model_name, plan)
    if plan.primary_model and screen == plan.detail_screen:
        return _detail_view_model(view_model_name, plan)
    if screen.type == ScreenType.login:
        return _login_view_model(view_model_name, screen)
    if plan.primary_model and screen.name in {getattr(plan.create_screen, "name", None), getattr(plan.edit_screen, "name", None)}:
        return _form_view_model(view_model_name, plan)
    return _generic_view_model(view_model_name, screen, app_ir, plan)


def _list_view_model(view_model_name: str, plan: TranslationPlan) -> str:
    model = plan.primary_model
    assert model is not None
    model_name = sanitizeSwiftTypeName(model.name, fallback="GeneratedModel")
    repository_name = sanitizeSwiftTypeName(plan.repository_name, fallback="AppRepository")
    view_model_name = sanitizeSwiftTypeName(view_model_name, fallback="ScreenViewModel")
    return f"""import Combine
import Foundation

@MainActor
final class {view_model_name}: ObservableObject {{
    @Published var items: [{model_name}] = []

    private let repository: {repository_name}

    init(repository: {repository_name} = .shared) {{
        self.repository = repository
        repository.$items.assign(to: &$items)
    }}
}}
"""


def _detail_view_model(view_model_name: str, plan: TranslationPlan) -> str:
    model = plan.primary_model
    assert model is not None
    model_name = sanitizeSwiftTypeName(model.name, fallback="GeneratedModel")
    repository_name = sanitizeSwiftTypeName(plan.repository_name, fallback="AppRepository")
    view_model_name = sanitizeSwiftTypeName(view_model_name, fallback="ScreenViewModel")
    mutation_field = _numeric_mutation_field(model)
    decrement = f"""

    func decrementItem() {{
        repository.decrement(id: item.id)
        refresh()
    }}""" if mutation_field else ""
    increment = f"""

    func incrementItem() {{
        repository.increment(id: item.id)
        refresh()
    }}""" if mutation_field else ""
    return f"""import Combine
import Foundation

@MainActor
final class {view_model_name}: ObservableObject {{
    @Published var item: {model_name}

    private let repository: {repository_name}

    init(item: {model_name}, repository: {repository_name} = .shared) {{
        self.item = item
        self.repository = repository
    }}

    func deleteItem() {{
        repository.delete(item)
    }}{decrement}{increment}

    private func refresh() {{
        if let updated = repository.item(id: item.id) {{
            item = updated
        }}
    }}
}}
"""


def _form_view_model(view_model_name: str, plan: TranslationPlan) -> str:
    model = plan.primary_model
    assert model is not None
    model_name = sanitizeSwiftTypeName(model.name, fallback="GeneratedModel")
    repository_name = sanitizeSwiftTypeName(plan.repository_name, fallback="AppRepository")
    view_model_name = sanitizeSwiftTypeName(view_model_name, fallback="ScreenViewModel")
    form_fields = _form_fields(model)
    bool_fields = [field for field in form_fields if _base_swift_type(field) == "Bool"]
    text_fields = [field for field in form_fields if _base_swift_type(field) != "Bool"]
    published_text = "\n".join(f'    @Published var {field.name}: String = ""' for field in text_fields)
    published_bool = "\n".join(f"    @Published var {field.name}Value: Bool = false" for field in bool_fields)
    init_assign = "\n".join(_form_prefill_line(field) for field in form_fields)
    validity = _validity_expression(form_fields)
    construct = _construct_model(model, plan)
    return f"""import Combine
import Foundation

@MainActor
final class {view_model_name}: ObservableObject {{
{published_text}
{published_bool}
    @Published var validationMessage: String?

    private let repository: {repository_name}
    private let existingID: {_id_type(model)}?

    init(item: {model_name}? = nil, repository: {repository_name} = .shared) {{
        self.repository = repository
        self.existingID = item?.id
{init_assign}
    }}

    var isValid: Bool {{
        {validity}
    }}

    func saveNew() -> Bool {{
        guard isValid else {{
            validationMessage = "Review required fields."
            return false
        }}
        repository.add(makeModel(id: repository.nextID()))
        validationMessage = nil
        return true
    }}

    func saveExisting() -> Bool {{
        guard let existingID, isValid else {{
            validationMessage = "Review required fields."
            return false
        }}
        repository.update(makeModel(id: existingID))
        validationMessage = nil
        return true
    }}

    private func makeModel(id: {_id_type(model)}) -> {model_name} {{
{construct}
    }}
}}
"""


def _form_prefill_line(field: DataField) -> str:
    if _base_swift_type(field) == "Bool":
        return f"        self.{field.name}Value = item?.{field.name} ?? false"
    return f"        self.{field.name} = item.map {{ String(describing: $0.{field.name}) }} ?? \"\""


def _validity_expression(fields: list[DataField]) -> str:
    checks: list[str] = []
    for field in fields:
        swift_type = _base_swift_type(field)
        if swift_type == "String":
            checks.append(f"!{field.name}.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty")
        elif swift_type in {"Int", "Int64"}:
            checks.append(f"Int({field.name}) != nil")
        elif swift_type == "Double":
            checks.append(f"Double({field.name}) != nil")
    return " &&\n        ".join(checks) if checks else "true"


def _construct_model(model: DataModel, plan: TranslationPlan) -> str:
    args: list[str] = []
    id_field = _id_field(model)
    if id_field:
        args.append("id: id")
    for field in _form_fields(model):
        args.append(f"{field.name}: {_parsed_form_value(field)}")
    joined = ",\n            ".join(args)
    return f"        {sanitizeSwiftTypeName(model.name, fallback='GeneratedModel')}(\n            {joined}\n        )"


def _parsed_form_value(field: DataField) -> str:
    swift_type = _base_swift_type(field)
    if swift_type == "String":
        return field.name
    if swift_type in {"Int", "Int64"}:
        return f"Int({field.name}) ?? 0"
    if swift_type == "Double":
        return f"Double({field.name}) ?? 0"
    if swift_type == "Bool":
        return f"{field.name}Value"
    return field.name


def _login_view_model(view_model_name: str, screen: Screen) -> str:
    view_model_name = sanitizeSwiftTypeName(view_model_name, fallback="LoginViewModel")
    fields = _compose_field_labels(screen) or ["Email", "Password"]
    published = "\n".join(f'    @Published var {_safe_property(label)}: String = ""' for label in _dedupe_strings(fields))
    return f"""import Foundation

@MainActor
final class {view_model_name}: ObservableObject {{
{published}
    @Published var errorMessage: String?

    func submit() {{
        // Stub: preserve source login/auth action; wire platform auth/API configuration manually.
    }}
}}
"""


def _generic_view_model(view_model_name: str, screen: Screen, app_ir: AppIR, plan: TranslationPlan) -> str:
    view_model_name = sanitizeSwiftTypeName(view_model_name, fallback="ScreenViewModel")
    field_labels = _compose_field_labels(screen)
    field_state = "\n".join(f'    @Published var {_safe_property(label)}: String = ""' for label in _dedupe_strings(field_labels))
    repository_line = f"    private let repository = {sanitizeSwiftTypeName(plan.repository_name, fallback='AppRepository')}.shared\n" if _should_generate_repository(app_ir, plan) and plan.primary_model else ""
    return f"""import Foundation

@MainActor
final class {view_model_name}: ObservableObject {{
    @Published var isLoading = false
    @Published var errorMessage: String?
{field_state}
{repository_line}
    func load() {{
        // Stub: source loading intent preserved; connect exact data source during platform integration.
    }}

    func submit() {{
        // Stub: source action intent preserved from Compose handlers.
    }}
}}
"""


def _api_service(app_ir: AppIR) -> str:
    methods = []
    for index, endpoint in enumerate(app_ir.api_endpoints):
        method_name = _api_method_name(index, endpoint.method, endpoint.path)
        methods.append(
            f"""    func {method_name}() async throws -> Data {{
        // Stub: source endpoint {endpoint.method} {endpoint.path}; configure the inherited backend base URL, auth, decoding, and error mapping.
        guard let baseURL else {{ throw URLError(.badURL) }}
        _ = baseURL.appendingPathComponent("{_swift_string(endpoint.path.lstrip('/'))}")
        throw URLError(.unsupportedURL)
    }}"""
        )
    return f"""import Foundation

final class APIService {{
    private let baseURL: URL?

    init(baseURL: URL? = nil) {{
        self.baseURL = baseURL
    }}

{chr(10).join(methods)}
}}
"""


def _api_method_name(index: int, method: str, path: str) -> str:
    parts = re.findall(r"[A-Za-z0-9]+", path)
    suffix = "".join(part[:1].upper() + part[1:] for part in parts[:4]) or str(index + 1)
    return f"{method.lower()}{suffix}"


def _preview_data(app_ir: AppIR, plan: TranslationPlan) -> str:
    model_names = ", ".join(model.name for model in app_ir.models[:4]) or "GeneratedModel"
    endpoint_names = ", ".join(f"{endpoint.method} {endpoint.path}" for endpoint in app_ir.api_endpoints[:4]) or "No detected endpoints"
    model_samples = ""
    if plan.primary_model:
        model_samples = f"""

    static let {_sample_array_name(plan.primary_model)}: [{plan.primary_model.name}] = [
{_sample_model_line(plan.primary_model, 1)},
{_sample_model_line(plan.primary_model, 2)}
    ]"""
    return f"""import Foundation

struct PreviewItem: Identifiable {{
    let id: String
    let title: String
    let subtitle: String
}}

struct PreviewProfile {{
    let name: String
    let email: String
}}

enum PreviewData {{
    static let loginHint = "Preview credentials are mock data only."
    static let formHint = "Mock input for generated form previews."
    static let detectedModels = "{_swift_string(model_names)}"
    static let detectedEndpoints = "{_swift_string(endpoint_names)}"

    static let sampleItems = [
        PreviewItem(id: "1", title: "Sample Record", subtitle: "Source-grounded preview row"),
        PreviewItem(id: "2", title: "Second Record", subtitle: "Generated from source screen hints")
    ]{model_samples}

    static let sampleProfile = PreviewProfile(
        name: "PortPilot Demo User",
        email: "demo@portpilot.local"
    )
}}
"""


def _sample_model_line(model: DataModel, index: int) -> str:
    args = ", ".join(f"{field.name}: {_sample_value(field, index)}" for field in _model_fields(model))
    return f"        {sanitizeSwiftTypeName(model.name, fallback='GeneratedModel')}({args})"


def _sample_value(field: DataField, index: int) -> str:
    swift_type = _base_swift_type(field)
    lowered = field.name.lower()
    if swift_type == "String":
        if "email" in lowered:
            return f'"user{index}@example.com"'
        if "name" in lowered or "title" in lowered:
            return f'"Sample {index}"'
        return f'"Value {index}"'
    if swift_type in {"Int", "Int64"}:
        return str(index if field.name == "id" else index * 10)
    if swift_type == "Double":
        return f"{index * 9}.99"
    if swift_type == "Bool":
        return "true" if index % 2 else "false"
    if swift_type.startswith("["):
        return "[]"
    return f"{sanitize_swift_type_reference(swift_type)}()"


def _sample_array_name(model: DataModel | None) -> str:
    if not model:
        return "sampleItems"
    return f"sample{sanitizeSwiftTypeName(model.name, fallback='GeneratedModel')}s"


def _numeric_mutation_field(model: DataModel) -> DataField | None:
    preferred = ["quantity", "count", "stock", "amount", "score", "total"]
    fields = [field for field in _model_fields(model) if _base_swift_type(field) in {"Int", "Int64", "Double"} and field.name != "id"]
    for name in preferred:
        for field in fields:
            if name in field.name.lower():
                return field
    return fields[0] if fields else None


def _value_text(variable: str, field: DataField) -> str:
    swift_type = _base_swift_type(field)
    if swift_type == "String":
        return f"{variable}.{field.name}"
    if swift_type == "Double":
        return f"String(format: \"%.2f\", {variable}.{field.name})"
    return f"String(describing: {variable}.{field.name})"


def _label(name: str) -> str:
    spaced = re.sub(r"(?<!^)([A-Z])", r" \1", name.replace("_", " "))
    return spaced[:1].upper() + spaced[1:]


def _title(screen: Screen) -> str:
    return _label(screen.name.removesuffix("Screen") or screen.name)


def _safe_property(label: str) -> str:
    parts = re.findall(r"[A-Za-z0-9]+", label)
    if not parts:
        return "textValue"
    first = parts[0].lower()
    rest = "".join(part[:1].upper() + part[1:] for part in parts[1:])
    return first + rest


def _swift_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _preview_guide() -> str:
    return """# SwiftUI Preview Guide

1. Open `generated/swiftui_app` in Xcode or copy these files into an iOS SwiftUI app target.
2. Open any generated SwiftUI view.
3. Open the Canvas with Editor > Canvas.
4. Use `#Preview` blocks to inspect generated screens with source-grounded mock data.
5. Run the full app in an iPhone Simulator to validate navigation, data wiring, and platform behavior.

Mock data is for offline preview only. Repository/API/storage implementations are marked as stubs when exact platform wiring cannot be inherited automatically.
"""


def _preview_name(screen: Screen) -> str:
    labels = {
        ScreenType.login: "Login screen",
        ScreenType.list: "List screen",
        ScreenType.dashboard: "Dashboard screen",
        ScreenType.detail: "Detail screen",
        ScreenType.form: "Form screen",
        ScreenType.profile: "Profile screen",
        ScreenType.settings: "Settings screen",
    }
    return labels.get(screen.type, f"{screen.name} screen")


def _fallback_screen() -> Screen:
    return Screen(name="AppOverviewView", type=ScreenType.unknown, role=ScreenRole.screen)
