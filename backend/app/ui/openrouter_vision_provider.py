import base64
import json
from pathlib import Path
from urllib import error, request

from app.ai.json_repair import parse_json_object
from app.schemas.ui_map import ScreenshotUIMap
from app.ui.ui_parity_models import ScreenVisionMap
from app.ui.vision_provider import VisionProvider


class OpenRouterVisionProvider(VisionProvider):
    def __init__(
        self,
        api_key: str | None,
        model: str = "openrouter/free",
        base_url: str = "https://openrouter.ai/api/v1",
        site_url: str | None = None,
        app_name: str = "PortPilot AI",
        timeout_seconds: int = 45,
    ):
        if not api_key:
            raise ValueError("OpenRouter vision key missing.")
        self.api_key = api_key
        self.model = model or "openrouter/free"
        self.base_url = (base_url or "https://openrouter.ai/api/v1").rstrip("/")
        self.site_url = site_url
        self.app_name = app_name or "PortPilot AI"
        self.timeout_seconds = timeout_seconds

    def analyze(self, screenshot_path: str, lightweight_map: ScreenshotUIMap) -> ScreenVisionMap:
        image_path = Path(screenshot_path)
        if not image_path.exists() or not image_path.is_file():
            raise RuntimeError("Screenshot file is not available for AI vision.")
        data_url = f"data:{_mime_type(image_path)};base64,{base64.b64encode(image_path.read_bytes()).decode('ascii')}"
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "Return only JSON matching ScreenVisionMap. No markdown."},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"Analyze this mobile screenshot. Lightweight hint: {lightweight_map.inferred_screen_type}."},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                },
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-OpenRouter-Title": self.app_name,
        }
        if self.site_url:
            headers["HTTP-Referer"] = self.site_url
        req = request.Request(f"{self.base_url}/chat/completions", data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        try:
            with request.urlopen(req, timeout=self.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
            parsed = parse_json_object(_extract_text(data))
            parsed["screenshot_path"] = screenshot_path
            return ScreenVisionMap.model_validate(parsed)
        except error.HTTPError as exc:
            if exc.code in {401, 403, 429, 503}:
                raise RuntimeError("OpenRouter vision unavailable.") from exc
            raise RuntimeError("OpenRouter vision request failed.") from exc
        except Exception as exc:
            raise RuntimeError("OpenRouter vision parsing failed.") from exc


def _mime_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        return "image/jpeg"
    if suffix == ".webp":
        return "image/webp"
    return "image/png"


def _extract_text(data: dict) -> str:
    choices = data.get("choices") or []
    content = ((choices[0] or {}).get("message") or {}).get("content") if choices else ""
    if isinstance(content, list):
        text = "".join(part.get("text", "") for part in content if isinstance(part, dict)).strip()
    else:
        text = str(content or "").strip()
    if not text:
        raise RuntimeError("OpenRouter vision returned empty content.")
    return text
