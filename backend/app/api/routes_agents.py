from fastapi import APIRouter

from app.agents.agent_context import AgentContext
from app.agents.manager_agent import ManagerAgent
from app.agents.mcp_manifest import mcp_ready_manifest
from app.agents.tool_registry import get_tool_registry

router = APIRouter(prefix="/agents", tags=["agents"])


@router.get("/tools")
def list_agent_tools() -> dict:
    return get_tool_registry().as_safe_payload()


@router.get("/mcp-manifest")
def get_mcp_manifest() -> dict:
    return mcp_ready_manifest()


@router.get("/execution-plan")
def get_execution_plan() -> dict:
    return ManagerAgent().execution_plan(AgentContext()).model_dump(mode="json")
