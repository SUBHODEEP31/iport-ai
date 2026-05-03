from datetime import UTC, datetime

from app.agents.tool_registry import get_tool_registry


def mcp_ready_manifest() -> dict:
    tools = [tool.model_dump(mode="json") for tool in get_tool_registry().all_tools()]
    return {
        "name": "PortPilot AI Internal Tool Registry",
        "version": "0.1.0",
        "mcp_server_implemented": False,
        "mcp_ready": True,
        "description": (
            "MCP-ready documentation for deterministic PortPilot AI internal tools. "
            "This is not a full MCP server yet."
        ),
        "generated_at": datetime.now(UTC).isoformat(),
        "tools": tools,
        "safety": {
            "risk_levels": {
                "safe": "Read-only or deterministic low-risk work.",
                "medium": "Writes generated artifacts or exports files inside a job output directory.",
                "high": "May modify generated files during optional repair and should require human approval.",
            },
            "approval_model": "Tools marked requires_human_approval should be gated before future agent execution.",
            "secrets_policy": "Tool definitions never include API keys or environment values.",
        },
    }
