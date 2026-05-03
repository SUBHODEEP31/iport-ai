import json
from pathlib import Path

from app.memory.migration_memory import MigrationMemoryPattern

STORE_FILE = "migration_patterns.json"


class PatternStore:
    def __init__(self, memory_dir: Path):
        self.memory_dir = memory_dir
        self.path = memory_dir / STORE_FILE

    def load(self) -> list[MigrationMemoryPattern]:
        if not self.path.exists():
            return []
        data = json.loads(self.path.read_text(encoding="utf-8"))
        return [MigrationMemoryPattern.model_validate(item) for item in data.get("patterns", [])]

    def save(self, patterns: list[MigrationMemoryPattern]) -> None:
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        payload = {"patterns": [pattern.model_dump(mode="json") for pattern in patterns]}
        self.path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    def add(self, pattern: MigrationMemoryPattern) -> None:
        patterns = [item for item in self.load() if item.pattern_id != pattern.pattern_id]
        patterns.append(pattern)
        self.save(patterns[-100:])
