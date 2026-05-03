import base64
import json
from pathlib import Path
from urllib import error, parse, request

from app.ai.json_repair import parse_json_object
from app.schemas.ui_map import ScreenshotUIMap
from app.ui.ui_parity_models import ScreenVisionMap
from app.ui.vision_provider import VisionProvider


class GeminiVisionProvider(VisionProvider):
    def __init__(self, api_key: str | None, model: str = "gemini-2.5-flash", timeout_seconds: int = 45):
        if not api_key:
            raise ValueError("Gemini vision key missing.")
        self.api_key = api_key
        self.model = model or "gemini-2.5-flash"
        self.timeout_seconds = timeout_seconds

    def analyze(self, screenshot_path: str, lightweight_map: ScreenshotUIMap) -> ScreenVisionMap:
        image_path = Path(screenshot_path)
        if not image_path.exists() or not image_path.is_file():
            raise RuntimeError("Screenshot file is not available for AI vision.")
        endpoint = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{parse.quote(self.model, safe='')}:generateContent?key={parse.quote(self.api_key, safe='')}"
        )
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": _prompt(screenshot_path, lightweight_map)},
                        {
                            "inline_data": {
                                "mime_type": _mime_type(image_path),
                                "data": base64.b64encode(image_path.read_bytes()).decode("ascii"),
                            }
                        },
                    ],
                }
            ],
            "generationConfig": {"response_mime_type": "application/json", "temperature": 0.1},
        }
        req = request.Request(endpoint, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
        try:
            with request.urlopen(req, timeout=self.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
            parsed = parse_json_object(_extract_text(data))
            parsed["screenshot_path"] = screenshot_path
            return ScreenVisionMap.model_validate(parsed)
        except error.HTTPError as exc:
            if exc.code in {401, 403, 429, 503}:
                raise RuntimeError("Gemini vision unavailable.") from exc
            raise RuntimeError("Gemini vision request failed.") from exc
        except Exception as exc:
            raise RuntimeError("Gemini vision parsing failed.") from exc


def _prompt(screenshot_path: str, lightweight_map: ScreenshotUIMap) -> str:
    return (
        "Return only JSON matching ScreenVisionMap. Extract visible text, screen purpose, UI components, order, "
        "button labels, fields, lists/cards, navigation bars, colors, typography, spacing, user actions, confidence, "
        "and limitations. Do not include secrets or unrelated repo context.\n"
        f"Screenshot: {Path(screenshot_path).name}. Lightweight hint: {lightweight_map.inferred_screen_type}."
    )


def _mime_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        return "image/jpeg"
    if suffix == ".webp":
        return "image/webp"
    return "image/png"


def _extract_text(data: dict) -> str:
    candidates = data.get("candidates") or []
    parts = ((candidates[0] or {}).get("content") or {}).get("parts") if candidates else []
    text = "".join(part.get("text", "") for part in (parts or []) if isinstance(part, dict)).strip()
    if not text:
        raise RuntimeError("Gemini vision returned empty content.")
    return text
