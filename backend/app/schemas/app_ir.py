from enum import StrEnum
from typing import Optional

from pydantic import BaseModel, Field


class DetectedSourceType(StrEnum):
    android = "android"
    ios = "ios"
    flutter = "flutter"
    unknown = "unknown"


class ScreenType(StrEnum):
    login = "login"
    onboarding = "onboarding"
    dashboard = "dashboard"
    list = "list"
    detail = "detail"
    form = "form"
    profile = "profile"
    settings = "settings"
    unknown = "unknown"


class ScreenRole(StrEnum):
    screen = "screen"
    component = "component"
    preview = "preview"
    theme = "theme"
    navigation = "navigation"


class UIComponentType(StrEnum):
    text = "text"
    button = "button"
    textfield = "textfield"
    image = "image"
    list = "list"
    card = "card"
    tabbar = "tabbar"
    navbar = "navbar"
    form = "form"
    unknown = "unknown"


class UIComponent(BaseModel):
    type: UIComponentType = UIComponentType.unknown
    label: Optional[str] = None
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    position_hint: Optional[str] = None
    style_hint: Optional[str] = None


class ComposeUINode(BaseModel):
    type: str
    label: Optional[str] = None
    source_function: Optional[str] = None
    action: Optional[str] = None
    state_binding: Optional[str] = None
    route: Optional[str] = None
    evidence: list[str] = Field(default_factory=list)
    children: list["ComposeUINode"] = Field(default_factory=list)


class ComposeUITree(BaseModel):
    screen_name: str
    source_file: str
    function_name: str
    role: str = "component"
    route: Optional[str] = None
    state_reads: list[str] = Field(default_factory=list)
    actions: list[str] = Field(default_factory=list)
    root: ComposeUINode


class Screen(BaseModel):
    name: str
    type: ScreenType = ScreenType.unknown
    role: ScreenRole = ScreenRole.screen
    source_files: list[str] = Field(default_factory=list)
    route: Optional[str] = None
    ui_components: list[UIComponent] = Field(default_factory=list)
    compose_ui_tree: list[ComposeUINode] = Field(default_factory=list)
    data_dependencies: list[str] = Field(default_factory=list)


class DataField(BaseModel):
    name: str
    kotlin_type: Optional[str] = None
    swift_type: Optional[str] = None
    nullable: bool = False
    default_value: Optional[str] = None


class DataModel(BaseModel):
    name: str
    fields: list[str] = Field(default_factory=list)
    typed_fields: list[DataField] = Field(default_factory=list)
    source_files: list[str] = Field(default_factory=list)


class ApiEndpoint(BaseModel):
    method: str
    path: str
    source_file: Optional[str] = None
    client_hint: Optional[str] = None


class Dependency(BaseModel):
    name: str
    version: Optional[str] = None
    source_file: Optional[str] = None


class AppIR(BaseModel):
    app_name: str
    detected_source_type: DetectedSourceType = DetectedSourceType.unknown
    source_grounded_translation: bool = False
    source_frameworks: list[str] = Field(default_factory=list)
    screens: list[Screen] = Field(default_factory=list)
    compose_ui_tree: list[ComposeUITree] = Field(default_factory=list)
    navigation: list[str] = Field(default_factory=list)
    models: list[DataModel] = Field(default_factory=list)
    api_endpoints: list[ApiEndpoint] = Field(default_factory=list)
    business_rules: list[str] = Field(default_factory=list)
    view_models: list[str] = Field(default_factory=list)
    repositories: list[str] = Field(default_factory=list)
    use_cases: list[str] = Field(default_factory=list)
    database_entities: list[str] = Field(default_factory=list)
    state_management: list[str] = Field(default_factory=list)
    business_logic_items: list[str] = Field(default_factory=list)
    platform_risks: list[str] = Field(default_factory=list)
    dependencies: list[Dependency] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    assets: list[str] = Field(default_factory=list)
    platform_features: list[str] = Field(default_factory=list)
    storage: list[str] = Field(default_factory=list)
    auth: list[str] = Field(default_factory=list)
    kmp_candidates: list[str] = Field(default_factory=list)
    risk_items: list[str] = Field(default_factory=list)
