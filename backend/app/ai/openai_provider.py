from app.ai.json_repair import parse_json_object


class OpenAIProvider:
    def __init__(self, api_key: str, model: str, reasoning_effort: str = "medium"):
        if not api_key:
            raise ValueError("OPENAI_API_KEY is missing. AI enhancement is disabled.")
        self.api_key = api_key
        self.model = model
        self.reasoning_effort = reasoning_effort

    def complete_json(self, system_prompt: str, user_prompt: str, schema_name: str) -> dict:
        try:
            from openai import OpenAI
        except ModuleNotFoundError as exc:
            raise RuntimeError("OpenAI SDK is not installed. Install the `openai` package to enable AI_MODE=openai.") from exc

        client = OpenAI(api_key=self.api_key)

        # TODO: Adjust this call if the installed OpenAI SDK version exposes a different
        # structured-output helper. Tests intentionally do not require the SDK or a key.
        response = client.responses.create(
            model=self.model,
            reasoning={"effort": self.reasoning_effort},
            input=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            text={
                "format": {
                    "type": "json_object",
                    "name": schema_name,
                }
            },
        )

        text = getattr(response, "output_text", None)
        if text is None:
            # TODO: Some SDK versions expose content under response.output; keep this
            # fallback conservative rather than depending on a brittle object shape.
            text = str(response)
        return parse_json_object(text)

