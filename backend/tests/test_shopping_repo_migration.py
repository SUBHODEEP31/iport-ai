from __future__ import annotations

from pathlib import Path

from app.analyzers.android_analyzer import analyze_android_repo
from app.analyzers.android_repo_scanner import scan_android_repo
from app.core.config import Settings
from app.generators.swift_naming import sanitizeSwiftTypeName
from app.generators.repo_aware_reports import write_repo_aware_reports
from app.generators.swiftui_generator import generate_swiftui_app
from app.schemas.app_ir import AppIR, DataModel, DetectedSourceType, Screen, ScreenRole, ScreenType
from app.schemas.build_verification import ToolchainStatus
from app.verifier import build_verifier
from app.verifier.build_verifier import verify_generated_outputs
from app.verifier.swift_safety_scanner import scan_swift_safety


PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000a49444154789c6360000002000153"
    "0d0a2db40000000049454e44ae426082"
)


def test_shopping_repo_pipeline_generates_repo_aware_swiftui(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "shopping-android-app"
    _write_shopping_fixture(source)

    inventory = scan_android_repo(source)

    assert inventory["total_files_scanned"] > 100
    assert any(item["path"].startswith("snapshots/") and item["exists"] for item in inventory["detected_screenshots"])
    assert inventory["detected_screens"]

    app_ir = analyze_android_repo(source)
    required = {
        "SplashView",
        "HomeCustomerView",
        "HomeSellerView",
        "ProductDetailView",
        "CartView",
        "AddressSelectionView",
        "PaymentMethodView",
        "OrderSuccessView",
        "AddProductView",
        "OrdersView",
        "OrderDetailView",
        "LoginView",
        "SignupView",
        "OTPVerificationView",
        "ProfileView",
        "SignOutView",
    }
    assert required <= {screen.name for screen in app_ir.screens}

    output_dir = tmp_path / "output"
    manifest = generate_swiftui_app(app_ir, output_dir / "generated")
    write_repo_aware_reports(output_dir, source, app_ir, [manifest], [])
    swift_root = output_dir / "generated" / "swiftui_app"

    view_files = list((swift_root / "Views").glob("*.swift"))
    assert len(view_files) > 1
    assert not ((swift_root / "Screens").exists() and list((swift_root / "Screens").glob("GeneratedScreen.swift")))
    assert (output_dir / "conversion_mapping.json").exists()
    assert (output_dir / "CONVERSION_MAPPING.md").exists()
    assert (output_dir / "SCREENSHOT_ANALYSIS.md").exists()
    assert (swift_root / "Services" / "MockProductService.swift").exists()
    assert (swift_root / "FirebaseMigrationNotes.md").exists()
    assert not scan_swift_safety(swift_root).has_issues

    monkeypatch.setattr(
        build_verifier,
        "detect_toolchain",
        lambda output_dir: ToolchainStatus(os_name="linux", os_raw="Linux", is_linux=True),
    )
    report = verify_generated_outputs("shopping", output_dir, Settings(ai_mode="off", enable_build_commands=False, enable_xcode_verification=False))

    assert report.artifact_status == "PREVIEW_ONLY"
    assert report.artifact_status != "BUILDABLE"
    assert "Xcode build verification skipped" in report.artifact_status_reason


def test_swift_safety_scanner_catches_java_kotlin_tokens(tmp_path: Path) -> None:
    root = tmp_path / "swift"
    root.mkdir()
    (root / "Bad.swift").write_text(
        "import SwiftUI\nstruct Bad { let values = ArrayList(); let value = null }\n",
        encoding="utf-8",
    )

    report = scan_swift_safety(root)

    assert report.has_issues
    assert {"ArrayList(", "null"} <= set(report.issues[0]["tokens"])


def test_swift_safety_scanner_catches_dotted_type_declarations(tmp_path: Path) -> None:
    root = tmp_path / "swift"
    root.mkdir()
    (root / "BadViewModel.swift").write_text(
        "import Foundation\nfinal class com.vishalgaur.shoppingapp.ui.home.CartViewViewModel: ObservableObject {}\n",
        encoding="utf-8",
    )

    report = scan_swift_safety(root)

    assert report.has_issues
    assert "dotted Swift declaration name" in report.issues[0]["tokens"]


def test_swiftui_generator_sanitizes_dotted_source_type_names(tmp_path: Path) -> None:
    assert sanitizeSwiftTypeName("com.vishalgaur.shoppingapp.ui.home.CartViewViewModel") == "CartViewViewModel"
    app_ir = AppIR(
        app_name="GenericRepo",
        detected_source_type=DetectedSourceType.android,
        screens=[
            Screen(
                name="com.example.catalog.ui.CartView",
                type=ScreenType.list,
                role=ScreenRole.screen,
                source_files=["app/src/main/java/com/example/catalog/ui/CartFragment.kt"],
            )
        ],
        models=[
            DataModel(
                name="com.example.catalog.data.Product",
                fields=["id", "name"],
                source_files=["app/src/main/java/com/example/catalog/data/Product.kt"],
            )
        ],
        view_models=["com.example.catalog.ui.CartViewViewModel"],
        repositories=["com.example.catalog.data.ProductRepository"],
    )

    generate_swiftui_app(app_ir, tmp_path / "generated")
    swift_root = tmp_path / "generated" / "swiftui_app"

    assert (swift_root / "Screens" / "CartView.swift").exists()
    assert (swift_root / "Models" / "Product.swift").exists()
    assert (swift_root / "ViewModels" / "CartViewViewModel.swift").exists()
    assert not scan_swift_safety(swift_root).has_issues
    for path in swift_root.rglob("*.swift"):
        text = path.read_text(encoding="utf-8")
        assert "class com." not in text
        assert "struct com." not in text


def _write_shopping_fixture(root: Path) -> None:
    package_dir = root / "app" / "src" / "main" / "java" / "com" / "vishalgaur" / "shoppingapp"
    home_dir = package_dir / "ui" / "home"
    login_dir = package_dir / "ui" / "loginSignup"
    data_dir = package_dir / "data"
    repo_dir = data_dir / "source" / "repository"
    remote_dir = data_dir / "source" / "remote"
    vm_dir = package_dir / "viewModels"
    layout_dir = root / "app" / "src" / "main" / "res" / "layout"
    nav_dir = root / "app" / "src" / "main" / "res" / "navigation"
    drawable_dir = root / "app" / "src" / "main" / "res" / "drawable"
    snapshot_dir = root / "snapshots"
    for directory in [home_dir, login_dir, data_dir, repo_dir, remote_dir, vm_dir, layout_dir, nav_dir, drawable_dir, snapshot_dir]:
        directory.mkdir(parents=True, exist_ok=True)

    (root / "README.md").write_text(
        "\n".join(
            [
                "# Shopping Android App",
                "Built with Firebase, Room, Material, and Glide.",
                "![](snapshots/shopping-launcher.png)",
                "![](snapshots/shopping-home-customer.png)",
                "![](snapshots/shopping-home-seller.png)",
                "![](snapshots/shopping-product.png)",
                "![](snapshots/shopping-cart.png)",
                "![](snapshots/shopping-select-address.png)",
                "![](snapshots/shopping-choose-pay.png)",
                "![](snapshots/shopping-order-success.png)",
                "![](snapshots/shopping-add-product.png)",
                "![](snapshots/shopping-orders.png)",
                "![](snapshots/shopping-order-detail.png)",
                "![](snapshots/shopping-login.png)",
                "![](snapshots/shopping-sign-up.png)",
                "![](snapshots/shopping-otp.png)",
                "![](snapshots/shopping-profile.png)",
                "![](snapshots/shopping-sign-out.png)",
            ]
        ),
        encoding="utf-8",
    )
    for name in [
        "shopping-launcher",
        "shopping-home-customer",
        "shopping-home-seller",
        "shopping-product",
        "shopping-cart",
        "shopping-select-address",
        "shopping-choose-pay",
        "shopping-order-success",
        "shopping-add-product",
        "shopping-orders",
        "shopping-order-detail",
        "shopping-login",
        "shopping-sign-up",
        "shopping-otp",
        "shopping-profile",
        "shopping-sign-out",
    ]:
        (snapshot_dir / f"{name}.png").write_bytes(PNG_1X1)

    (root / "build.gradle").write_text(
        'buildscript { dependencies { classpath "com.google.gms:google-services:4.4.0" } }\n',
        encoding="utf-8",
    )
    (root / "settings.gradle").write_text("pluginManagement { repositories { google(); mavenCentral() } }\n", encoding="utf-8")
    (root / "app" / "build.gradle").write_text(
        """
        dependencies {
          implementation "com.google.firebase:firebase-auth:22.0.0"
          implementation "com.google.firebase:firebase-firestore:24.0.0"
          implementation "androidx.room:room-runtime:2.6.1"
          implementation "com.github.bumptech.glide:glide:4.16.0"
        }
        """,
        encoding="utf-8",
    )
    (root / "app" / "src" / "main" / "AndroidManifest.xml").write_text(
        """
        <manifest xmlns:android="http://schemas.android.com/apk/res/android">
          <uses-permission android:name="android.permission.INTERNET" />
          <application android:label="Shopping">
            <activity android:name=".ui.LaunchActivity" android:exported="true" />
            <activity android:name=".ui.loginSignup.OtpActivity" />
            <activity android:name=".ui.home.MainActivity" />
          </application>
        </manifest>
        """,
        encoding="utf-8",
    )

    (nav_dir / "home_nav_graph.xml").write_text(
        """
        <navigation xmlns:android="http://schemas.android.com/apk/res/android"
            xmlns:app="http://schemas.android.com/apk/res-auto"
            xmlns:tools="http://schemas.android.com/tools"
            app:startDestination="@id/homeFragment">
          <fragment android:id="@+id/homeFragment" android:name="com.vishalgaur.shoppingapp.ui.home.HomeFragment" tools:layout="@layout/fragment_home" />
          <fragment android:id="@+id/addEditProductFragment" android:name="com.vishalgaur.shoppingapp.ui.home.AddEditProductFragment" tools:layout="@layout/fragment_add_edit_product" />
          <fragment android:id="@+id/productDetailsFragment" android:name="com.vishalgaur.shoppingapp.ui.home.ProductDetailsFragment" tools:layout="@layout/fragment_product_details" />
          <fragment android:id="@+id/cartFragment" android:name="com.vishalgaur.shoppingapp.ui.home.CartFragment" tools:layout="@layout/fragment_cart" />
          <fragment android:id="@+id/selectAddressFragment" android:name="com.vishalgaur.shoppingapp.ui.home.SelectAddressFragment" tools:layout="@layout/fragment_select_address" />
          <fragment android:id="@+id/selectPaymentFragment" android:name="com.vishalgaur.shoppingapp.ui.home.SelectPaymentFragment" tools:layout="@layout/fragment_select_payment" />
          <fragment android:id="@+id/orderSuccessFragment" android:name="com.vishalgaur.shoppingapp.ui.home.OrderSuccessFragment" tools:layout="@layout/fragment_order_success" />
          <fragment android:id="@+id/ordersFragment" android:name="com.vishalgaur.shoppingapp.ui.home.OrdersFragment" tools:layout="@layout/fragment_orders" />
          <fragment android:id="@+id/orderDetailsFragment" android:name="com.vishalgaur.shoppingapp.ui.home.OrderDetailsFragment" tools:layout="@layout/fragment_order_details" />
          <fragment android:id="@+id/profileFragment" android:name="com.vishalgaur.shoppingapp.ui.home.ProfileFragment" tools:layout="@layout/fragment_profile" />
          <fragment android:id="@+id/accountFragment" android:name="com.vishalgaur.shoppingapp.ui.home.AccountFragment" tools:layout="@layout/fragment_account" />
        </navigation>
        """,
        encoding="utf-8",
    )
    (nav_dir / "signup_nav_graph.xml").write_text(
        """
        <navigation xmlns:android="http://schemas.android.com/apk/res/android" xmlns:tools="http://schemas.android.com/tools">
          <fragment android:id="@+id/LoginFragment" android:name="com.vishalgaur.shoppingapp.ui.loginSignup.LoginFragment" tools:layout="@layout/fragment_login" />
          <fragment android:id="@+id/SignupFragment" android:name="com.vishalgaur.shoppingapp.ui.loginSignup.SignupFragment" tools:layout="@layout/fragment_signup" />
        </navigation>
        """,
        encoding="utf-8",
    )

    for name in [
        "activity_launch",
        "activity_otp",
        "fragment_home",
        "fragment_add_edit_product",
        "fragment_product_details",
        "fragment_cart",
        "fragment_select_address",
        "fragment_select_payment",
        "fragment_order_success",
        "fragment_orders",
        "fragment_order_details",
        "fragment_profile",
        "fragment_account",
        "fragment_login",
        "fragment_signup",
    ]:
        (layout_dir / f"{name}.xml").write_text("<LinearLayout />\n", encoding="utf-8")
    for index in range(90):
        (drawable_dir / f"ic_fixture_{index}.xml").write_text("<vector />\n", encoding="utf-8")

    (package_dir / "ui" / "LaunchActivity.kt").parent.mkdir(parents=True, exist_ok=True)
    (package_dir / "ui" / "LaunchActivity.kt").write_text("class LaunchActivity\n", encoding="utf-8")
    for class_name in [
        "HomeFragment",
        "AddEditProductFragment",
        "ProductDetailsFragment",
        "CartFragment",
        "SelectAddressFragment",
        "SelectPaymentFragment",
        "OrderSuccessFragment",
        "OrdersFragment",
        "OrderDetailsFragment",
        "ProfileFragment",
        "AccountFragment",
        "MainActivity",
    ]:
        (home_dir / f"{class_name}.kt").write_text(f"class {class_name}\n", encoding="utf-8")
    for class_name in ["LoginFragment", "SignupFragment", "OtpActivity"]:
        (login_dir / f"{class_name}.kt").write_text(f"class {class_name}\n", encoding="utf-8")

    (data_dir / "Product.kt").write_text(
        """
        import androidx.room.Entity
        @Entity data class Product(
          var productId: String = "",
          var name: String = "",
          var owner: String = "",
          var description: String = "",
          var category: String = "",
          var price: Double = 0.0,
          var mrp: Double = 0.0,
          var availableSizes: List<Int> = ArrayList(),
          var availableColors: List<String> = ArrayList(),
          var images: List<String> = ArrayList(),
          var rating: Double = 0.0
        )
        """,
        encoding="utf-8",
    )
    (data_dir / "UserData.kt").write_text(
        """
        import androidx.room.Entity
        @Entity data class UserData(
          var userId: String = "",
          var name: String = "",
          var mobile: String = "",
          var email: String = "",
          var password: String = "",
          var addresses: List<Address> = ArrayList(),
          var cart: List<CartItem> = ArrayList(),
          var orders: List<OrderItem> = ArrayList()
        )
        data class Address(var addressId: String = "", var city: String = "")
        data class CartItem(var itemId: String = "", var productId: String = "", var quantity: Int = 1)
        data class OrderItem(var orderId: String = "", var items: List<CartItem> = ArrayList())
        """,
        encoding="utf-8",
    )
    for class_name in ["AuthRepository", "ProductsRepository", "AuthRemoteDataSource", "ProductsRemoteDataSource"]:
        directory = repo_dir if class_name.endswith("Repository") else remote_dir
        (directory / f"{class_name}.kt").write_text(f"class {class_name}\n", encoding="utf-8")
    for class_name in ["AuthViewModel", "ProductViewModel", "OrderViewModel", "HomeViewModel"]:
        (vm_dir / f"{class_name}.kt").write_text(f"class {class_name}\n", encoding="utf-8")
