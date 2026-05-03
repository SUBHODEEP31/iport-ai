import json
from urllib import error, parse, request

from app.ai.json_repair import parse_json_object


class GeminiProvider:
    def __init__(self, api_key: str | None, model: str = "gemini-2.5-flash", timeout_seconds: int = 45):
        if not api_key:
            raise ValueError("GEMINI_API_KEY missing.")
        self.api_key = api_key
        self.model = model or "gemini-2.5-flash"
        self.timeout_seconds = timeout_seconds

    def complete_json(self, system_prompt: str, user_prompt: str, schema_name: str) -> dict:
        endpoint = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{parse.quote(self.model, safe='')}:generateContent?key={parse.quote(self.api_key, safe='')}"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                f"Return only a JSON object for schema {schema_name}. "
                                "Do not include markdown fences or commentary.\n\n"
                                f"{user_prompt}"
                            )
                        }
                    ],
                }
            ],
            "generationConfig": {
                "response_mime_type": "application/json",
                "temperature": 0.2,
            },
        }
        req = request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            if exc.code in {429, 503}:
                raise RuntimeError("Gemini quota or rate limit reached.") from exc
            if exc.code in {401, 403}:
                raise RuntimeError("Gemini authentication failed or quota unavailable.") from exc
            raise RuntimeError("Gemini request failed.") from exc
        except (error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError("Gemini network or response parsing failed.") from exc

        text = _extract_text(data)
        try:
            return parse_json_object(text)
        except (ValueError, json.JSONDecodeError) as exc:
            raise ValueError("Gemini returned invalid JSON.") from exc


def _extract_text(data: dict) -> str:
    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise RuntimeError("Gemini returned no usable content.")
    content = candidates[0].get("content", {})
    parts = content.get("parts", [])
    texts = [part.get("text", "") for part in parts if isinstance(part, dict)]
    text = "".join(texts).strip()
    if not text:
        raise RuntimeError("Gemini returned empty content.")
    return text
