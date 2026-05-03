from pathlib import Path

from app.core.paths import ensure_dir
from app.schemas.app_ir import AppIR, Screen, ScreenRole, ScreenType
from app.schemas.reports import GeneratedFile, GeneratedRepoManifest
from app.services.filesystem import write_json, write_text
from app.ui.ui_parity_models import ScreenBlueprint


def generate_kotlin_compose_app(app_ir: AppIR, output_dir: Path, ui_blueprints: list[ScreenBlueprint] | None = None) -> GeneratedRepoManifest:
    root = ensure_dir(output_dir / "kotlin_compose_app")
    package_dir = root / "app" / "src" / "main" / "java" / "com" / "portpilot" / "generated"
    files: list[GeneratedFile] = []
    blueprints = {blueprint.screen_name: blueprint for blueprint in (ui_blueprints or [])}

    _add(files, write_text(root / "settings.gradle.kts", 'pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }\ndependencyResolutionManagement { repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS); repositories { google(); mavenCentral() } }\nrootProject.name = "PortPilotGenerated"\ninclude(":app")\n'), "Gradle settings")
    _add(files, write_text(root / "build.gradle.kts", 'plugins {\n    id("com.android.application") version "8.5.0" apply false\n    id("org.jetbrains.kotlin.android") version "2.0.0" apply false\n}\n'), "Root Gradle build")
    _add(files, write_text(root / "app" / "build.gradle.kts", _app_gradle()), "Android app Gradle build", True)
    _add(files, write_text(root / "app" / "src" / "main" / "AndroidManifest.xml", _manifest()), "Android manifest")
    _add(files, write_text(package_dir / "MainActivity.kt", _main_activity()), "Compose MainActivity")
    _add(files, write_text(package_dir / "AppNav.kt", _nav(app_ir)), "Navigation scaffold", True)
    _add(files, write_text(package_dir / "ui" / "Theme.kt", _theme(ui_blueprints or [])), "Compose theme and design tokens")
    _add(files, write_text(package_dir / "network" / "ApiService.kt", _api_service(app_ir)), "API service stubs", True)
    _add(files, write_text(package_dir / "repositories" / "AppRepository.kt", _repository()), "Repository layer stub", True)

    for model in app_ir.models:
        fields = ",\n".join(f"    val {field}: String? = null" for field in model.fields) or "    val id: String? = null"
        _add(files, write_text(package_dir / "models" / f"{model.name}.kt", f"package com.portpilot.generated.models\n\ndata class {model.name}(\n{fields}\n)\n"), f"Model scaffold for {model.name}", True)

    if not app_ir.models:
        _add(files, write_text(package_dir / "models" / "GeneratedModel.kt", "package com.portpilot.generated.models\n\ndata class GeneratedModel(val id: String? = null)\n"), "Fallback generated model", True)

    screens = _main_screens(app_ir) or [Screen(name="GeneratedScreen", type=ScreenType.unknown)]
    for screen in screens:
        _add(files, write_text(package_dir / "viewmodels" / f"{screen.name}ViewModel.kt", _view_model(screen)), f"ViewModel stub for {screen.name}", True)
        _add(files, write_text(package_dir / "screens" / f"{screen.name}.kt", _screen(screen, blueprints.get(screen.name))), f"Compose screen scaffold for {screen.name}", True)

    manifest = GeneratedRepoManifest(generator="kotlin_compose_generator", target_type="android_kotlin", files=files)
    write_json(root / "generated_repo_manifest.json", manifest)
    return manifest


def _add(files: list[GeneratedFile], path: Path, purpose: str, manual: bool = False) -> None:
    files.append(GeneratedFile(path=str(path), purpose=purpose, manual_review_required=manual))


def _app_gradle() -> str:
    return """plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.portpilot.generated"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.portpilot.generated"
        minSdk = 24
        targetSdk = 35
        versionCode = 1
        versionName = "1.0"
    }

    buildFeatures { compose = true }
}

dependencies {
    implementation("androidx.activity:activity-compose:1.9.0")
    implementation("androidx.compose.material3:material3:1.2.1")
    implementation("androidx.navigation:navigation-compose:2.7.7")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.4")
}
"""


def _manifest() -> str:
    return """<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <application android:theme="@style/AppTheme" android:label="PortPilot Generated">
        <activity android:name=".MainActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
"""


def _main_activity() -> str:
    return """package com.portpilot.generated

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import com.portpilot.generated.ui.PortPilotTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            PortPilotTheme {
                AppNav()
            }
        }
    }
}
"""


def _nav(app_ir: AppIR) -> str:
    screens = _main_screens(app_ir) or [Screen(name="GeneratedScreen", type=ScreenType.unknown)]
    imports = "\n".join(f"import com.portpilot.generated.screens.{screen.name}" for screen in screens)
    routes = "\n".join(f'        composable("{screen.name}") {{ {screen.name}() }}' for screen in screens)
    first = screens[0].name
    return f"""package com.portpilot.generated

import androidx.compose.runtime.Composable
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
{imports}

@Composable
fun AppNav() {{
    val navController = rememberNavController()
    NavHost(navController = navController, startDestination = "{first}") {{
{routes}
    }}
}}
"""


def _main_screens(app_ir: AppIR) -> list[Screen]:
    return [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]


def _screen(screen: Screen, blueprint: ScreenBlueprint | None = None) -> str:
    body = _screen_body(screen)
    evidence = "; ".join(blueprint.source_evidence if blueprint else [f"AppIR screen:{screen.name}"])
    confidence = blueprint.confidence if blueprint else 0.55
    return f"""package com.portpilot.generated.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.portpilot.generated.ui.PortPilotTheme

// Source evidence: {evidence}
// UI parity confidence: {confidence:.2f}
@Composable
fun {screen.name}() {{
{body}
}}

@Preview(showBackground = true)
@Composable
fun {screen.name}Preview() {{
    PortPilotTheme {{
        {screen.name}()
    }}
}}
"""


def _screen_body(screen: Screen) -> str:
    if screen.type == ScreenType.login:
        return """    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        OutlinedTextField(value = email, onValueChange = { email = it }, label = { Text("Email") })
        OutlinedTextField(value = password, onValueChange = { password = it }, label = { Text("Password") })
        Button(onClick = { /* TODO: Wire authentication after source review. */ }) {
            Text("Sign In")
        }
    }"""
    if screen.type in {ScreenType.list, ScreenType.dashboard}:
        return """    LazyColumn(modifier = Modifier.padding(16.dp)) {
        items((1..5).toList()) { index ->
            ListItem(headlineContent = { Text("Item $index") })
            Divider()
        }
    }"""
    if screen.type in {ScreenType.form, ScreenType.profile, ScreenType.settings}:
        return """    var value by remember { mutableStateOf("") }
    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        OutlinedTextField(value = value, onValueChange = { value = it }, label = { Text("Value") })
        Button(onClick = { /* TODO: Preserve validation and persistence rules. */ }) {
            Text("Save")
        }
    }"""
    return """    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Generated screen scaffold")
        Text("Review source UI and replace placeholders where needed.")
    }"""


def _api_service(app_ir: AppIR) -> str:
    methods = []
    for index, endpoint in enumerate(app_ir.api_endpoints or []):
        methods.append(
            f"""    suspend fun request{index + 1}(): Result<String> {{
        // TODO: Implement {endpoint.method} {endpoint.path} with auth, serialization, and error mapping.
        return Result.success("")
    }}"""
        )
    body = "\n\n".join(methods) or "    // TODO: Add API methods after endpoint review."
    return f"""package com.portpilot.generated.network

class ApiService {{
    private val baseUrl = "https://example.invalid"

{body}
}}
"""


def _theme(blueprints: list[ScreenBlueprint]) -> str:
    token = blueprints[0].design_tokens_used if blueprints else None
    primary = (token.primary_color if token else "#0F766E").replace("#", "0xFF")
    background = (token.background_color if token else "#F8FAFC").replace("#", "0xFF")
    return f"""package com.portpilot.generated.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val PortPilotColors = lightColorScheme(
    primary = Color({primary}),
    background = Color({background}),
    surface = Color.White
)

@Composable
fun PortPilotTheme(content: @Composable () -> Unit) {{
    MaterialTheme(colorScheme = PortPilotColors, content = content)
}}
"""


def _repository() -> str:
    return """package com.portpilot.generated.repositories

class AppRepository(private val apiService: com.portpilot.generated.network.ApiService = com.portpilot.generated.network.ApiService()) {
    fun loadMockItems(): List<String> = listOf("Sample Account", "Recent Activity", "Pending Review")
}
"""


def _view_model(screen: Screen) -> str:
    return f"""package com.portpilot.generated.viewmodels

import androidx.lifecycle.ViewModel
import com.portpilot.generated.repositories.AppRepository

class {screen.name}ViewModel(
    private val repository: AppRepository = AppRepository()
) : ViewModel() {{
    val mockItems: List<String> = repository.loadMockItems()

    fun load() {{
        // TODO: Wire {screen.name} state to repository/API once backend config is supplied.
    }}
}}
"""
