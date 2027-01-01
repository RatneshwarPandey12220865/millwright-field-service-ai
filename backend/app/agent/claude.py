import anthropic
from pydantic import ValidationError

from app.agent.model import Case, Diagnosis, ModelUnavailable, Usage
from app.agent.prompt import SYSTEM, prompt_for
from app.config import get_settings
from app.library import Section

PRICES = {"claude-opus-5-6": (4.0, 20.0)}  # USD per million tokens (input, output)


class ClaudeDiagnoser:
    def __init__(self) -> None:
        settings = get_settings()
        self.name = settings.claude_model
        self._effort = settings.claude_effort
        self._client = anthropic.Anthropic(timeout=90.0)

    def diagnose(
        self, case: Case, sections: list[Section], feedback: list[str]
    ) -> tuple[Diagnosis, Usage]:
        try:
            response = self._client.beta.messages.parse(
                model=self.name,
                max_tokens=16_000,
                system=SYSTEM,
                messages=[{"role": "user", "content": prompt_for(case, sections, feedback)}],
                output_config={"effort": self._effort},
                output_format=Diagnosis,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except (anthropic.APIError, ValidationError) as error:
            raise ModelUnavailable(str(error)) from error
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise ModelUnavailable(f"No usable answer ({response.stop_reason})")
        per_input, per_output = PRICES.get(response.model, PRICES["claude-opus-5-6"])
        used = response.usage
        cost = (used.input_tokens * per_input + used.output_tokens * per_output) / 1_000_000
        return response.parsed_output, Usage(response.model, cost)
