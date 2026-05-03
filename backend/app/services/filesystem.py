import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.core.paths import ensure_dir


def write_text(path: Path, content: str) -> Path:
    ensure_dir(path.parent)
    path.write_text(content, encoding="utf-8")
    return path


def write_json(path: Path, payload: BaseModel | dict[str, Any]) -> Path:
    ensure_dir(path.parent)
    if isinstance(payload, BaseModel):
        data = payload.model_dump(mode="json")
    else:
        data = payload
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    return path


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def relative_file_list(root: Path) -> list[str]:
    if not root.exists():
        return []
    return [
        str(path.relative_to(root)).replace("\\", "/")
        for path in root.rglob("*")
        if path.is_file()
    ]

