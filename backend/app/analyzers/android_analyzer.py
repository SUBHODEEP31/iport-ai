import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from app.analyzers.android_repo_scanner import scan_android_repo
from app.analyzers.backend_api_analyzer import detect_literal_endpoints
from app.schemas.app_ir import (
    ApiEndpoint,
    AppIR,
    ComposeUINode,
    ComposeUITree,
    DataField,
    DataModel,
    Dependency,
    DetectedSourceType,
    Screen,
    ScreenRole,
    ScreenType,
    UIComponent,
    UIComponentType,
)

DATA_CLASS_NAME_RE = re.compile(r"\bdata\s+class\s+([A-Z][A-Za-z0-9_]*)\s*\(")
RETROFIT_RE = re.compile(r"@(GET|POST|PUT|PATCH|DELETE)\(\s*\"([^\"]+)\"")
GRADLE_DEP_RE = re.compile(r"(?:implementation|api|ksp|kapt)\(?\s*[\"']([^\"']+)[\"']")
NAV_RE = re.compile(r"composable\s*\(\s*\"([^\"]+)\"|navigate\s*\(\s*\"([^\"]+)\"")
CLASS_RE = re.compile(r"(?:class|interface|object)\s+([A-Z][A-Za-z0-9_]*)")
ROOM_ENTITY_RE = re.compile(r"@Entity(?:\([^)]*\))?\s*(?:data\s+)?class\s+([A-Z][A-Za-z0-9_]*)", re.DOTALL)
DAO_RE = re.compile(r"@Dao\s+interface\s+([A-Z][A-Za-z0-9_]*)")
DATABASE_RE = re.compile(r"@Database(?:\([^)]*\))?\s+abstract\s+class\s+([A-Z][A-Za-z0-9_]*)", re.DOTALL)
BUSINESS_FUNC_RE = re.compile(r"\bfun\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", re.IGNORECASE)
BUSINESS_ACTION_MARKERS = (
    "add",
    "create",
    "insert",
    "edit",
    "update",
    "delete",
    "remove",
    "sell",
    "decrement",
    "decrease",
    "increment",
    "increase",
    "validate",
    "calculate",
    "submit",
    "save",
    "load",
    "fetch",
    "read",
    "get",
    "find",
    "total",
    "amount",
    "score",
    "eligible",
    "discount",
)


@dataclass(frozen=True)
class _ComposableCandidate:
    name: str
    rel: str
    file_text: str
    body: str


def analyze_android_repo(repo_path: Path) -> AppIR:
    kotlin_java = list(repo_path.rglob("*.kt")) + list(repo_path.rglob("*.java"))
    gradle_files = list(repo_path.rglob("build.gradle")) + list(repo_path.rglob("build.gradle.kts"))
    repo_inventory = scan_android_repo(repo_path)
    screens: list[Screen] = []
    compose_trees: list[ComposeUITree] = []
    models: list[DataModel] = []
    endpoints: list[ApiEndpoint] = []
    navigation: list[str] = []
    storage: set[str] = set()
    auth: set[str] = set()
    platform_features: set[str] = set()
    view_models: set[str] = set()
    repositories: set[str] = set()
    use_cases: set[str] = set()
    database_entities: set[str] = set()
    business_logic_items: set[str] = set()
    frameworks = {"Android"}

    source_files = [
        (path, str(path.relative_to(repo_path)).replace("\\", "/"), path.read_text(encoding="utf-8", errors="ignore"))
        for path in kotlin_java
    ]
    route_constants = _extract_route_constants(source_files)
    composables = [
        candidate
        for _, rel, text in source_files
        for candidate in _extract_composables(text, rel)
    ]
    composable_names = {candidate.name for candidate in composables}
    route_destinations, route_navigation = _extract_route_destinations(source_files, route_constants, composable_names)
    navigation.extend(route_navigation)

    for path, rel, text in source_files:
        if "@Composable" in text:
            frameworks.add("Jetpack Compose")
        if "Fragment" in text or "Activity" in text:
            frameworks.add("Android Views/Activity")

        for model in _extract_data_models(text, rel):
            models.append(model)

        for method, endpoint in RETROFIT_RE.findall(text):
            endpoints.append(ApiEndpoint(method=method, path=endpoint, source_file=rel, client_hint="Retrofit"))

        for first, second in NAV_RE.findall(text):
            navigation.append(first or second)
        for route in re.findall(r"NavHost\s*\([^)]*startDestination\s*=\s*\"([^\"]+)\"", text, re.DOTALL):
            navigation.append(route)

        if "@Entity" in text or "@Dao" in text or "@Database" in text:
            storage.add("Room")
        database_entities.update(ROOM_ENTITY_RE.findall(text))
        database_entities.update(DAO_RE.findall(text))
        database_entities.update(DATABASE_RE.findall(text))
        for class_name in CLASS_RE.findall(text):
            if class_name.endswith("ViewModel"):
                view_models.add(class_name)
            if class_name.endswith("Repository"):
                repositories.add(class_name)
            if class_name.endswith("UseCase") or class_name.endswith("Interactor"):
                use_cases.add(class_name)
        business_logic_items.update(_business_logic_items(text, rel))
        if "FirebaseAuth" in text or "firebase-auth" in text:
            auth.add("Firebase Auth")
        for feature, marker in {
            "camera": "CAMERA",
            "maps": "GoogleMap",
            "payments": "BillingClient",
            "push_notifications": "FirebaseMessaging",
            "background_services": "WorkManager",
        }.items():
            if marker in text:
                platform_features.add(feature)

    for candidate in composables:
        role = _classify_composable(candidate, route_destinations)
        tree = _compose_ui_tree(candidate, role, route_destinations.get(candidate.name))
        compose_trees.append(tree)
        screens.append(
            Screen(
                name=candidate.name,
                type=_infer_screen_type(candidate.name, candidate.body or candidate.file_text),
                role=role,
                source_files=[candidate.rel],
                route=route_destinations.get(candidate.name),
                ui_components=_infer_compose_components(candidate.body or candidate.file_text),
                compose_ui_tree=tree.root.children,
                data_dependencies=_infer_data_dependencies(candidate.file_text),
            )
        )

    for detected_screen in repo_inventory.get("detected_screens", []):
        screens.append(_screen_from_inventory(detected_screen))
        if detected_screen.get("route"):
            navigation.append(detected_screen["route"])

    dependencies = _parse_gradle_dependencies(gradle_files, repo_path)
    permissions = _parse_manifest_permissions(repo_path)
    platform_features.update(_features_from_permissions(permissions))
    platform_features.update(_features_from_dependencies(dependencies))
    if repo_inventory.get("detected_firebase_usage", {}).get("detected"):
        platform_features.add("firebase")
        if "firebase-auth" in _dependency_blob(dependencies) or any("auth" in item.lower() for item in repo_inventory.get("detected_firebase_usage", {}).get("evidence", [])):
            auth.add("Firebase Auth")
    if repo_inventory.get("detected_room_usage", {}).get("detected"):
        storage.add("Room")
    if repo_inventory.get("detected_glide_image_loading_usage", {}).get("detected"):
        platform_features.add("image_loading")
    endpoints.extend(detect_literal_endpoints(kotlin_java, repo_path))
    platform_risks = _risk_items(dependencies, permissions, platform_features)

    return AppIR(
        app_name=repo_path.name,
        detected_source_type=DetectedSourceType.android,
        source_grounded_translation=True,
        source_frameworks=sorted(frameworks),
        screens=_dedupe_screens(screens),
        compose_ui_tree=_dedupe_compose_trees(compose_trees),
        navigation=sorted(set(navigation)),
        models=_dedupe_models(models),
        api_endpoints=_dedupe_endpoints(endpoints),
        dependencies=dependencies,
        view_models=sorted(view_models),
        repositories=sorted(repositories),
        use_cases=sorted(use_cases),
        database_entities=sorted(database_entities),
        state_management=["Android ViewModel"] if view_models else [],
        business_rules=sorted(business_logic_items),
        business_logic_items=sorted(business_logic_items),
        permissions=permissions,
        assets=_detect_assets(repo_path),
        platform_features=sorted(platform_features),
        platform_risks=platform_risks,
        storage=sorted(storage),
        auth=sorted(auth),
        kmp_candidates=_kmp_candidates(models, endpoints, repositories, use_cases, business_logic_items),
        risk_items=platform_risks,
    )


def _screen_from_inventory(item: dict) -> Screen:
    name = item.get("swiftui_view_name") or item.get("android_name") or "AppOverviewView"
    source_files = sorted(set((item.get("source_files") or []) + (item.get("layout_files") or [])))
    return Screen(
        name=name,
        type=_infer_inventory_screen_type(name, " ".join(item.get("evidence") or [])),
        role=ScreenRole.screen,
        source_files=source_files,
        route=item.get("route"),
        ui_components=_components_for_inventory_screen(name, item),
        data_dependencies=[],
    )


def _extract_composables(text: str, rel: str) -> list[_ComposableCandidate]:
    candidates: list[_ComposableCandidate] = []
    for annotation in re.finditer(r"@Composable\b", text):
        lookahead = text[annotation.end() : annotation.end() + 600]
        match = re.search(
            r"(?:\s*@[A-Za-z0-9_.]+(?:\([^)]*\))?)*\s*"
            r"(?:(?:private|public|internal|protected)\s+)?fun\s+([A-Z][A-Za-z0-9_]*)\s*\(",
            lookahead,
            re.DOTALL,
        )
        if not match:
            continue
        name = match.group(1)
        name_start = annotation.end() + match.start(1)
        open_paren = text.find("(", name_start)
        close_paren = _find_matching(text, open_paren, "(", ")")
        if close_paren is None:
            continue
        open_brace = text.find("{", close_paren)
        next_composable = text.find("@Composable", annotation.end())
        if open_brace == -1 or (next_composable != -1 and open_brace > next_composable):
            body = ""
        else:
            close_brace = _find_matching(text, open_brace, "{", "}")
            body = text[open_brace + 1 : close_brace] if close_brace else text[open_brace + 1 :]
        candidates.append(_ComposableCandidate(name=name, rel=rel, file_text=text, body=body))
    return _dedupe_composable_candidates(candidates)


def _dedupe_composable_candidates(candidates: list[_ComposableCandidate]) -> list[_ComposableCandidate]:
    seen: set[str] = set()
    output: list[_ComposableCandidate] = []
    for candidate in candidates:
        key = f"{candidate.rel}:{candidate.name}"
        if key not in seen:
            seen.add(key)
            output.append(candidate)
    return output


def _extract_route_constants(source_files: list[tuple[Path, str, str]]) -> dict[str, str]:
    constants: dict[str, str] = {}
    for _, _, text in source_files:
        for match in re.finditer(r"\bobject\s+([A-Z][A-Za-z0-9_]*)[^{]*\{", text):
            object_name = match.group(1)
            open_brace = text.find("{", match.start())
            close_brace = _find_matching(text, open_brace, "{", "}")
            if close_brace is None:
                continue
            body = text[open_brace + 1 : close_brace]
            local_values: dict[str, str] = {}
            raw_values: dict[str, str] = {}
            for value_match in re.finditer(r"(?:override\s+)?(?:const\s+)?val\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\"([^\"]+)\"", body):
                local_values[value_match.group(1)] = value_match.group(2)
                raw_values[value_match.group(1)] = value_match.group(2)
            for name, raw_value in raw_values.items():
                resolved = _resolve_kotlin_string_template(raw_value, local_values)
                local_values[name] = resolved
                constants[f"{object_name}.{name}"] = resolved
    return constants


def _extract_route_destinations(
    source_files: list[tuple[Path, str, str]],
    route_constants: dict[str, str],
    composable_names: set[str],
) -> tuple[dict[str, str], list[str]]:
    destinations: dict[str, str] = {}
    navigation: list[str] = []
    for _, _, text in source_files:
        for route in re.findall(r"NavHost\s*\([^)]*startDestination\s*=\s*\"([^\"]+)\"", text, re.DOTALL):
            navigation.append(route)
        for first, second in NAV_RE.findall(text):
            route = first or second
            if route:
                navigation.append(route)
        for match in re.finditer(r"\bcomposable\s*\(", text):
            open_paren = text.find("(", match.start())
            close_paren = _find_matching(text, open_paren, "(", ")")
            if close_paren is None:
                continue
            args = text[open_paren + 1 : close_paren]
            route = _resolve_route_arg(args, route_constants)
            if route:
                navigation.append(route)
            open_brace = _next_non_space_index(text, close_paren + 1)
            if open_brace is None or open_brace >= len(text) or text[open_brace] != "{":
                continue
            close_brace = _find_matching(text, open_brace, "{", "}")
            body = text[open_brace + 1 : close_brace] if close_brace else text[open_brace + 1 :]
            for called_name in re.findall(r"\b([A-Z][A-Za-z0-9_]*)\s*\(", body):
                if called_name in composable_names:
                    destinations.setdefault(called_name, route or called_name)
    return destinations, sorted(set(navigation))


def _resolve_route_arg(args: str, route_constants: dict[str, str]) -> str | None:
    literal = re.search(r"(?:^|route\s*=\s*)\"([^\"]+)\"", args.strip())
    if literal:
        return literal.group(1)
    reference = re.search(r"(?:^|route\s*=\s*)([A-Z][A-Za-z0-9_]*\.(?:routeWithArgs|route))", args.strip())
    if reference:
        return route_constants.get(reference.group(1), reference.group(1))
    return None


def _resolve_kotlin_string_template(value: str, local_values: dict[str, str]) -> str:
    resolved = value
    for name, replacement in local_values.items():
        resolved = resolved.replace(f"${name}", replacement)
        resolved = resolved.replace(f"${{{name}}}", replacement)
        resolved = resolved.replace(f"{{$" + name + "}", "{" + replacement + "}")
    return resolved


def _extract_data_models(text: str, rel: str) -> list[DataModel]:
    models: list[DataModel] = []
    for match in DATA_CLASS_NAME_RE.finditer(text):
        name = match.group(1)
        open_paren = text.find("(", match.start())
        close_paren = _find_matching(text, open_paren, "(", ")")
        if close_paren is None:
            continue
        constructor = text[open_paren + 1 : close_paren]
        typed_fields = _parse_constructor_fields(constructor)
        fields = [field.name for field in typed_fields]
        models.append(DataModel(name=name, fields=fields, typed_fields=typed_fields, source_files=[rel]))
    return models


def _parse_constructor_fields(constructor: str) -> list[DataField]:
    fields: list[DataField] = []
    seen: set[str] = set()
    for raw_part in _split_top_level(constructor, ","):
        part = _strip_kotlin_annotations(raw_part.strip())
        match = re.search(
            r"(?:(?:private|public|internal|protected)\s+)?(?:val|var)\s+"
            r"([A-Za-z_][A-Za-z0-9_]*)\s*:\s*([^=,\n]+?)(?:\s*=\s*(.+))?$",
            part,
            re.DOTALL,
        )
        if not match:
            continue
        name = match.group(1)
        if name in seen:
            continue
        kotlin_type = match.group(2).strip()
        default_value = match.group(3).strip() if match.group(3) else None
        nullable = kotlin_type.endswith("?")
        swift_type = _swift_type(kotlin_type)
        fields.append(
            DataField(
                name=name,
                kotlin_type=kotlin_type,
                swift_type=swift_type,
                nullable=nullable,
                default_value=default_value,
            )
        )
        seen.add(name)
    return fields


def _strip_kotlin_annotations(value: str) -> str:
    stripped = value.strip()
    while stripped.startswith("@"):
        paren_index = stripped.find("(")
        first_space = stripped.find(" ")
        first_newline = stripped.find("\n")
        whitespace_positions = [item for item in [first_space, first_newline] if item != -1]
        first_whitespace = min(whitespace_positions) if whitespace_positions else -1
        if paren_index != -1 and (first_whitespace == -1 or paren_index < first_whitespace):
            close = _find_matching(stripped, paren_index, "(", ")")
            if close is None:
                return stripped
            stripped = stripped[close + 1 :].strip()
        elif first_whitespace != -1:
            stripped = stripped[first_whitespace + 1 :].strip()
        else:
            return ""
    return stripped


def _swift_type(kotlin_type: str) -> str:
    normalized = kotlin_type.strip().rstrip("?")
    primitive = {
        "Int": "Int",
        "Long": "Int64",
        "Short": "Int",
        "Double": "Double",
        "Float": "Double",
        "String": "String",
        "Boolean": "Bool",
        "Bool": "Bool",
        "Date": "Date",
        "java.util.Date": "Date",
        "Exception": "String",
        "Throwable": "String",
    }
    if normalized in primitive:
        return primitive[normalized]
    list_match = re.match(r"(?:List|MutableList|Set|ArrayList|MutableSet)<(.+)>", normalized)
    if list_match:
        return f"[{_swift_type(list_match.group(1).strip())}]"
    map_match = re.match(r"(?:Map|MutableMap|HashMap)<([^,>]+),\s*(.+)>", normalized)
    if map_match:
        return f"[{_swift_type(map_match.group(1).strip())}: {_swift_type(map_match.group(2).strip())}]"
    if re.fullmatch(r"[A-Z][A-Za-z0-9_]*", normalized):
        return normalized
    return "String"


def _classify_composable(candidate: _ComposableCandidate, route_destinations: dict[str, str]) -> ScreenRole:
    name = candidate.name
    lowered_name = name.lower()
    rel = candidate.rel.lower()
    body = candidate.body
    if name.endswith("Preview") or "Preview" in name:
        return ScreenRole.preview
    if "theme" in lowered_name or "/theme/" in rel:
        return ScreenRole.theme
    if name in route_destinations:
        return ScreenRole.screen
    if "NavHost" in name or "NavGraph" in name or "NavHost(" in body:
        return ScreenRole.navigation
    if name.endswith("Screen"):
        return ScreenRole.screen
    if any(marker in name for marker in ["TopAppBar", "InputForm"]) or name.endswith(("Body", "ItemRow", "Item", "List", "Row")):
        return ScreenRole.component
    return ScreenRole.component


def _compose_ui_tree(candidate: _ComposableCandidate, role: ScreenRole, route: str | None) -> ComposeUITree:
    body = candidate.body or ""
    nodes = _extract_compose_nodes(body, candidate.name, route)
    state_reads = _extract_state_reads(body)
    actions = _extract_actions(body)
    root = ComposeUINode(
        type="Composable",
        label=candidate.name,
        source_function=candidate.name,
        route=route,
        evidence=[f"{candidate.rel}:{candidate.name}"],
        children=nodes,
    )
    return ComposeUITree(
        screen_name=candidate.name,
        source_file=candidate.rel,
        function_name=candidate.name,
        role=role.value,
        route=route,
        state_reads=state_reads,
        actions=actions,
        root=root,
    )


def _extract_compose_nodes(body: str, function_name: str, route: str | None) -> list[ComposeUINode]:
    compose_calls = [
        "Scaffold",
        "Column",
        "Row",
        "Box",
        "LazyColumn",
        "TopAppBar",
        "Button",
        "OutlinedButton",
        "FloatingActionButton",
        "Text",
        "OutlinedTextField",
        "TextField",
        "Card",
        "Icon",
        "Image",
        "NavigationBar",
        "NavHost",
        "composable",
        "remember",
        "collectAsState",
    ]
    pattern = re.compile(r"\b(" + "|".join(re.escape(call) for call in compose_calls) + r")\s*(?:<[^>]+>)?\s*([({])")
    nodes: list[ComposeUINode] = []
    for match in pattern.finditer(body):
        call = match.group(1)
        opener = match.group(2)
        open_index = match.start(2)
        if opener == "(":
            close_index = _find_matching(body, open_index, "(", ")")
            args = body[open_index + 1 : close_index] if close_index is not None else body[open_index + 1 : open_index + 240]
        else:
            args = ""
        label = _compose_label(call, args)
        action = _compose_action(call, args)
        state_binding = _compose_state_binding(call, args)
        node_route = _compose_route(args) if call == "composable" else route if call == "NavHost" else None
        nodes.append(
            ComposeUINode(
                type=call,
                label=label,
                source_function=function_name,
                action=action,
                state_binding=state_binding,
                route=node_route,
                evidence=[f"{function_name}.{call}"],
            )
        )
    return nodes


def _compose_label(call: str, args: str) -> str | None:
    if call == "Text":
        return _first_string_arg(args) or _named_arg(args, "text")
    if call in {"TextField", "OutlinedTextField"}:
        label_match = re.search(r"label\s*=\s*\{\s*Text\s*\(\s*\"([^\"]+)\"", args, re.DOTALL)
        return label_match.group(1) if label_match else _named_arg(args, "label")
    if call in {"Button", "OutlinedButton", "FloatingActionButton"}:
        content_match = re.search(r"Text\s*\(\s*\"([^\"]+)\"", args, re.DOTALL)
        return content_match.group(1) if content_match else None
    if call == "Icon":
        return _named_arg(args, "contentDescription")
    return None


def _first_string_arg(args: str) -> str | None:
    match = re.search(r"^\s*\"([^\"]+)\"", args.strip(), re.DOTALL)
    return match.group(1) if match else None


def _named_arg(args: str, name: str) -> str | None:
    string_match = re.search(rf"\b{name}\s*=\s*\"([^\"]+)\"", args, re.DOTALL)
    if string_match:
        return string_match.group(1)
    resource_match = re.search(rf"\b{name}\s*=\s*stringResource\s*\(([^)]+)\)", args, re.DOTALL)
    if resource_match:
        return f"stringResource({resource_match.group(1).strip()})"
    expression_match = re.search(rf"\b{name}\s*=\s*([^,\n)]+)", args, re.DOTALL)
    return expression_match.group(1).strip() if expression_match else None


def _compose_action(call: str, args: str) -> str | None:
    if call not in {"Button", "OutlinedButton", "FloatingActionButton"}:
        return None
    lambda_match = re.search(r"onClick\s*=\s*\{\s*([^}\n]+)", args, re.DOTALL)
    if lambda_match:
        return lambda_match.group(1).strip()
    reference_match = re.search(r"onClick\s*=\s*([A-Za-z_:][A-Za-z0-9_:]*)", args)
    return reference_match.group(1).strip() if reference_match else "stub:onClick"


def _compose_state_binding(call: str, args: str) -> str | None:
    if call in {"TextField", "OutlinedTextField"}:
        return _named_arg(args, "value")
    if call == "collectAsState":
        return "collectAsState"
    if call == "remember":
        return "remember"
    return None


def _compose_route(args: str) -> str | None:
    return _resolve_route_arg(args, {}) or _named_arg(args, "route")


def _extract_state_reads(body: str) -> list[str]:
    reads = set(re.findall(r"\b([A-Za-z_][A-Za-z0-9_.]*(?:UiState|uiState|State|state))\b", body))
    if "collectAsState" in body:
        reads.add("collectAsState")
    if "remember" in body:
        reads.add("remember")
    return sorted(reads)


def _extract_actions(body: str) -> list[str]:
    actions = set()
    for match in re.finditer(r"\b(on[A-Z][A-Za-z0-9_]*|navigate[A-Za-z0-9_]*|save[A-Za-z0-9_]*|update[A-Za-z0-9_]*|delete[A-Za-z0-9_]*|reduce[A-Za-z0-9_]*)\b", body):
        actions.add(match.group(1))
    return sorted(actions)


def _find_matching(text: str, open_index: int, open_char: str, close_char: str) -> int | None:
    if open_index < 0 or open_index >= len(text) or text[open_index] != open_char:
        return None
    depth = 0
    in_string: str | None = None
    escaped = False
    for index in range(open_index, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == in_string:
                in_string = None
            continue
        if char in {'"', "'"}:
            in_string = char
            continue
        if char == open_char:
            depth += 1
        elif char == close_char:
            depth -= 1
            if depth == 0:
                return index
    return None


def _split_top_level(value: str, separator: str) -> list[str]:
    parts: list[str] = []
    start = 0
    paren = bracket = brace = angle = 0
    in_string: str | None = None
    escaped = False
    for index, char in enumerate(value):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == in_string:
                in_string = None
            continue
        if char in {'"', "'"}:
            in_string = char
            continue
        if char == "(":
            paren += 1
        elif char == ")":
            paren = max(0, paren - 1)
        elif char == "[":
            bracket += 1
        elif char == "]":
            bracket = max(0, bracket - 1)
        elif char == "{":
            brace += 1
        elif char == "}":
            brace = max(0, brace - 1)
        elif char == "<":
            angle += 1
        elif char == ">":
            angle = max(0, angle - 1)
        elif char == separator and paren == bracket == brace == angle == 0:
            parts.append(value[start:index])
            start = index + 1
    parts.append(value[start:])
    return parts


def _next_non_space_index(text: str, start: int) -> int | None:
    for index in range(start, len(text)):
        if not text[index].isspace():
            return index
    return None


def _infer_screen_type(name: str, text: str) -> ScreenType:
    haystack = f"{name} {text[:800]}".lower()
    for keyword, screen_type in {
        "login": ScreenType.login,
        "onboarding": ScreenType.onboarding,
        "dashboard": ScreenType.dashboard,
        "home": ScreenType.list,
        "entry": ScreenType.form,
        "edit": ScreenType.form,
        "list": ScreenType.list,
        "detail": ScreenType.detail,
        "form": ScreenType.form,
        "profile": ScreenType.profile,
        "setting": ScreenType.settings,
    }.items():
        if keyword in haystack:
            return screen_type
    if "lazycolumn" in text.lower():
        return ScreenType.list
    if "textfield" in text.lower() or "outlinedtextfield" in text.lower():
        return ScreenType.form
    return ScreenType.unknown


def _infer_inventory_screen_type(name: str, evidence: str) -> ScreenType:
    haystack = f"{name} {evidence}".lower()
    if any(marker in haystack for marker in ["login", "signup", "otp", "verification"]):
        return ScreenType.login
    if any(marker in haystack for marker in ["profile", "signout", "sign out", "account"]):
        return ScreenType.profile
    if any(marker in haystack for marker in ["detail", "productdetail", "orderdetail"]):
        return ScreenType.detail
    if any(marker in haystack for marker in ["add", "edit", "addressselection", "payment"]):
        return ScreenType.form
    if any(marker in haystack for marker in ["home", "cart", "orders", "seller", "customer"]):
        return ScreenType.list
    if any(marker in haystack for marker in ["splash", "launch"]):
        return ScreenType.onboarding
    return ScreenType.unknown


def _components_for_inventory_screen(name: str, item: dict) -> list[UIComponent]:
    lowered = f"{name} {' '.join(item.get('layout_files') or [])}".lower()
    components: list[UIComponent] = []
    if any(marker in lowered for marker in ["home", "orders", "cart", "seller", "customer"]):
        components.append(UIComponent(type=UIComponentType.list, confidence=0.64))
    if any(marker in lowered for marker in ["login", "signup", "add", "edit", "address", "payment", "profile"]):
        components.append(UIComponent(type=UIComponentType.form, confidence=0.62))
    if "product" in lowered:
        components.append(UIComponent(type=UIComponentType.image, confidence=0.58))
    if any(marker in lowered for marker in ["cart", "payment", "order", "login", "signup"]):
        components.append(UIComponent(type=UIComponentType.button, confidence=0.55))
    return components or [UIComponent(type=UIComponentType.text, confidence=0.45)]


def _dependency_blob(dependencies: list[Dependency]) -> str:
    return " ".join(f"{dependency.name}:{dependency.version or ''}" for dependency in dependencies).lower()


def _infer_route(name: str, text: str) -> str | None:
    match = re.search(rf"{name}Route\s*=\s*\"([^\"]+)\"", text)
    return match.group(1) if match else None


def _infer_compose_components(text: str) -> list[UIComponent]:
    mapping = {
        "Text(": UIComponentType.text,
        "Button(": UIComponentType.button,
        "OutlinedTextField(": UIComponentType.textfield,
        "TextField(": UIComponentType.textfield,
        "Image(": UIComponentType.image,
        "LazyColumn(": UIComponentType.list,
        "Card(": UIComponentType.card,
        "NavigationBar(": UIComponentType.tabbar,
        "Scaffold(": UIComponentType.navbar,
    }
    return [
        UIComponent(type=component_type, confidence=0.72, label=None)
        for marker, component_type in mapping.items()
        if marker in text
    ]


def _infer_data_dependencies(text: str) -> list[str]:
    return sorted(set(re.findall(r"\b([A-Z][A-Za-z0-9]*(?:Repository|ViewModel|UseCase|Service))\b", text)))


def _parse_gradle_dependencies(paths: list[Path], root: Path) -> list[Dependency]:
    deps: list[Dependency] = []
    for path in paths:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for value in GRADLE_DEP_RE.findall(text):
            parts = value.split(":")
            deps.append(
                Dependency(
                    name=":".join(parts[:2]) if len(parts) >= 2 else value,
                    version=parts[2] if len(parts) >= 3 else None,
                    source_file=str(path.relative_to(root)).replace("\\", "/"),
                )
            )
    return deps


def _parse_manifest_permissions(root: Path) -> list[str]:
    permissions: set[str] = set()
    for path in root.rglob("AndroidManifest.xml"):
        try:
            tree = ET.parse(path)
        except ET.ParseError:
            continue
        for element in tree.iter():
            if element.tag.endswith("uses-permission"):
                for key, value in element.attrib.items():
                    if key.endswith("name"):
                        permissions.add(value.split(".")[-1])
    return sorted(permissions)


def _features_from_permissions(permissions: list[str]) -> set[str]:
    features = set()
    for permission in permissions:
        lowered = permission.lower()
        if "camera" in lowered:
            features.add("camera")
        if "location" in lowered:
            features.add("maps_or_location")
    return features


def _features_from_dependencies(dependencies: list[Dependency]) -> set[str]:
    features = set()
    dep_names = " ".join(dep.name.lower() for dep in dependencies)
    for marker, feature in {
        "firebase": "firebase",
        "firebase-auth": "firebase_auth",
        "play-services-maps": "maps",
        "maps": "maps",
        "camera": "camera",
        "firebase-messaging": "push_notifications",
        "work-runtime": "background_services",
    }.items():
        if marker in dep_names:
            features.add(feature)
    return features


def _business_logic_items(text: str, rel: str) -> set[str]:
    items = {
        f"{name}() in {rel}"
        for name in BUSINESS_FUNC_RE.findall(text)
        if any(marker in name.lower() for marker in BUSINESS_ACTION_MARKERS)
    }
    for match in re.finditer(r"\b(require|check)\s*\(([^)\n]{1,120})\)", text):
        items.add(f"{match.group(1)} rule in {rel}: {match.group(2).strip()}")
    for match in re.finditer(r"\bif\s*\(([^)\n]*(?:eligible|discount|amount|score|total|valid)[^)\n]*)\)", text, re.IGNORECASE):
        items.add(f"conditional rule in {rel}: {match.group(1).strip()}")
    return items


def _detect_assets(root: Path) -> list[str]:
    asset_dirs = ["res/drawable", "res/mipmap", "assets"]
    return sorted(
        str(path.relative_to(root)).replace("\\", "/")
        for path in root.rglob("*")
        if path.is_file() and any(part in str(path).replace("\\", "/") for part in asset_dirs)
    )


def _kmp_candidates(
    models: list[DataModel],
    endpoints: list[ApiEndpoint],
    repositories: set[str] | None = None,
    use_cases: set[str] | None = None,
    business_logic_items: set[str] | None = None,
) -> list[str]:
    candidates = [f"model:{model.name}" for model in models]
    if endpoints:
        candidates.append("network:api-client")
    for repository in sorted(repositories or []):
        candidates.append(f"repository:{repository}")
    for use_case in sorted(use_cases or []):
        candidates.append(f"usecase:{use_case}")
    if business_logic_items:
        candidates.append("business:validation-and-rules")
    return candidates


def _risk_items(dependencies: list[Dependency], permissions: list[str], platform_features: set[str]) -> list[str]:
    risks = []
    dep_names = " ".join(dep.name.lower() for dep in dependencies)
    for marker in ["firebase", "maps", "billing", "camera"]:
        if marker in dep_names:
            risks.append(f"Dependency requires manual migration review: {marker}")
    for feature in sorted(platform_features):
        risks.append(f"Platform-specific feature needs native review: {feature}")
    if permissions:
        risks.append("Android permissions must be mapped to iOS entitlements/privacy strings.")
    return risks


def _dedupe_screens(screens: list[Screen]) -> list[Screen]:
    by_name: dict[str, Screen] = {}
    output: list[Screen] = []
    for screen in screens:
        existing = by_name.get(screen.name)
        if not existing:
            by_name[screen.name] = screen
            output.append(screen)
            continue
        existing.source_files = sorted(set(existing.source_files + screen.source_files))
        existing.data_dependencies = sorted(set(existing.data_dependencies + screen.data_dependencies))
        if not existing.route and screen.route:
            existing.route = screen.route
        if _role_rank(screen.role) < _role_rank(existing.role):
            existing.role = screen.role
            existing.type = screen.type
            existing.ui_components = screen.ui_components
    return output


def _dedupe_models(models: list[DataModel]) -> list[DataModel]:
    by_name: dict[str, DataModel] = {}
    output: list[DataModel] = []
    for model in models:
        existing = by_name.get(model.name)
        if not existing:
            model.fields = _dedupe_field_names(model.fields)
            model.typed_fields = _dedupe_typed_fields(model.typed_fields)
            by_name[model.name] = model
            output.append(model)
            continue
        existing.source_files = sorted(set(existing.source_files + model.source_files))
        existing.typed_fields = _dedupe_typed_fields(existing.typed_fields + model.typed_fields)
        existing.fields = _dedupe_field_names(existing.fields + model.fields + [field.name for field in existing.typed_fields])
    return output


def _dedupe_compose_trees(trees: list[ComposeUITree]) -> list[ComposeUITree]:
    seen: set[tuple[str, str]] = set()
    output: list[ComposeUITree] = []
    for tree in trees:
        key = (tree.source_file, tree.function_name)
        if key not in seen:
            seen.add(key)
            output.append(tree)
    return output


def _dedupe_endpoints(endpoints: list[ApiEndpoint]) -> list[ApiEndpoint]:
    known_paths = {_normalized_endpoint_path(endpoint.path) for endpoint in endpoints if endpoint.method != "UNKNOWN"}
    seen: set[tuple[str, str]] = set()
    output: list[ApiEndpoint] = []
    for endpoint in endpoints:
        if endpoint.method == "UNKNOWN" and _normalized_endpoint_path(endpoint.path) in known_paths:
            continue
        key = (endpoint.method, endpoint.path)
        if key not in seen:
            seen.add(key)
            output.append(endpoint)
    return output


def _normalized_endpoint_path(path: str) -> str:
    return "/" + path.strip("/")


def _role_rank(role: ScreenRole) -> int:
    order = {
        ScreenRole.screen: 0,
        ScreenRole.navigation: 1,
        ScreenRole.component: 2,
        ScreenRole.theme: 3,
        ScreenRole.preview: 4,
    }
    return order.get(role, 9)


def _dedupe_field_names(fields: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for field in fields:
        if field not in seen:
            seen.add(field)
            output.append(field)
    return output


def _dedupe_typed_fields(fields: list[DataField]) -> list[DataField]:
    seen: set[str] = set()
    output: list[DataField] = []
    for field in fields:
        if field.name not in seen:
            seen.add(field.name)
            output.append(field)
    return output
