# iPort AI / PortPilot AI Agent Instructions

## Project purpose

iPort AI / PortPilot AI is a production-style MVP for mobile app migration intelligence. It analyzes Android, iOS, and Flutter source repositories plus screenshots, creates a normalized AppIR, plans a target migration, generates starter native or KMP scaffolds, and reports where human engineering work remains.

## Supported scope

- Android Kotlin / Jetpack Compose / basic XML Android to iOS SwiftUI
- iOS SwiftUI to Android Kotlin / Jetpack Compose
- Flutter to iOS SwiftUI
- Flutter to Android Kotlin / Jetpack Compose
- Android Kotlin to KMP shared-module recommendation and scaffold
- Architecture recommendation across native SwiftUI, native Kotlin/Compose, KMP hybrid, stay Flutter, or manual migration required
- Basic to medium apps with login, onboarding, dashboards, tab navigation, list/detail, forms, profile/settings, API-driven screens, basic local storage, and basic validation/business rules

## Unsupported scope

- Perfect universal conversion
- Payments-heavy apps
- Camera-heavy apps
- Maps-heavy apps
- AR/VR
- Complex background services
- Custom hardware integrations
- Pixel-perfect animation parity
- App Store or Play Store ready production apps without human review

## Coding standards

- Prefer deterministic extraction before AI reasoning.
- All modules must use typed schemas.
- Preserve user data and never destructively rewrite uploaded/source repositories.
- Treat generated repos as new output artifacts only.
- Reports must be honest, explicit, and conservative.
- Never claim exact production parity.
- Every generated migration must include a human-intervention report.
- Every generator must output a manifest of generated files.
- Every pipeline run must output `app_ir.json`, `migration_plan.json`, `PARITY_REPORT.json`, `HUMAN_INTERVENTION_REPORT.md`, and `generated_repo_manifest.json`.
- Keep local-first storage cleanly abstracted for future S3/Postgres.
- Use clear TODO comments only where deeper implementation is intentionally future work.

