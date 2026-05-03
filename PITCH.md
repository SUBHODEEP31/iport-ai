# PortPilot AI Pitch

PortPilot AI is an agentic mobile migration platform for normal Android/iOS/Flutter apps. It combines source analysis, vision-based UI understanding, KMP recommendation, native scaffold generation, build verification, self-repair, memory retrieval, and hallucination guarding.

## Problem

Teams have many existing mobile apps that are too expensive to rewrite manually, but too important to trust to a single prompt. Flutter and KMP are useful, but they do not automatically migrate an existing app's screens, navigation, platform behavior, APIs, and human-risk inventory.

## Solution

PortPilot analyzes the source repo, normalizes it into AppIR, reads screenshots when available, plans a native/KMP migration, generates preview-ready SwiftUI/Kotlin/KMP scaffolds, verifies structure, and reports what was generated, approximated, stubbed, or left for humans.

## Architecture

Repo ingestion -> source detection -> deterministic analyzers -> screenshot/vision map -> AppIR -> memory retrieval -> planner/KMP advisor -> generators -> verification/self-repair -> quality scoring -> reports/download.

## AI Agents Used

- Manager/tool registry for MCP-ready orchestration
- Migration planner enhancement
- KMP advisor enhancement
- Optional Gemini/OpenRouter vision extraction
- Report enhancer
- Safe self-repair planning and deterministic structural repair

## MCP-ready Tools

Internal tools are registered with names, input/output hints, risk levels, and approval requirements. This is MCP-ready documentation, not a full MCP server yet.

## Free Student Mode

`AI_MODE=hybrid_cloud_free` tries Gemini first, OpenRouter second, and deterministic fallback last. No Ollama or local model download is required.

## Demo Flow

Open the site, choose the sample Android app, Analyze, inspect AppIR, Plan, inspect KMP guidance, Generate, preview SwiftUI/KMP files, inspect build verification, quality score, UI parity, hallucination guard, MCP tools, and download the ZIP.

## Limitations

PortPilot targets normal/basic apps: login, onboarding, dashboard, list/detail, forms, profile/settings, CRUD/API screens, basic local data, and basic business logic. It does not claim production-ready conversion, exact pixel-perfect parity, complex SDK migration, or real iOS builds without macOS and Xcode.

## Future Scope

Real OCR/vision, AST parsers, Mac worker builds, deeper self-repair, dataset/fine-tuning, and a full MCP server.
