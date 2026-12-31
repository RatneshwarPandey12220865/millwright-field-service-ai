from types import SimpleNamespace

import pytest

from app.agent.claude import ClaudeDiagnoser
from app.agent.graph import diagnose
from app.agent.model import ModelUnavailable
from app.agent.offline import OfflineDiagnoser
from tests.test_agent import BEARING


@pytest.fixture
def claude(monkeypatch):
    """The real provider with the network call replaced."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-key")
    diagnoser, sent = ClaudeDiagnoser(), []

    def parse(**request):
        sent.append(request)
        answer = diagnose(BEARING, OfflineDiagnoser()).diagnosis
        usage = SimpleNamespace(input_tokens=2000, output_tokens=500)
        return SimpleNamespace(
            stop_reason=diagnoser.stop_reason,
            parsed_output=answer,
            model="claude-opus-5-6",
            usage=usage,
        )

    diagnoser.stop_reason = "end_turn"
    monkeypatch.setattr(diagnoser._client.beta.messages, "parse", parse)
    return diagnoser, sent


def test_request_holds_readings_and_manual(claude):
    diagnoser, sent = claude
    outcome = diagnose(BEARING, diagnoser)
    prompt = sent[0]["messages"][0]["content"]
    assert "Vibration rises: 5 mm/s, 2 expected at this load" in prompt
    assert '<section id="cp40#bearing-wear"' in prompt
    assert "sc75" not in prompt  # only this machine's manual
    assert outcome.cost_usd == pytest.approx(0.018)


@pytest.mark.parametrize("reason", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_an_unfinished_answer_is_not_used(claude, reason):
    diagnoser, _ = claude
    diagnoser.stop_reason = reason
    with pytest.raises(ModelUnavailable, match=reason):
        diagnose(BEARING, diagnoser)
