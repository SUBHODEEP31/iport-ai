from typing import Protocol


class AIProvider(Protocol):
    def complete_json(self, system_prompt: str, user_prompt: str, schema_name: str) -> dict:
        """Return a JSON object compatible with the requested schema."""

