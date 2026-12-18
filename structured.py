"""Reliable structured (JSON) generation on top of any provider.

The model is shown the target JSON Schema, asked for JSON only, and its reply is parsed
into a pydantic model. On a parse or validation failure the error is fed back and the
model gets another attempt, which fixes the vast majority of malformed replies.
"""

from __future__ import annotations

import json
import re
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from amplora.exceptions import StructuredOutputError
from amplora.llm.base import LLMProvider, Message, Usage
from amplora.llm.schema import compact_schema_text, model_schema

T = TypeVar("T", bound=BaseModel)

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_json(text: str) -> Any:
    """Parse the first JSON value in ``text``, tolerating code fences and chatter."""
    text = text.strip()
    if not text:
        raise ValueError("empty response")
    fenced = _FENCE.search(text)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        end = text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("no JSON object found in response")


async def generate_structured(
    llm: LLMProvider,
    messages: list[Message],
    output_model: type[T],
    *,
    max_attempts: int = 3,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> tuple[T, Usage]:
    """Ask ``llm`` for output conforming to ``output_model`` and validate it."""
    schema = model_schema(output_model)
    instruction = Message.system(
        "Return ONLY a JSON object that validates against this JSON Schema. "
        "Do not wrap it in prose. Use British English unless told otherwise.\n"
        f"SCHEMA: {compact_schema_text(schema)}"
    )
    convo = [*messages, instruction]
    usage = Usage()
    last_error = "unknown error"
    for _ in range(max_attempts):
        response = await llm.chat(
            convo,
            json_mode=True,
            response_schema=schema,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        usage = usage + response.usage
        try:
            data = extract_json(response.content)
            return output_model.model_validate(data), usage
        except (ValueError, ValidationError) as exc:
            last_error = str(exc)[:800]
            convo = [
                *convo,
                Message.assistant(response.content[:4000]),
                Message.user(
                    "That reply did not validate. Fix it and return only the corrected JSON. "
                    f"Validation error: {last_error}"
                ),
            ]
    raise StructuredOutputError(
        f"{output_model.__name__}: no valid output after {max_attempts} attempts ({last_error})"
    )
