from pathlib import Path

from app.analyzers.android_analyzer import analyze_android_repo
from app.generators.swiftui_generator import generate_swiftui_app
from app.schemas.app_ir import ScreenRole


def _write(root: Path, rel: str, content: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _generate(root: Path, generated: Path) -> Path:
    app_ir = analyze_android_repo(root)
    generate_swiftui_app(app_ir, generated)
    return generated / "swiftui_app"


def test_generic_crud_list_detail_app_translates_source_patterns(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _write(
        source,
        "app/src/main/java/com/example/catalog/data/Product.kt",
        """
        package com.example.catalog.data
        import androidx.room.Entity
        import androidx.room.PrimaryKey

        @Entity(tableName = "products")
        data class Product(
            @PrimaryKey(autoGenerate = true)
            val id: Long = 0,
            val title: String,
            val price: Double,
            val inStock: Int
        )
        """,
    )
    _write(
        source,
        "app/src/main/java/com/example/catalog/data/ProductRepository.kt",
        """
        package com.example.catalog.data

        class ProductRepository {
            fun insertProduct(product: Product) = Unit
            fun updateProduct(product: Product) = Unit
            fun deleteProduct(product: Product) = Unit
            fun decreaseStock(product: Product) = Unit
        }
        """,
    )
    _write(
        source,
        "app/src/main/java/com/example/catalog/ui/ProductScreens.kt",
        """
        package com.example.catalog.ui

        @Composable fun ProductNavHost() {
            NavHost(navController, startDestination = "products") {
                composable("products") { ProductListScreen() }
                composable("products/new") { ProductEntryScreen() }
                composable("products/{id}") { ProductDetailScreen() }
                composable("products/{id}/edit") { ProductEditScreen() }
            }
        }

        @Composable fun ProductListScreen() {
            LazyColumn { ProductRow() }
        }

        @Composable fun ProductDetailScreen() {
            Column {
                Text("Product Details")
                Button(onClick = { decreaseStock() }) { Text("Sell") }
                Button(onClick = { deleteProduct() }) { Text("Delete") }
            }
        }

        @Composable fun ProductEntryScreen() { ProductForm() }
        @Composable fun ProductEditScreen() { ProductForm() }

        @Composable fun ProductForm() {
            Column {
                OutlinedTextField(value = "", onValueChange = {}, label = { Text("Title") })
                OutlinedTextField(value = "", onValueChange = {}, label = { Text("Price") })
                OutlinedTextField(value = "", onValueChange = {}, label = { Text("In Stock") })
            }
        }

        @Composable fun ProductRow() { Row { Text("Product") } }
        @Preview @Composable fun ProductScreenPreview() { ProductListScreen() }
        """,
    )

    app_ir = analyze_android_repo(source)
    roles = {screen.name: screen.role for screen in app_ir.screens}
    assert roles["ProductListScreen"] == ScreenRole.screen
    assert roles["ProductDetailScreen"] == ScreenRole.screen
    assert roles["ProductEntryScreen"] == ScreenRole.screen
    assert roles["ProductEditScreen"] == ScreenRole.screen
    assert roles["ProductForm"] == ScreenRole.component
    assert roles["ProductRow"] == ScreenRole.component
    assert roles["ProductScreenPreview"] == ScreenRole.preview
    assert any(tree.function_name == "ProductListScreen" and tree.root.children[0].type == "LazyColumn" for tree in app_ir.compose_ui_tree)
    assert any("deleteProduct" in item for item in app_ir.business_logic_items)

    root = tmp_path / "generated" / "swiftui_app"
    generate_swiftui_app(app_ir, tmp_path / "generated")

    product_model = (root / "Models" / "Product.swift").read_text(encoding="utf-8")
    assert "struct Product: Identifiable, Codable" in product_model
    assert "var id: Int64 = 0" in product_model
    assert product_model.count("var id") == 1
    assert "var title: String" in product_model
    assert "var price: Double" in product_model
    assert "var inStock: Int" in product_model

    list_screen = (root / "Screens" / "ProductListScreen.swift").read_text(encoding="utf-8")
    assert list_screen.startswith("// Generated from:")
    assert "List" in list_screen
    assert "NavigationLink" in list_screen
    assert "ProductEntryScreen()" in list_screen

    detail_screen = (root / "Screens" / "ProductDetailScreen.swift").read_text(encoding="utf-8")
    assert "Button(\"Delete\"" in detail_screen
    assert "Button(\"Decrement\"" in detail_screen

    entry_screen = (root / "Screens" / "ProductEntryScreen.swift").read_text(encoding="utf-8")
    assert "Form" in entry_screen
    assert "TextField(\"Title\"" in entry_screen
    assert "TextField(\"Price\"" in entry_screen
    assert "TextField(\"In Stock\"" in entry_screen


def test_generic_login_settings_and_api_are_source_grounded(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _write(
        source,
        "app/src/main/java/com/example/account/ui/AppScreens.kt",
        """
        package com.example.account.ui

        @Composable fun AccountNavHost() {
            NavHost(navController, startDestination = "login") {
                composable("login") { LoginScreen() }
                composable("settings") { SettingsScreen() }
            }
        }

        @Composable fun LoginScreen() {
            Column {
                OutlinedTextField(value = "", onValueChange = {}, label = { Text("Email") })
                OutlinedTextField(value = "", onValueChange = {}, label = { Text("Password") })
                Button(onClick = { submitLogin() }) { Text("Sign In") }
            }
        }

        @Composable fun SettingsScreen() {
            Column {
                Text("Notifications")
                Text("Sync over Wi-Fi")
            }
        }
        """,
    )
    _write(
        source,
        "app/src/main/java/com/example/account/network/AccountApi.kt",
        """
        package com.example.account.network

        interface AccountApi {
            @GET("users")
            suspend fun users(): List<UserDto>

            @POST("login")
            suspend fun login(): UserDto
        }
        """,
    )
    _write(
        source,
        "app/src/main/java/com/example/account/model/UserDto.kt",
        """
        package com.example.account.model

        data class UserDto(
            val id: Int,
            val email: String,
            val displayName: String
        )
        """,
    )

    root = _generate(source, tmp_path / "generated")

    login_screen = (root / "Screens" / "LoginScreen.swift").read_text(encoding="utf-8")
    assert login_screen.startswith("// Generated from:")
    assert "TextField(\"Email\"" in login_screen
    assert "SecureField(\"Password\"" in login_screen
    assert "Generated screen scaffold" not in login_screen

    settings_screen = (root / "Screens" / "SettingsScreen.swift").read_text(encoding="utf-8")
    assert "Form" in settings_screen
    assert "Notifications" in settings_screen
    assert "Sync over Wi-Fi" in settings_screen

    api_service = (root / "Services" / "APIService.swift").read_text(encoding="utf-8")
    assert api_service.startswith("// Generated from:")
    assert "GET users" in api_service
    assert "POST login" in api_service
    assert "example.invalid" not in api_service
    assert "return Data()" not in api_service
    assert "func getUsers()" in api_service
    assert "func postLogin()" in api_service


def test_swiftui_generator_has_no_sample_repo_specific_logic() -> None:
    generator = Path(__file__).resolve().parents[1] / "app" / "generators" / "swiftui_generator.py"
    content = generator.read_text(encoding="utf-8").lower()

    forbidden = ["inventory", "itementry", "itemdetails", "itemedit", "itemform"]

    for token in forbidden:
        assert token not in content
