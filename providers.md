# LLM providers

Amplora speaks to every model through one interface, `LLMProvider.chat()`, which accepts
neutral `Message` and `ToolSpec` objects and returns an `LLMResponse`.

| Provider | `AMPLORA_PROVIDER` | Key variable | Notes |
|---|---|---|---|
| OpenAI | `openai` | `AMPLORA_OPENAI_API_KEY` | Chat Completions, native tool calls, JSON mode |
| Anthropic | `anthropic` | `AMPLORA_ANTHROPIC_API_KEY` | Messages API, tool use blocks, strict turn alternation handled |
| Google Gemini | `gemini` | `AMPLORA_GEMINI_API_KEY` | `generateContent`, function declarations, schemas sanitised to Gemini's subset |
| Mistral | `mistral` | `AMPLORA_MISTRAL_API_KEY` | OpenAI-compatible |
| Ollama | `ollama` | none | Local models through `http://localhost:11434/v1` |
| OpenAI-compatible | `openai_compatible` | optional | OpenRouter, Groq, Together, vLLM, LM Studio: set base URL and model |
| Mock | `mock` | none | Deterministic and offline; the default |

Model names change frequently. Every default is overridable, for example
`AMPLORA_ANTHROPIC_MODEL` or `AMPLORA_OPENAI_MODEL`. Check your provider's model list.

## Fallback routing

```bash
AMPLORA_PROVIDER=anthropic
AMPLORA_FALLBACK_PROVIDERS=openai,ollama
```

The router tries providers in order. Rate limits, timeouts, network errors and 5xx responses
fall through to the next provider. Authentication and invalid-request errors are raised
immediately because they indicate configuration problems.

Each adapter retries retryable errors up to `AMPLORA_MAX_RETRIES` times with exponential
back-off and full jitter, and honours `Retry-After` headers (capped at 30 seconds).

## Overriding per request

* CLI: `amplora run "..." --provider gemini`
* API: `POST /api/v1/agent/run` with `"provider": "gemini"`
* Python: `await amp.run(goal, llm=build_llm(settings, override="gemini"))`

## Structured output

`generate_structured()` embeds the target JSON Schema in the prompt, requests JSON mode where
the provider supports it, extracts JSON even from fenced or chatty replies, validates it with
pydantic and feeds validation errors back for up to three attempts.

## Cost estimates

Prices change often, so none are hard-coded. Point `AMPLORA_PRICING_FILE` at a YAML price
book (USD per million tokens):

```yaml
openai:gpt-6.2-sol: {input: 1.25, output: 10.0}
anthropic:claude-sonnet-5-5: {input: 3.0, output: 15.0}
```

## Writing a new adapter

```python
class MyProvider(LLMProvider):
    name = "myprovider"

    async def chat(self, messages, *, tools=None, temperature=None, max_tokens=None,
                   json_mode=False, response_schema=None) -> LLMResponse:
        payload = ...  # convert neutral messages and tools
        data = await self._post_json(f"{self.base_url}/chat", payload, headers)
        return LLMResponse(content=..., tool_calls=[...], usage=Usage(...), provider=self.name)
```

`_post_json` gives you retries, back-off and error mapping for free. Register the class in
`llm/factory.py` and add its settings to `config.py`.
