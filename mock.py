"""A deterministic, offline provider.

``MockProvider`` lets Amplora run end to end with no API keys: demos, CI, the dashboard
screenshots and the test suite all use it. It is not a toy echo; it

* synthesises JSON that satisfies any requested schema, with field-aware marketing copy,
* selects the most relevant tool for a goal and fills its arguments from the schema, and
* writes a closing summary once tool results are available.

Output is a pure function of the input, so tests are reproducible.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta
from typing import Any, ClassVar

from amplora.llm.base import LLMProvider, LLMResponse, Message, Role, ToolCall, ToolSpec, Usage
from amplora.llm.schema import inline_refs

_STOPWORDS = {
    "a",
    "an",
    "and",
    "the",
    "for",
    "of",
    "to",
    "in",
    "on",
    "with",
    "our",
    "my",
    "your",
    "please",
    "write",
    "create",
    "make",
    "generate",
    "plan",
    "build",
    "draft",
    "about",
    "me",
    "us",
    "we",
    "i",
    "is",
    "are",
    "be",
    "that",
    "this",
    "it",
    "as",
    "by",
    "from",
    "can",
    "you",
    "new",
    "some",
    "into",
    "at",
    "or",
    "do",
    "need",
    "want",
    "help",
    "return",
    "json",
    "respond",
    "using",
    "use",
    "based",
    "following",
    "given",
}

_HEADLINE_PATTERNS = (
    "{t}: the practical guide",
    "Why {t} matters now",
    "{t}, made simple",
    "How leading teams win with {t}",
    "The {t} playbook",
    "{t} without the guesswork",
    "Your next step in {t}",
)
_SENTENCE_PATTERNS = (
    "{T} helps your audience move from interest to action with less friction.",
    "Lead with the outcome customers care about, then show how {t} delivers it.",
    "Use proof points, such as customer results, to make {t} credible and specific.",
    "Keep the message focused on one clear benefit and one clear next step.",
    "Measure engagement weekly and refine the {t} message based on what converts.",
)
_KEYWORD_MODIFIERS = (
    "",
    "best",
    "how to",
    "for beginners",
    "near me",
    "pricing",
    "vs alternatives",
    "examples",
    "guide",
    "tools",
    "strategy",
    "checklist",
)


def _digest(text: str) -> int:
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


def extract_topic(text: str, max_words: int = 4) -> str:
    """Pull a short topic phrase out of free text (``Topic:`` lines win)."""
    explicit = re.search(r"(?im)^\s*(?:topic|subject|product|keyword|goal)\s*:\s*(.+)$", text)
    source = explicit.group(1) if explicit else text
    words = re.findall(r"[A-Za-z][A-Za-z0-9'&+]*", source)
    kept = [w for w in words if w.lower() not in _STOPWORDS]
    phrase = " ".join(kept[:max_words]).strip()
    return phrase or "your offer"


class _Synth:
    """Schema-driven value synthesiser."""

    def __init__(self, topic: str, seed: int, payload: str | None = None, context: str = "") -> None:
        self.context = context.lower()
        self.topic = topic
        self.payload = payload
        self.seed = seed
        self.counter = 0

    def _pick(self, options: tuple[str, ...]) -> str:
        self.counter += 1
        return options[(self.seed + self.counter) % len(options)]

    def string(self, field: str, schema: dict[str, Any]) -> str:
        f = field.lower()
        t = self.topic
        if schema.get("enum"):
            mentioned = [v for v in schema["enum"] if re.search(rf"\b{re.escape(str(v).lower())}\b", self.context)]
            if mentioned:
                return str(mentioned[0])
            return str(schema["enum"][(self.seed + self.counter) % len(schema["enum"])])
        fmt = schema.get("format")
        if fmt == "date" or f.endswith("date") or f in {"start", "end", "day"}:
            return (date.today() + timedelta(days=self.counter % 14)).isoformat()
        if fmt == "date-time":
            return f"{date.today().isoformat()}T09:00:00Z"
        if fmt in {"uri", "url"} or "url" in f or "link" in f:
            return f"https://example.com/{_slug(t)}"
        if "email" in f and "body" not in f:
            return "hello@example.com"
        if "hashtag" in f:
            return "#" + "".join(w.capitalize() for w in t.split()[:2])
        if f in {"time", "post_time", "send_time"}:
            return ("09:00", "12:30", "17:45")[self.counter % 3]
        if "cta" in f or "call_to_action" in f or f == "action":
            return self._pick(("Get started today", "Book a demo", "Download the guide"))
        if self.payload and f in {"text", "message", "content"}:
            return self.payload
        if f in {"topic", "product", "seed", "page_topic", "asset", "subject_area", "theme"}:
            return t[0].upper() + t[1:]
        if "keyword" in f or f in {"query", "term"}:
            mod = self._pick(_KEYWORD_MODIFIERS)
            return f"{mod} {t.lower()}".strip() if mod in {"how to", "best"} else (f"{t.lower()} {mod}".strip())
        if any(k in f for k in ("markdown", "article", "html_body", "body_markdown")):
            return self.article()
        if any(k in f for k in ("headline", "title", "subject", "name", "hook", "angle")):
            value = self._pick(_HEADLINE_PATTERNS).format(t=t, T=t.capitalize())
            return value[0].upper() + value[1:]
        if any(
            k in f
            for k in (
                "body",
                "content",
                "text",
                "description",
                "summary",
                "copy",
                "message",
                "rationale",
                "insight",
                "reason",
                "answer",
                "detail",
                "note",
                "preheader",
                "pain",
                "goal",
                "objection",
                "value",
                "positioning",
                "hypothesis",
                "caption",
            )
        ):
            first = self._pick(_SENTENCE_PATTERNS).format(t=t, T=t.capitalize())
            second = self._pick(_SENTENCE_PATTERNS).format(t=t, T=t.capitalize())
            return f"{first} {second}"
        return f"{t.capitalize()} {field.replace('_', ' ')}".strip()

    def article(self) -> str:
        t = self.topic
        return (
            f"# {t.capitalize()}: a practical guide\n\n"
            f"{t.capitalize()} works best when it starts with a clear customer problem.\n\n"
            f"## Why {t} matters\n\n"
            "Buyers compare options quickly. Clear, specific value wins attention.\n\n"
            f"## How to get started with {t}\n\n"
            "1. Define the single outcome you want.\n"
            "2. Pick one channel and one metric.\n"
            "3. Ship, measure, and improve every week.\n\n"
            "## Next steps\n\n"
            "Start small, prove the result, then scale what works.\n"
        )

    def value(self, field: str, schema: dict[str, Any]) -> Any:
        self.counter += 1
        if "default" in schema and schema["default"] is not None and field != "root":
            return schema["default"]
        if "anyOf" in schema:
            options = [s for s in schema["anyOf"] if s.get("type") != "null"]
            return self.value(field, options[0]) if options else None
        kind = schema.get("type")
        if isinstance(kind, list):
            kind = next((k for k in kind if k != "null"), "string")
        if "enum" in schema and kind is None:
            kind = "string"
        if kind == "object" or "properties" in schema:
            props: dict[str, Any] = schema.get("properties", {})
            return {name: self.value(name, sub) for name, sub in props.items()}
        if kind == "array":
            items = schema.get("items", {"type": "string"})
            lo = int(schema.get("minItems", 0))
            hi = int(schema.get("maxItems", 3))
            count = max(lo, min(3, hi))
            singular = field[:-1] if field.endswith("s") else field
            return [self.value(singular, items) for _ in range(count)]
        if kind == "integer":
            lo = int(schema.get("minimum", 1))
            hi = int(schema.get("maximum", max(lo, 10)))
            return max(lo, min(hi, lo + (self.seed + self.counter) % max(1, hi - lo + 1)))
        if kind == "number":
            low = float(schema.get("minimum", 0.0))
            high = float(schema.get("maximum", 1.0 if low == 0 else low * 2))
            return round(low + (high - low) * 0.6, 3)
        if kind == "boolean":
            return True
        value = self.string(field, schema)
        max_len = schema.get("maxLength")
        if isinstance(max_len, int) and len(value) > max_len:
            value = value[:max_len].rsplit(" ", 1)[0] or value[:max_len]
        min_len = schema.get("minLength")
        if isinstance(min_len, int) and len(value) < min_len:
            value = value.ljust(min_len, ".")
        return value


def synthesize(schema: dict[str, Any], context: str) -> Any:
    """Produce a value satisfying ``schema`` (best effort) using ``context`` for wording."""
    resolved = inline_refs(schema)
    payload = None
    if ":" in context and not re.search(r"(?im)^\s*\w+\s*:", context):
        after = context.split(":", 1)[1].strip()
        payload = after[:1].upper() + after[1:] if after else None
    synth = _Synth(extract_topic(context), _digest(context), payload, context)
    return synth.value("root", resolved)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "page"


_RANK_STOPWORDS = _STOPWORDS - {"write", "create", "make", "generate", "plan", "build", "draft"}
_OUTBOUND_VERBS = {"publish", "send", "schedule", "notify", "post"}


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _RANK_STOPWORDS and len(w) > 2}


def rank_tools(goal: str, tools: list[ToolSpec]) -> list[ToolSpec]:
    """Rank tools by lexical overlap with the goal (name hits weigh double)."""
    goal_tokens = _tokens(goal)

    wants_outbound = bool(goal_tokens & (_OUTBOUND_VERBS - {"post"}))

    def score(tool: ToolSpec) -> float:
        name_tokens = set(tool.name.lower().split("_"))
        desc_tokens = _tokens(tool.description)
        value = 2.0 * len(goal_tokens & name_tokens) + len(goal_tokens & desc_tokens)
        is_outbound = tool.name.split("_")[0] in _OUTBOUND_VERBS
        if is_outbound and not wants_outbound:
            value -= 3.0  # never pick a publishing tool unless the user asked to publish
        return value

    return sorted(tools, key=score, reverse=True)


class MockProvider(LLMProvider):
    name: ClassVar[str] = "mock"

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("model", "amplora-mock-1")
        super().__init__(**kwargs)

    async def chat(
        self,
        messages: list[Message],
        *,
        tools: list[ToolSpec] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
        response_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        user_text = "\n".join(m.content for m in messages if m.role is Role.USER)
        last_user = next((m.content for m in reversed(messages) if m.role is Role.USER), "")
        prompt_tokens = sum(max(1, len(m.content) // 4) for m in messages)

        if response_schema is not None:
            content = json.dumps(synthesize(response_schema, last_user or user_text))
            return self._reply(content, prompt_tokens)

        tool_results = [m for m in messages if m.role is Role.TOOL]
        if tools and not tool_results:
            best = rank_tools(last_user, tools)[0]
            args = synthesize(best.parameters, last_user)
            call = ToolCall(
                id=f"call_{_digest(best.name + last_user):08x}",
                name=best.name,
                arguments=args if isinstance(args, dict) else {},
            )
            return LLMResponse(
                content="",
                tool_calls=[call],
                usage=Usage(input_tokens=prompt_tokens, output_tokens=24),
                model=self.model,
                provider=self.name,
                finish_reason="tool_calls",
            )

        if tool_results:
            return self._reply(self._summarise(last_user, tool_results), prompt_tokens)

        if json_mode:
            return self._reply(json.dumps({"answer": extract_topic(last_user)}), prompt_tokens)

        topic = extract_topic(last_user)
        text = (
            f"Here is a focused plan for {topic}.\n\n"
            f"1. Clarify the audience and the single outcome {topic} should drive.\n"
            "2. Choose two channels where that audience already spends time.\n"
            "3. Publish consistently, measure weekly, and double down on what converts."
        )
        return self._reply(text, prompt_tokens)

    def _summarise(self, goal: str, results: list[Message]) -> str:
        lines = [f"I completed the request: {goal.strip()[:160]}", ""]
        for msg in results:
            try:
                data = json.loads(msg.content)
            except json.JSONDecodeError:
                data = msg.content
            if isinstance(data, dict) and data.get("ok") is False:
                lines.append(f"* {msg.name}: could not complete ({data.get('error')}).")
                continue
            payload = data.get("data", data) if isinstance(data, dict) else data
            keys = ", ".join(list(payload)[:6]) if isinstance(payload, dict) else "output"
            lines.append(f"* {msg.name}: produced {keys}.")
        lines += ["", "Review the outputs above; anything that publishes waits for approval."]
        return "\n".join(lines)

    def _reply(self, content: str, prompt_tokens: int) -> LLMResponse:
        return LLMResponse(
            content=content,
            usage=Usage(input_tokens=prompt_tokens, output_tokens=max(1, len(content) // 4)),
            model=self.model,
            provider=self.name,
            finish_reason="stop",
        )
