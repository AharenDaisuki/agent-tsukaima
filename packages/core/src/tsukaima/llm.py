"""OpenAI-compatible chat client used by the planning agents."""

from __future__ import annotations

import json
import logging
import os
from typing import Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel, ValidationError

from tsukaima.base import ContractError

logger = logging.getLogger(__name__)

BASE_URL_ENV = "OPENAI_BASE_URL"
API_KEY_ENV = "OPENAI_API_KEY"
MODEL_ENV = "OPENAI_MODEL"
FAKE_BACKEND = "fake"
BACKEND_ENV = "TSUKAIMA_LLM_BACKEND"
REQUEST_TIMEOUT_SEC = 120
JSON_OBJECT = {"type": "json_object"}

T = TypeVar("T", bound=BaseModel)


@runtime_checkable
class ChatModel(Protocol):
    """A model that returns one structured object."""

    def complete(self, *, system: str, user: str, schema: type[T]) -> T: ...


class OpenAIChatModel:
    """Call an OpenAI-compatible endpoint and parse the reply as `schema`."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
    ):
        self.base_url = (base_url or os.environ.get(BASE_URL_ENV) or "").strip()
        self.api_key = (api_key or os.environ.get(API_KEY_ENV) or "").strip()
        self.model = (model or os.environ.get(MODEL_ENV) or "").strip()
        if not self.base_url or not self.api_key or not self.model:
            raise ContractError(
                f"set {BASE_URL_ENV}, {API_KEY_ENV}, and {MODEL_ENV} before calling a model"
            )

    def complete(self, *, system: str, user: str, schema: type[T]) -> T:
        from openai import OpenAI

        client = OpenAI(base_url=self.base_url, api_key=self.api_key, timeout=REQUEST_TIMEOUT_SEC)
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        try:
            text = self._complete_schema(client, messages, schema)
        except Exception as exc:
            logger.info("structured schema request failed; retrying with JSON object mode")
            logger.debug("schema request error: %s", type(exc).__name__)
            text = self._complete_json(client, messages)
        return _parse(text, schema)

    def _complete_schema(self, client, messages: list[dict[str, str]], schema: type[T]) -> str:
        response = client.chat.completions.create(
            model=self.model,
            messages=messages,
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": schema.__name__,
                    "schema": schema.model_json_schema(),
                    "strict": False,
                },
            },
        )
        return _content(response)

    def _complete_json(self, client, messages: list[dict[str, str]]) -> str:
        response = client.chat.completions.create(
            model=self.model,
            messages=messages,
            response_format=JSON_OBJECT,
        )
        return _content(response)


def load_chat_model() -> ChatModel:
    """Return the configured chat model. Tests may set `TSUKAIMA_LLM_BACKEND=fake`."""
    backend = (os.environ.get(BACKEND_ENV) or "").strip()
    if backend == FAKE_BACKEND:
        raise ContractError("the fake chat model must be injected by the caller")
    return OpenAIChatModel()


def _content(response) -> str:
    choice = response.choices[0].message
    text = (choice.content or "").strip()
    if not text:
        raise ContractError("the model returned an empty reply")
    return text


def _parse[T: BaseModel](text: str, schema: type[T]) -> T:
    payload = _extract_json(text)
    try:
        return schema.model_validate(payload)
    except ValidationError as exc:
        raise ContractError(f"model output does not match {schema.__name__}: {exc}") from exc


def _extract_json(text: str) -> object:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise ContractError("model output is not JSON") from None
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ContractError("model output is not JSON") from exc
