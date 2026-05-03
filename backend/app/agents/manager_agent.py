from app.agents.agent_context import AgentContext
from app.agents.agent_events import AgentExecutionPlan, AgentToolStep
from app.agents.tool_registry import get_tool_registry


class ManagerAgent:
    def __init__(self):
        self.registry = get_tool_registry()

    def execution_plan(self, context: AgentContext | None = None) -> AgentExecutionPlan:
        ordered = [
            ("analyze", "repo.ingest", "Prepare source files in an isolated workspace."),
            ("analyze", "source.detect", "Choose the deterministic analyzer for the repo type."),
            ("analyze", "android.analyze", "Analyze Android source when detected."),
            ("analyze", "flutter.analyze", "Analyze Flutter source when detected."),
            ("analyze", "ios.analyze", "Analyze iOS source when detected."),
            ("analyze", "ui.analyze", "Add lightweight screenshot evidence for planning."),
            ("plan", "migration.plan", "Create a deterministic migration plan and manual-review inventory."),
            ("plan", "kmp.recommend", "Identify reusable shared logic and native boundaries."),
            ("generate", "swiftui.generate", "Generate SwiftUI scaffold when the target requires iOS output."),
            ("generate", "kotlin.generate", "Generate Kotlin/Compose scaffold when the target requires Android output."),
            ("generate", "kmp.generate", "Generate KMP shared module when reusable logic is detected or requested."),
            ("verify", "verifier.run", "Check generated structure and parity evidence."),
            ("verify", "build.verify", "Verify generated scaffolds structurally and optionally run gated builds."),
            ("report", "reports.generate", "Write human-readable and machine-readable reports."),
            ("export", "zip.export", "Export safe generated artifacts for handoff."),
        ]
        steps = []
        for index, (step_name, name, reason) in enumerate(ordered, start=1):
            tool = self.registry.get(name)
            if not tool:
                continue
            steps.append(
                AgentToolStep(
                    order=index,
                    step_name=step_name,
                    tool_name=tool.name,
                    reason=reason,
                    risk_level=tool.risk_level,
                    requires_human_approval=tool.requires_human_approval,
                    category=tool.category,
                )
            )
        return AgentExecutionPlan(steps=steps)
