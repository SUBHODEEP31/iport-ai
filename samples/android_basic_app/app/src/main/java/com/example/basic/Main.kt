package com.example.basic

import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.material3.OutlinedTextField
import androidx.compose.runtime.Composable
import retrofit2.http.GET

data class User(val id: String, val name: String)

interface ApiService {
    @GET("/users")
    suspend fun users(): List<User>
}

@Composable
fun LoginScreen() {
    OutlinedTextField(value = "", onValueChange = {}, label = { Text("Email") })
    Button(onClick = {}) { Text("Sign in") }
}

@Composable
fun DashboardScreen() {
    Text("Dashboard")
}

