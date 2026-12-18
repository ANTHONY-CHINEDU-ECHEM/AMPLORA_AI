"""JSON Schema helpers shared by tool specs, providers and structured output."""

from __future__ import annotations

import copy
from typing import Any

from pydantic import BaseModel

# Keys Gemini's OpenAPI-subset schema dialect rejects.
_GEMINI_UNSUPPORTED = {
    "$schema",
    "$defs",
    "definitions",
    "additionalProperties",
    "title",
    "default",
    "examples",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "const",
}


def inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of ``schema`` with every local ``$ref`` replaced by its definition.

    Pydantic emits ``$defs`` + ``$ref`` for nested models; several providers (and small
    local models) handle a flat schema far more reliably.
    """
    root = copy.deepcopy(schema)
    defs: dict[str, Any] = {**root.pop("$defs", {}), **root.pop("definitions", {})}

    def resolve(node: Any, seen: frozenset[str]) -> Any:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str) and ref.startswith("#/"):
                key = ref.split("/")[-1]
                if key in seen or key not in defs:
                    return {"type": "object"}
                merged = {**defs[key], **{k: v for k, v in node.items() if k != "$ref"}}
                return resolve(merged, seen | {key})
            return {k: resolve(v, seen) for k, v in node.items()}
        if isinstance(node, list):
            return [resolve(item, seen) for item in node]
        return node

    resolved: dict[str, Any] = resolve(root, frozenset())
    return resolved


def model_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Flat JSON Schema for a pydantic model, suitable for tool parameters."""
    schema = inline_refs(model.model_json_schema())
    schema.pop("title", None)
    schema.setdefault("type", "object")
    schema.setdefault("properties", {})
    return schema


def sanitize_for_gemini(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert a JSON Schema into the subset accepted by Gemini function declarations."""

    def clean(node: Any) -> Any:
        if isinstance(node, list):
            return [clean(n) for n in node]
        if not isinstance(node, dict):
            return node
        node = {k: v for k, v in node.items() if k not in _GEMINI_UNSUPPORTED}
        # Optional[X] is emitted as anyOf [X, null]; Gemini wants X + nullable.
        any_of = node.pop("anyOf", None)
        if isinstance(any_of, list):
            non_null = [s for s in any_of if not (isinstance(s, dict) and s.get("type") == "null")]
            if len(non_null) == 1:
                merged = {**clean(non_null[0]), **node}
                if len(non_null) != len(any_of):
                    merged["nullable"] = True
                return merged
            node["anyOf"] = [clean(s) for s in non_null]
        if "properties" in node:
            node["properties"] = {k: clean(v) for k, v in node["properties"].items()}
        if "items" in node:
            node["items"] = clean(node["items"])
        if node.get("type") == "object" and not node.get("properties"):
            node.pop("required", None)
        return node

    result: dict[str, Any] = clean(inline_refs(schema))
    return result


def compact_schema_text(schema: dict[str, Any]) -> str:
    """A short, model-friendly rendering of a schema to embed in prompts."""
    import json

    return json.dumps(inline_refs(schema), separators=(",", ":"))
