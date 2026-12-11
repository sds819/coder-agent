"""Model backends: the calls to the model, their retries and their cache control."""

import logging
from collections.abc import Iterator
from functools import cache, cached_property
from typing import Any

from coderagent_models.cache_control import CACHE_BREAKPOINT, set_cache_control
from coderagent_models.call import check_reserved
from coderagent_models.litellm import litellm_loaded, litellm_module
from coderagent_models.litellm_config import resolve as resolve_alias
from coderagent_models.prices import known as price_known
from coderagent_models.provider import normalize, provider_of
from coderagent_models.reasoning import translate
from coderagent_models.retry import retry
from coderagent_models.streaming import ModelEvent, ToolCallAccumulator, message_from_events

logger = logging.getLogger("coderagent_models.backend")

AUTH_HINTS = ("api key", "apikey", "invalid token", "unauthorized", "authentication", "no api key")
"""What a provider says when the key is the problem and not the server."""


def is_auth_error(error: Exception) -> bool:
    """Whether the error says that the key is wrong.

    A relay station without a key answers with a 500, and a 500 is worth
    retrying. This one is not: the key will not become good by waiting.
    """
    text = str(error).lower()
    return any(hint in text for hint in AUTH_HINTS)


@cache
def _warn_about_the_price(model: str, message: str) -> None:
    """Say that the price of a model is missing, once and not on every call.

    A model that has no price has no cost: the budget of such a model is
    `agent.token_limit`, and the money never moves.
    """
    logger.warning("Could not calculate cost for model %s: %s", model, message)


def has_price(model: str) -> bool:
    """Whether litellm knows the price of the model.

    A model without a price spends no money: its cost is unknown, not zero.

    The table of the prices is read from the file of litellm, so that the
    answer does not cost the seconds that the import of litellm costs.
    """
    if price_known(model):
        return True
    return _price_from_litellm(model)


@cache
def _price_from_litellm(model: str) -> bool:
    """What litellm says about the price of the model.

    litellm is asked only when it is loaded: the import takes seconds, and the
    money is of no use before the first call.
    """
    if not litellm_loaded():
        return False
    try:
        litellm_module().cost_calculator.cost_per_token(model=model, prompt_tokens=0, completion_tokens=0)
        return True
    except Exception:
        return False


def priced_name(model_name: str, litellm_config: str = "") -> str:
    """The name of the model, with the alias of the config file resolved.

    litellm knows the price of the real model, not the price of its alias.
    """
    return resolve_alias(litellm_config, model_name)[0] if litellm_config else model_name


def _cache_control_for(model_name: str, asked: str | None) -> str | None:
    """The cache marks of a model.

    The models of Anthropic keep their prompts: the marks cost nothing there
    and the prompt is read from the cache in the next request. The other
    providers get the marks when the user asks for them.
    """
    if asked:
        return asked
    return "default_end" if provider_of(model_name) == "anthropic" else None


class LiteLLMBackend:
    """Calls `litellm.completion` and normalizes the response."""

    @cached_property
    def abort_exceptions(self) -> list[type[Exception]]:
        """The errors that no retry can fix."""
        exceptions = litellm_module().exceptions
        return [
            exceptions.UnsupportedParamsError,
            exceptions.NotFoundError,
            exceptions.PermissionDeniedError,
            exceptions.ContextWindowExceededError,
            exceptions.AuthenticationError,
            exceptions.BadRequestError,
            KeyboardInterrupt,
        ]

    def __init__(
        self,
        model_name: str,
        *,
        model_kwargs: dict[str, Any] | None = None,
        set_cache_control: str | None = None,
        litellm_config: str = "",
        reasoning_effort: str = "",
        max_retries: int = 0,
        api_key: str = "",
        api_base: str = "",
    ) -> None:
        """The name may be an alias of the model list of a litellm config file."""
        self.alias = model_name
        """The name the user wrote. The capabilities of a model are said about this name."""
        name, params = resolve_alias(litellm_config, model_name) if litellm_config else (model_name, {})
        merged = params | (model_kwargs or {})
        check_reserved(merged)
        """The parameters of the call belong to the agent: a user may not set them."""
        if api_key:
            merged["api_key"] = api_key
            """The key has a field of its own: it wins over the one of `model_kwargs`."""
        if api_base:
            merged["api_base"] = api_base
            """The address has a field of its own: it wins over the one of `model_kwargs`."""
        self.model_kwargs = merged
        self.model_name = normalize(name, str(merged.get("api_base") or ""))
        """The name litellm is called with: the provider is in front of the model."""
        if reasoning_effort:
            """The thinking budget, in the words of the provider of this model."""
            for key, value in translate(self.model_name, reasoning_effort).items():
                self.model_kwargs.setdefault(key, value)
                """What the user wrote in `model_kwargs` wins over the level."""
        self.set_cache_control = _cache_control_for(self.model_name, set_cache_control)
        """The cache marks of the request. The models of Anthropic cache their
        prompts; the other providers get the marks when the user asks for them."""
        self.max_retries = max_retries
        """How many times a call is tried at most. 0 lets the retry decide."""

    @cached_property
    def priced(self) -> bool:
        """False when the model has no price. The cost of such a model is unknown, not zero.

        The price is looked up when it is asked for: the table of the prices is
        read from the disk, and the money is of no use before the first call.
        """
        return has_price(self.model_name)

    def query(self, messages: list[dict], tools: list[dict] | None = None, **kwargs) -> dict:
        return message_from_events(self.query_stream(messages, tools=tools, **kwargs))

    def query_stream(self, messages: list[dict], tools: list[dict] | None = None, **kwargs) -> Iterator[ModelEvent]:
        """The answer as it arrives: text, reasoning and tool call fragments."""
        prepared = set_cache_control(
            [{k: v for k, v in message.items() if k not in ("extra", CACHE_BREAKPOINT)} for message in messages],
            mode=self.set_cache_control,
            breakpoints=[index for index, message in enumerate(messages) if message.get(CACHE_BREAKPOINT)],
        )
        call_kwargs = self.model_kwargs | kwargs
        if tools:
            call_kwargs["tools"] = tools
        call_kwargs["stream"] = True
        call_kwargs.setdefault("stream_options", {"include_usage": True})
        yield from self._events(self._open_stream(prepared, call_kwargs))

    def get_template_vars(self) -> dict[str, Any]:
        return {"model_name": self.model_name, **self.model_kwargs}

    def _open_stream(self, messages: list[dict], call_kwargs: dict):
        litellm = litellm_module()
        for attempt in retry(logger=logger, abort_exceptions=self.abort_exceptions, attempts=self.max_retries):
            with attempt:
                try:
                    return litellm.completion(model=self.model_name, messages=messages, **call_kwargs)
                except litellm.exceptions.InternalServerError as e:
                    if is_auth_error(e):
                        """The key is wrong. Retrying only makes the user wait longer."""
                        raise litellm.exceptions.AuthenticationError(
                            str(e), getattr(e, "llm_provider", "") or "", self.model_name
                        ) from e
                    raise
        raise RuntimeError("the retry loop ended without a response")

    def _events(self, response) -> Iterator[ModelEvent]:
        accumulator = ToolCallAccumulator()
        for chunk in response:
            delta = self._delta(chunk)
            if delta is not None:
                reasoning = self._field(delta, "reasoning_content") or self._field(delta, "reasoning")
                if reasoning:
                    yield ModelEvent(type="reasoning", content=reasoning)
                text = self._field(delta, "content")
                if text:
                    yield ModelEvent(type="text", content=text)
                for fragment in self._tool_call_fragments(delta):
                    accumulator.feed(fragment)
                    yield ModelEvent(type="tool_call_delta", raw=fragment)
            usage = self._field(chunk, "usage")
            if usage:
                yield ModelEvent(type="usage", cost=self._stream_cost(usage), raw={"usage": usage})
        for call in accumulator.finish():
            yield ModelEvent(type="tool_call_done", tool_call=call)

    @staticmethod
    def _delta(chunk) -> Any:
        choices = getattr(chunk, "choices", None) or []
        return getattr(choices[0], "delta", None) if choices else None

    @staticmethod
    def _field(obj, name: str):
        value = getattr(obj, name, None)
        if value is None and isinstance(obj, dict):
            value = obj.get(name)
        return value

    @staticmethod
    def _tool_call_fragments(delta) -> list[dict]:
        fragments = []
        for call in getattr(delta, "tool_calls", None) or []:
            if isinstance(call, dict):
                fragments.append(call)
            elif hasattr(call, "model_dump"):
                fragments.append(call.model_dump())
            else:  # pragma: no cover - providers always give one of the two
                function = getattr(call, "function", None)
                fragments.append(
                    {
                        "index": getattr(call, "index", 0),
                        "id": getattr(call, "id", "") or "",
                        "function": {
                            "name": getattr(function, "name", "") or "",
                            "arguments": getattr(function, "arguments", "") or "",
                        },
                    }
                )
        return fragments

    def _stream_cost(self, usage) -> float:
        prompt = int(self._field(usage, "prompt_tokens") or 0)
        completion = int(self._field(usage, "completion_tokens") or 0)
        try:
            prompt_cost, completion_cost = litellm_module().cost_calculator.cost_per_token(
                model=self.model_name, prompt_tokens=prompt, completion_tokens=completion
            )
            self.priced = True
            """The provider knows the price: the table of the prices did not have it."""
            return float(prompt_cost) + float(completion_cost)
        except Exception as e:
            self.priced = False
            _warn_about_the_price(self.model_name, str(e))
            return 0.0
