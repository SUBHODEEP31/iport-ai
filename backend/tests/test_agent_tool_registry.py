from fastapi.testclient import TestClient

from app.agents.manager_agent import ManagerAgent
from app.agents.tool_registry import REQUIRED_TOOL_NAMES, get_tool_registry
from app.main import app


def test_registry_contains_all_required_tools() -> None:
    tools = get_tool_registry().all_tools()
    names = {tool.name for tool in tools}

    assert set(REQUIRED_TOOL_NAMES).issubset(names)
    assert all(tool.mcp_ready for tool in tools)
    assert get_tool_registry().get("self_repair.plan").requires_human_approval is True


def test_agents_tools_route_returns_safe_tools(monkeypatch) -> None:
    secret = "agent-registry-secret-never-return"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    monkeypatch.setenv("OPENROUTER_API_KEY", secret)
    monkeypatch.setenv("OPENAI_API_KEY", secret)
    client = TestClient(app)

    response = client.get("/agents/tools")

    assert response.status_code == 200
    data = response.json()
    assert "tools" in data
    assert {tool["name"] for tool in data["tools"]}.issuperset(REQUIRED_TOOL_NAMES)
    assert secret not in response.text
    assert "GEMINI_API_KEY" not in response.text
    assert "OPENROUTER_API_KEY" not in response.text
    assert "OPENAI_API_KEY" not in response.text


def test_mcp_manifest_route_returns_documentation_without_secrets(monkeypatch) -> None:
    secret = "manifest-secret-never-return"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    client = TestClient(app)

    response = client.get("/agents/mcp-manifest")

    assert response.status_code == 200
    data = response.json()
    assert data["mcp_server_implemented"] is False
    assert data["mcp_ready"] is True
    assert {tool["name"] for tool in data["tools"]}.issuperset(REQUIRED_TOOL_NAMES)
    assert "safety" in data
    assert secret not in response.text
    assert "GEMINI_API_KEY" not in response.text


def test_manager_agent_produces_expected_ordered_plan() -> None:
    plan = ManagerAgent().execution_plan()
    tool_names = [step.tool_name for step in plan.steps]
    step_names = [step.step_name for step in plan.steps]

    assert tool_names.index("repo.ingest") < tool_names.index("migration.plan")
    assert tool_names.index("migration.plan") < tool_names.index("swiftui.generate")
    assert tool_names.index("swiftui.generate") < tool_names.index("verifier.run")
    assert tool_names.index("build.verify") < tool_names.index("reports.generate")
    assert "analyze" in step_names
    assert "plan" in step_names
    assert "generate" in step_names
    assert "verify" in step_names
    assert "report" in step_names
    assert all(step.risk_level in {"safe", "medium", "high"} for step in plan.steps)


def test_execution_plan_route_works() -> None:
    client = TestClient(app)

    response = client.get("/agents/execution-plan")

    assert response.status_code == 200
    data = response.json()
    assert data["plan_name"] == "analyze_plan_generate_verify_report"
    assert data["steps"][0]["tool_name"] == "repo.ingest"
