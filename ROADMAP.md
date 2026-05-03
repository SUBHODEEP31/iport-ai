# Roadmap

## Phase 1: Current MVP

Normal app migration for login, onboarding, dashboard, list/detail, forms, profile/settings, CRUD/API screens, basic local data, and basic business logic. Includes AppIR, KMP advisor, preview-ready SwiftUI/Kotlin scaffolds, build verification, self-repair, memory, UI parity estimates, and hallucination guard.

## Phase 2: Real OCR/Vision

Add stronger OCR and layout extraction behind the existing vision provider interface. Keep deterministic fallback.

## Phase 3: AST Parser

Replace selected regex heuristics with Kotlin/Swift/Dart AST analysis for more accurate navigation, state, models, and business logic.

## Phase 4: Mac Worker

Run real iOS/Xcode verification on a Mac worker through a safe job queue.

## Phase 5: Self-Repair Loop

Expand safe generated-file repair using validated patch plans and repeated verification.

## Phase 6: Dataset and Fine-Tuning

Collect anonymized migration patterns and quality scores for future model improvement. No secrets.

## Phase 7: Full MCP Server

Expose internal tools through a real MCP server with risk controls and human approval gates.
