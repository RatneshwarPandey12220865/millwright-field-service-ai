import json

import httpx2
import pytest

from app.agent.deepseek import DeepSeekDiagnoser
from app.agent.graph import diagnose
from app.agent.model import ModelUnavailable
from app.agent.offline import OfflineDiagnoser
from app.config import Settings, get_settings
from tests.test_agent import BEARING


def completion(content, finish_reason="stop"):
    message = {"role": "assistant", "content": content, "reasoning_content": "Hm."}
    return {
        "id": "1",
        "object": "chat.completion",
        "created": 0,
        "model": "deepseek-flash",
        "choices": [{"index": 0, "finish_reason": finish_reason, "message": message}],
        "usage": {
            "prompt_tokens": 3000,
            "completion_tokens": 500,
            "total_tokens": 3500,
            "prompt_cache_hit_tokens": 1000,
            "prompt_cache_miss_tokens": 2000,
        },
    }


@pytest.fixture
def good():
    return diagnose(BEARING, OfflineDiagnoser()).diagnosis.model_dump_json()


@pytest.fixture
def deepseek(monkeypatch):
    """The real client, talking to a stand-in for the server."""
    monkeypatch.setenv("DEEPSEEK_API_KEY", "not-a-key")
    get_settings.cache_clear()
    diagnoser, answers, sent = DeepSeekDiagnoser(), [], []

    def serve(request):
        assert request.url == "https://api.deepseek.com/chat/completions"
        assert request.headers["authorization"] == "Bearer not-a-key"
        sent.append(json.loads(request.content))
        status, body = answers.pop(0)
        return httpx2.Response(status, json=body)

    diagnoser._client = diagnoser._client.with_options(
        max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(serve))
    )
    yield diagnoser, answers, sent
    get_settings.cache_clear()


def test_request_and_price(deepseek, good):
    diagnoser, answers, sent = deepseek
    answers.append((200, completion(good)))
    outcome = diagnose(BEARING, diagnoser)
    assert outcome.diagnosis.fault == "cp40#bearing-wear"
    assert outcome.model == "deepseek-flash"
    assert outcome.cost_usd == pytest.approx(0.0006 + 0.000006 + 0.0006)

    [request] = sent
    system, question = request["messages"]
    assert '"ruled_out"' in system["content"] and "JSON" in system["content"]
    assert "Vibration rises: 5 mm/s, 2 expected at this load" in question["content"]
    assert "sc75" not in question["content"]  # only this machine's manual
    assert request["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize("misfit", ["    ", "{}", "Sure! Here it is", None])
def test_a_misfit_is_asked_for_once_more(deepseek, good, misfit):
    diagnoser, answers, sent = deepseek
    answers += [(200, completion(misfit)), (200, completion(good))]
    assert diagnose(BEARING, diagnoser).cost_usd == pytest.approx(2 * 0.001206)
    assert len(sent) == 2

    answers += [(200, completion(misfit)), (200, completion(misfit))]
    with pytest.raises(ModelUnavailable, match="schema"):
        diagnose(BEARING, diagnoser)


def test_an_invented_quote_goes_back_with_the_reason(deepseek, good):
    diagnoser, answers, sent = deepseek
    invented = json.loads(good)
    invented["evidence"][0]["quote"] = "Replace the flux capacitor"
    answers += [(200, completion(json.dumps(invented))), (200, completion(good))]
    diagnose(BEARING, diagnoser)
    assert '"Replace the flux capacitor" is not in' in sent[1]["messages"][1]["content"]


@pytest.mark.parametrize("reason", ["length", "content_filter", "insufficient_system_resource"])
def test_an_unfinished_answer_is_not_used(deepseek, good, reason):
    diagnoser, answers, _ = deepseek
    answers.append((200, completion(good, reason)))
    with pytest.raises(ModelUnavailable, match=reason):
        diagnose(BEARING, diagnoser)


@pytest.mark.parametrize(
    ("status", "words"),
    [(401, "does not accept the API key"), (402, "no credit left"), (503, "503")],
)
def test_errors(deepseek, status, words):
    diagnoser, answers, _ = deepseek
    answers.append((status, {"error": {"message": "no"}}))
    with pytest.raises(ModelUnavailable, match=words):
        diagnose(BEARING, diagnoser)


def test_choice_of_provider(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "MILLWRIGHT_LLM_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    assert Settings(_env_file=None).provider == "offline"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a")
    assert Settings(_env_file=None).provider == "claude"
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-hidden")
    settings = Settings(_env_file=None)
    assert settings.provider == "deepseek"
    assert "sk-hidden" not in repr(settings)


def test_an_openai_key_is_never_sent_to_deepseek(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "for-somebody-else")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        DeepSeekDiagnoser()
    get_settings.cache_clear()
