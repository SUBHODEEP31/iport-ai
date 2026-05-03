from pathlib import Path


def load_prompt(name: str) -> str:
    prompts_dir = Path(__file__).resolve().parents[3] / "prompts"
    path = prompts_dir / name
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return path.read_text(encoding="utf-8")

