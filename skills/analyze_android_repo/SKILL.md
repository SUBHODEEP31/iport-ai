# Analyze Android Repo

Use deterministic parsing before AI reasoning.

1. Detect Gradle/settings files, AndroidManifest.xml, and Kotlin/Java source roots.
2. Scan Kotlin/Java for `@Composable`, data classes, Retrofit annotations, Room annotations, navigation strings, and risky SDK markers.
3. Parse manifest permissions.
4. Extract dependencies from Gradle.
5. Emit AppIR with conservative confidence and risk items.

