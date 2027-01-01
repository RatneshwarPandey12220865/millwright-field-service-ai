"""DeepSeek, through the OpenAI client that its documentation recommends.

It has a JSON mode but does not hold the answer to a schema. So the schema goes into the prompt, the
answer is validated here, and one that does not fit is asked for a second time.
"""

import json

import openai
from pydantic import ValidationError

from app.agent.model import Case, Diagnosis, ModelUnavailable, Usage
from app.agent.prompt import SYSTEM, prompt_for
from app.config import get_settings
from app.library import Section

# USD per million tokens: input, input read from the cache, output. These are the peak prices.
# Outside peak hours DeepSeek charges half, so the real bill is never higher than what we count.
PRICES = {
    "deepseek-flash": (0.30, 0.006, 1.20),
    "deepseek-v4-pro": (1.32, 0.044, 3.96),
}
TRIES = 2
PROBLEMS = {
    401: "DeepSeek does not accept the API key",
    402: "The DeepSeek account has no credit left",
}
SCHEMA = json.dumps(Diagnosis.model_json_schema())


def cost(model: str, usage) -> float:
    fresh, cached, written = PRICES.get(model, PRICES["deepseek-v4-pro"])
    hits = getattr(usage, "prompt_cache_hit_tokens", None) or 0
    total = (usage.prompt_tokens - hits) * fresh + hits * cached
    return (total + usage.completion_tokens * written) / 1_000_000


class DeepSeekDiagnoser:
    def __init__(self) -> None:
        settings = get_settings()
        key = settings.deepseek_api_key.get_secret_value()
        if not key:  # the client would look for an OpenAI key instead and send that
            raise RuntimeError("Set DEEPSEEK_API_KEY to use DeepSeek")
        self.name = settings.deepseek_model
        self._effort = settings.deepseek_effort
        self._client = openai.OpenAI(
            api_key=key, base_url="https://api.deepseek.com", timeout=180.0
        )

    def diagnose(
        self, case: Case, sections: list[Section], feedback: list[str]
    ) -> tuple[Diagnosis, Usage]:
        prompt = prompt_for(case, sections, feedback)
        spent = 0.0
        for _ in range(TRIES):
            response = self._send(prompt)
            spent += cost(self.name, response.usage)
            [choice] = response.choices
            if choice.finish_reason != "stop":
                raise ModelUnavailable(f"No usable answer ({choice.finish_reason})")
            try:
                # JSON mode sometimes returns only spaces, which fails here like any other misfit.
                answer = Diagnosis.model_validate_json(choice.message.content or "")
            except ValidationError:
                continue
            return answer, Usage(self.name, spent)
        raise ModelUnavailable("The answer did not match the schema")

    def _send(self, prompt: str):
        system = f"{SYSTEM}\n\nAnswer with one JSON object that fits this JSON schema:\n{SCHEMA}"
        try:
            return self._client.chat.completions.create(
                model=self.name,
                max_tokens=32_000,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                reasoning_effort=self._effort,
            )
        except openai.APIStatusError as error:
            raise ModelUnavailable(PROBLEMS.get(error.status_code, str(error))) from error
        except openai.APIConnectionError as error:
            raise ModelUnavailable(str(error)) from error
