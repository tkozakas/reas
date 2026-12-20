import os
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from dotenv import load_dotenv
from openai import BadRequestError, OpenAI

if TYPE_CHECKING:
    from openai.types.chat import ChatCompletion, ChatCompletionMessageParam

    from reas.config import Settings

TRANSPORT_STATUSES = (408, 409, 429, 500, 502, 503, 504, 529)
TRANSPORT_ERROR_NAMES = ("RateLimit", "Connection", "Timeout", "Overloaded", "InternalServer")


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    key_name: str
    extra_body: dict[str, Any] = field(default_factory=dict)
    base_url_env: str = ""
    model_ids_env: str = ""


OPENROUTER = Provider(
    "openrouter",
    "https://openrouter.ai/api/v1",
    "OPENROUTER_API_KEY",
    extra_body={"usage": {"include": True}},
    base_url_env="OPENROUTER_BASE_URL",
    model_ids_env="OPENROUTER_MODEL_IDS",
)
# Fine-tuned models run on a Fireworks deployment, because serverless sampling of
# DeepSeek V4.1 Flash checkpoints does not respond.
FIREWORKS = Provider("fireworks", "https://api.fireworks.ai/inference/v1", "FIREWORKS_API_KEY")
# Existing run files record this name for replies from a non-default base URL.
CUSTOM_ENDPOINT_NAME = "gateway"
TUNED_ALIAS = "deepseek-v4.1-flash-pool-tuned"
TUNED_MODEL = "flash41-sft-pool"
DEFAULT_DEPLOYMENT = "flash41-eval-e"


@dataclass(frozen=True)
class Model:
    alias: str
    api_id: str
    display: str
    plot_key: str
    provider: Provider = OPENROUTER
    max_output_tokens: int | None = None
    extra_body: dict[str, Any] = field(default_factory=dict)
    # US dollars per million input and output tokens, for endpoints that report no cost.
    price_per_million: tuple[float, float] | None = None
    # Short name for figures and tables when the plot key reads poorly, e.g. "DeepSeek Flash".
    short: str = ""

    @property
    def label(self) -> str:
        return self.short or self.plot_key


MODELS = {
    "gemini-4-carbon": Model(
        "gemini-4-carbon",
        "google/gemini-4-carbon",
        "Gemini 4 Carbon",
        "Carbon",
        price_per_million=(2.0, 10.0),
    ),
    "kimi-k3": Model(
        "kimi-k3", "moonshotai/kimi-k3", "Kimi K3", "Kimi", price_per_million=(1.5, 7.5)
    ),
    "gemma-4-31b": Model(
        "gemma-4-31b",
        "google/gemma-4-31b-it",
        "Gemma 4 31B",
        "Gemma",
        price_per_million=(0.2, 0.4),
    ),
    # Fine-tuning runs on Fireworks, so the untuned model is served by the same host.
    "deepseek-v4.1-flash": Model(
        "deepseek-v4.1-flash",
        "deepseek/deepseek-v4.1-flash-1017",
        "DeepSeek V4.1 Flash",
        "Flash",
        extra_body={
            "provider": {"order": ["Fireworks"], "allow_fallbacks": False},
            "reasoning": {"enabled": True},
        },
        short="DeepSeek Flash",
    ),
    # The untuned model on Fireworks serverless Flex. Flex reports no cost, so the
    # OpenRouter list price of the same snapshot is used.
    "deepseek-v4.1-flash-flex": Model(
        "deepseek-v4.1-flash-flex",
        "accounts/fireworks/routers/deepseek-v4p1-flash-1017-flex",
        "DeepSeek V4.1 Flash",
        "FlashFlex",
        FIREWORKS,
        price_per_million=(0.15, 0.60),
        short="DeepSeek Flash",
    ),
    # Training answers only. This id pins no snapshot, so evaluation stays on snapshot 1017.
    "deepseek-v4.1-flash-unpinned": Model(
        "deepseek-v4.1-flash-unpinned",
        "deepseek/deepseek-v4.1-flash",
        "DeepSeek V4.1 Flash",
        "FlashUnpinned",
        price_per_million=(0.15, 0.60),
        short="DeepSeek Flash",
    ),
    TUNED_ALIAS: Model(
        TUNED_ALIAS,
        TUNED_MODEL,
        "DeepSeek V4.1 Flash tuned",
        "FlashPoolTuned",
        FIREWORKS,
        short="DeepSeek Flash tuned",
    ),
}


@dataclass
class Reply:
    text: str
    input_tokens: int
    output_tokens: int
    seconds: float
    cost_usd: float | None = None
    served_by: str | None = None
    reasoning: str | None = None
    finish_reason: str | None = None


class UpstreamError(RuntimeError):
    pass


class ContextLengthError(RuntimeError):
    pass


def require_key(settings: Settings, provider: Provider = OPENROUTER) -> str:
    load_dotenv(settings.env_path)
    key = os.environ.get(provider.key_name)
    if not key:
        raise SystemExit(
            f"Missing {provider.key_name}: set it in {settings.env_path} (see .env.example)."
        )
    return key


def resolve_model(name: str) -> Model:
    if name not in MODELS:
        raise SystemExit(f"Unknown model {name!r}. Known: {', '.join(MODELS)}.")
    return MODELS[name]


def is_transport_error(exc: Exception) -> bool:
    if isinstance(exc, UpstreamError):
        return True
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if isinstance(status, int) and status in TRANSPORT_STATUSES:
        return True
    return any(t in type(exc).__name__ for t in TRANSPORT_ERROR_NAMES)


def _cost_usd(r: ChatCompletion, model: Model) -> float | None:
    reported = getattr(r.usage, "cost", None) if r.usage else None
    if reported is not None or model.price_per_million is None or r.usage is None:
        return reported
    input_price, output_price = model.price_per_million
    return (r.usage.prompt_tokens * input_price + r.usage.completion_tokens * output_price) / 1e6


def _model_ids(provider: Provider) -> dict[str, str]:
    ids: dict[str, str] = {}
    spec = os.environ.get(provider.model_ids_env, "")
    for pair in filter(None, (p.strip() for p in spec.split(","))):
        alias, sep, api_id = pair.partition("=")
        if not sep:
            raise SystemExit(f"{provider.model_ids_env} takes alias=id pairs, got {pair!r}.")
        ids[alias.strip()] = api_id.strip()
    return ids


def _tuned_id() -> str | None:
    account = os.environ.get("FIREWORKS_ACCOUNT")
    if not account:
        return None
    deployment = os.environ.get("FIREWORKS_DEPLOYMENT") or DEFAULT_DEPLOYMENT
    return f"accounts/{account}/models/{TUNED_MODEL}#accounts/{account}/deployments/{deployment}"


class ChatClient:
    def __init__(self, provider: Provider, api_key: str, settings: Settings) -> None:
        base_url = os.environ.get(provider.base_url_env) or provider.base_url
        custom = base_url.rstrip("/") != provider.base_url
        self._provider = provider
        self._name = CUSTOM_ENDPOINT_NAME if custom else provider.name
        self._model_ids = _model_ids(provider)
        self._tuned_id = _tuned_id()
        self._settings = settings
        self._client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=settings.request_timeout,
            max_retries=0,
        )

    def _api_id(self, model: Model) -> str:
        if model.alias in self._model_ids:
            return self._model_ids[model.alias]
        if model.alias != TUNED_ALIAS:
            return model.api_id
        if self._tuned_id is None:
            raise SystemExit(
                f"{TUNED_ALIAS} needs FIREWORKS_ACCOUNT: set it in {self._settings.env_path}"
                " (see .env.example)."
            )
        return self._tuned_id

    def _call(self, model: Model, system: str, user: str) -> Reply:
        messages: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        start = time.monotonic()
        try:
            r = self._client.chat.completions.create(
                model=self._api_id(model),
                messages=messages,
                max_tokens=model.max_output_tokens or self._settings.max_output_tokens,
                extra_body={**self._provider.extra_body, **model.extra_body} or None,
            )
        except BadRequestError as exc:
            if "maximum context length" in str(exc):
                raise ContextLengthError(str(exc)) from exc
            raise
        seconds = time.monotonic() - start
        # OpenRouter reports upstream failures inside a 200 response.
        error = getattr(r, "error", None)
        if error or not r.choices:
            raise UpstreamError(f"{self._name} returned no choices: {error}")
        usage = r.usage
        message = r.choices[0].message
        return Reply(
            text=message.content or "",
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            seconds=seconds,
            cost_usd=_cost_usd(r, model),
            served_by=getattr(r, "provider", None) or self._name,
            reasoning=getattr(message, "reasoning", None)
            or getattr(message, "reasoning_text", None)
            or getattr(message, "reasoning_content", None),
            finish_reason=r.choices[0].finish_reason,
        )

    def generate(self, model: Model, system: str, user: str) -> Reply:
        start = time.monotonic()
        retries = self._settings.transport_retries
        for attempt in range(retries + 1):
            try:
                reply = self._call(model, system, user)
            except Exception as exc:
                if attempt == retries or not is_transport_error(exc):
                    raise
                time.sleep(2 ** (attempt + 1))
            else:
                reply.seconds = time.monotonic() - start
                return reply
        raise AssertionError("unreachable")
