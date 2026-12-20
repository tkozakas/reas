from dataclasses import dataclass
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest

from reas.llm import MODELS, ChatClient
from reas.llm.client import FIREWORKS, OPENROUTER, TUNED_ALIAS, Provider

if TYPE_CHECKING:
    from reas.config import Settings

ENV_NAMES = (
    "OPENROUTER_BASE_URL",
    "OPENROUTER_MODEL_IDS",
    "FIREWORKS_ACCOUNT",
    "FIREWORKS_DEPLOYMENT",
)


@dataclass(frozen=True)
class Case:
    env: dict[str, str]
    provider: Provider
    alias: str
    url: str
    api_id: str
    served_by: str


CASES = [
    Case(
        {},
        OPENROUTER,
        "gemini-4-carbon",
        "https://openrouter.ai/api/v1",
        "google/gemini-4-carbon",
        "openrouter",
    ),
    Case(
        {
            "OPENROUTER_BASE_URL": "https://models.example/v1",
            "OPENROUTER_MODEL_IDS": "kimi-k3=k3, gemini-4-carbon=gemini-4-carbon",
        },
        OPENROUTER,
        "gemini-4-carbon",
        "https://models.example/v1",
        "gemini-4-carbon",
        "gateway",
    ),
    Case(
        {"FIREWORKS_ACCOUNT": "acme", "FIREWORKS_DEPLOYMENT": "eval-1"},
        FIREWORKS,
        TUNED_ALIAS,
        "https://api.fireworks.ai/inference/v1",
        "accounts/acme/models/flash41-sft-pool#accounts/acme/deployments/eval-1",
        "fireworks",
    ),
]


def _fake_openai(calls: list[tuple[str, str]]) -> Any:
    def fake_openai(*, base_url: str, **_kwargs: Any) -> SimpleNamespace:
        def create(*, model: str, **_kwargs: Any) -> SimpleNamespace:
            calls.append((base_url, model))
            choice = SimpleNamespace(message=SimpleNamespace(content="{}"), finish_reason="stop")
            return SimpleNamespace(choices=[choice], usage=None)

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    return fake_openai


def _set_env(monkeypatch: pytest.MonkeyPatch, env: dict[str, str]) -> None:
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)


@pytest.mark.parametrize("case", CASES)
def test_base_url_and_model_ids_come_from_the_environment(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, case: Case
) -> None:
    calls: list[tuple[str, str]] = []
    _set_env(monkeypatch, case.env)
    monkeypatch.setattr("reas.llm.client.OpenAI", _fake_openai(calls))
    reply = ChatClient(case.provider, "key", settings).generate(MODELS[case.alias], "s", "u")
    assert calls == [(case.url, case.api_id)]
    assert reply.served_by == case.served_by


def test_tuned_alias_without_account_stops(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, str]] = []
    _set_env(monkeypatch, {"FIREWORKS_DEPLOYMENT": "eval-1"})
    monkeypatch.setattr("reas.llm.client.OpenAI", _fake_openai(calls))
    client = ChatClient(FIREWORKS, "key", settings)
    with pytest.raises(SystemExit, match="FIREWORKS_ACCOUNT"):
        client.generate(MODELS[TUNED_ALIAS], "s", "u")
    assert calls == []
