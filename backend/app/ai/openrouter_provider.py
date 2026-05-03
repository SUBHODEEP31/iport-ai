import json
from urllib import error, request

from app.ai.json_repair import parse_json_object


class OpenRouterProvider:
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
            raise ValueError("OPENROUTER_API_KEY missing.")
        self.api_key = api_key
        self.model = model or "openrouter/free"
        self.base_url = (base_url or "https://openrouter.ai/api/v1").rstrip("/")
        self.site_url = site_url
        self.app_name = app_name or "PortPilot AI"
        self.timeout_seconds = timeout_seconds

    def complete_json(self, system_prompt: str, user_prompt: str, schema_name: str) -> dict:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": (
                        f"Return only a JSON object for schema {schema_name}. "
                        "Do not include markdown fences or commentary.\n\n"
                        f"{user_prompt}"
                    ),
                },
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-OpenRouter-Title": self.app_name,
        }
        if self.site_url:
            headers["HTTP-Referer"] = self.site_url

        req = request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            if exc.code in {429, 503}:
                raise RuntimeError("OpenRouter quota or rate limit reached.") from exc
            if exc.code in {401, 403}:
                raise RuntimeError("OpenRouter authentication failed or quota unavailable.") from exc
            raise RuntimeError("OpenRouter request failed.") from exc
        except (error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError("OpenRouter network or response parsing failed.") from exc

        text = _extract_text(data)
        try:
            return parse_json_object(text)
        except (ValueError, json.JSONDecodeError) as exc:
            raise ValueError("OpenRouter returned invalid JSON.") from exc


def _extract_text(data: dict) -> str:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise RuntimeError("OpenRouter returned no usable content.")
    message = choices[0].get("message", {})
    content = message.get("content")
    if isinstance(content, str):
        text = content.strip()
    elif isinstance(content, list):
        text = "".join(part.get("text", "") for part in content if isinstance(part, dict)).strip()
    else:
        text = ""
    if not text:
        raise RuntimeError("OpenRouter returned empty content.")
    return text
