from pathlib import Path

from app.analyzers.android_analyzer import analyze_android_repo
from app.analyzers.flutter_analyzer import analyze_flutter_repo
from app.analyzers.ios_analyzer import analyze_ios_repo


def test_android_compose_retrofit_business_and_platform_detection(tmp_path: Path) -> None:
    source = tmp_path / "app" / "src" / "main" / "java" / "com" / "demo"
    source.mkdir(parents=True)
    (tmp_path / "app" / "build.gradle").write_text(
        'dependencies { implementation "com.google.firebase:firebase-auth:1.0.0"; implementation "com.google.android.gms:play-services-maps:1.0.0" }',
        encoding="utf-8",
    )
    (source / "Main.kt").write_text(
        """
        import androidx.compose.runtime.Composable
        import retrofit2.http.GET
        import retrofit2.http.POST
        import androidx.room.Entity
        import androidx.room.Dao
        import androidx.room.Database

        @Composable
        fun LoginScreen() { NavHost(navController, startDestination = "login") { composable("home") { HomeScreen() } } }
        @Composable
        fun HomeScreen() { }

        data class User(val id: String, val score: Int)
        interface ApiService {
          @GET("/users") suspend fun users(): List<User>
          @POST("/login") suspend fun login(): User
        }
        @Entity data class UserEntity(val id: String)
        @Dao interface UserDao
        @Database(entities = [UserEntity::class], version = 1) abstract class AppDatabase
        class LoginViewModel
        class UserRepository
        class CalculateDiscountUseCase
        fun calculateDiscount(amount: Double): Double {
          require(amount >= 0)
          if (amount > 100) return amount * 0.9
          return amount
        }
        """,
        encoding="utf-8",
    )

    app_ir = analyze_android_repo(tmp_path)

    assert {screen.name for screen in app_ir.screens} >= {"LoginScreen", "HomeScreen"}
    assert "home" in app_ir.navigation
    assert any(endpoint.method == "GET" and endpoint.path == "/users" for endpoint in app_ir.api_endpoints)
    assert any(endpoint.method == "POST" and endpoint.path == "/login" for endpoint in app_ir.api_endpoints)
    assert any(model.name == "User" and "score" in model.fields for model in app_ir.models)
    assert "UserEntity" in app_ir.database_entities
    assert "UserDao" in app_ir.database_entities
    assert "AppDatabase" in app_ir.database_entities
    assert "LoginViewModel" in app_ir.view_models
    assert "UserRepository" in app_ir.repositories
    assert "CalculateDiscountUseCase" in app_ir.use_cases
    assert any("calculateDiscount" in item for item in app_ir.business_logic_items)
    assert "firebase" in app_ir.platform_features
    assert "maps" in app_ir.platform_features
    assert app_ir.platform_risks


def test_flutter_routes_widgets_state_and_business_logic(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    lib.mkdir()
    (tmp_path / "pubspec.yaml").write_text(
        """
        dependencies:
          flutter:
            sdk: flutter
          dio: ^5.0.0
          flutter_bloc: ^8.0.0
        """,
        encoding="utf-8",
    )
    (lib / "main.dart").write_text(
        """
        import 'package:flutter/material.dart';
        import 'package:flutter_bloc/flutter_bloc.dart';
        import 'package:dio/dio.dart';

        class HomeScreen extends StatelessWidget {
          Widget build(BuildContext context) {
            return MaterialApp(routes: {'/login': (_) => LoginScreen()}, home: Scaffold(appBar: AppBar(), body: ListView(children: [TextField(), ElevatedButton(onPressed: () {}, child: Text('Go'))])));
          }
        }
        class LoginScreen extends StatefulWidget { createState() => _LoginState(); }
        class _LoginState extends State<LoginScreen> { Widget build(BuildContext context) => Form(child: TextField()); }
        class User { final String id; final int score; User(this.id, this.score); }
        bool validateEligible(int score) { if (score > 10) return true; return false; }
        void go(BuildContext context) { Navigator.pushNamed(context, '/profile'); Dio().get('https://api.example.com/users'); }
        """,
        encoding="utf-8",
    )

    app_ir = analyze_flutter_repo(tmp_path)

    assert {screen.name for screen in app_ir.screens} >= {"HomeScreen", "LoginScreen"}
    assert "/login" in app_ir.navigation
    assert "/profile" in app_ir.navigation
    assert any(component.type.value == "list" for screen in app_ir.screens for component in screen.ui_components)
    assert any(model.name == "User" and "score" in model.fields for model in app_ir.models)
    assert "bloc" in app_ir.state_management or "flutter_bloc" in app_ir.state_management
    assert any("validateEligible" in item for item in app_ir.business_logic_items)
    assert "api_client" in app_ir.platform_features


def test_ios_swiftui_model_viewmodel_business_and_platform_detection(tmp_path: Path) -> None:
    (tmp_path / "ContentView.swift").write_text(
        """
        import SwiftUI
        import MapKit
        import UserNotifications

        struct LoginView: View {
          var body: some View {
            NavigationStack {
              Form { TextField("Email", text: .constant("")) }
              NavigationLink(destination: DetailView()) { Text("Next") }
              TabView { List { Text("Row") } }
            }
          }
        }
        struct DetailView: View { var body: some View { Text("Detail") } }
        struct User: Identifiable, Codable {
          let id: String
          var score: Int
        }
        final class LoginViewModel: ObservableObject { }
        func calculateTotal(amount: Double) -> Double {
          if amount > 100 { return amount * 0.9 }
          return amount
        }
        func load() { URLSession.shared.dataTask(with: URL(string: "https://api.example.com/users")!) }
        """,
        encoding="utf-8",
    )

    app_ir = analyze_ios_repo(tmp_path)

    assert {screen.name for screen in app_ir.screens} >= {"LoginView", "DetailView"}
    assert "NavigationStack" in app_ir.navigation
    assert any(model.name == "User" and "score" in model.fields for model in app_ir.models)
    assert "LoginViewModel" in app_ir.view_models
    assert any("calculateTotal" in item for item in app_ir.business_logic_items)
    assert any(endpoint.path == "https://api.example.com/users" for endpoint in app_ir.api_endpoints)
    assert "maps" in app_ir.platform_features
    assert "push_notifications" in app_ir.platform_features
    assert app_ir.platform_risks
