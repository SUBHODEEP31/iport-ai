from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


FORBIDDEN_SWIFT_TOKENS: tuple[str, ...] = (
    "ArrayList(",
    "HashMap(",
    "Exception",
    "throws Exception",
    "public class",
    "extends",
    "implements",
    "new ",
    "null",
    "lateinit",
    "suspend fun",
    "import android",
    "import androidx",
)
DOTTED_DECLARATION_RE = re.compile(r"\b(class|struct|enum|protocol)\s+[A-Za-z0-9_]+\.")


@dataclass(frozen=True)
class SwiftSafetyReport:
    has_issues: bool
    issues: list[dict[str, list[str] | str]]


def scan_swift_safety(root: Path) -> SwiftSafetyReport:
    issues: list[dict[str, list[str] | str]] = []
    for path in sorted(root.rglob("*.swift")) if root.exists() else []:
        text = path.read_text(encoding="utf-8", errors="ignore")
        tokens = [token for token in FORBIDDEN_SWIFT_TOKENS if _contains_token(text, token)]
        if DOTTED_DECLARATION_RE.search(text):
            tokens.append("dotted Swift declaration name")
        if tokens:
            issues.append({"path": str(path.relative_to(root)).replace("\\", "/"), "tokens": tokens})
    return SwiftSafetyReport(has_issues=bool(issues), issues=issues)


def _contains_token(text: str, token: str) -> bool:
    if token == "new ":
        return re.search(r"\bnew\s+", text) is not None
    if token in {"Exception", "extends", "implements", "null", "lateinit"}:
        return re.search(rf"\b{re.escape(token)}\b", text) is not None
    return token in text
