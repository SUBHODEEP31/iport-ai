import re
from pathlib import Path

from app.schemas.app_ir import ApiEndpoint


HTTP_LITERAL_RE = re.compile(r"""["'](https?://[^"']+|/[a-zA-Z0-9_./{}:-]+)["']""")


def detect_literal_endpoints(files: list[Path], root: Path) -> list[ApiEndpoint]:
    endpoints: list[ApiEndpoint] = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for match in HTTP_LITERAL_RE.finditer(text):
            value = match.group(1)
            if "." in value or value.startswith("/"):
                endpoints.append(
                    ApiEndpoint(
                        method="UNKNOWN",
                        path=value,
                        source_file=str(path.relative_to(root)).replace("\\", "/"),
                        client_hint="literal",
                    )
                )
    return endpoints

