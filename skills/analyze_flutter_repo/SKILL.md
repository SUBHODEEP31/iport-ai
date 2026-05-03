# Analyze Flutter Repo

1. Detect `pubspec.yaml` and `lib/main.dart`.
2. Parse dependencies from pubspec.
3. Scan Dart for `StatelessWidget`, `StatefulWidget`, common widgets, routes, `http`/`dio`, and plugin risks.
4. Emit AppIR and warn that Flutter to native is a guided rewrite, not direct conversion.

