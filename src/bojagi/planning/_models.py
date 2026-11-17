"""Model strings -> pydantic-ai models, for the LLM planner, the chat and the eval harness. Needs the `agents` extra.

    spec = ModelSpec.parse("openai:gpt-4o")      # or anthropic:<id>, ollama:<name>
    model = make_model(spec)                     # MissingKey if OPENAI_API_KEY is not set

Keys come from the environment; `load_env` fills it from a `.env` file without overriding what is set. Only
Ollama is local. Every other provider is an external sink, even an OpenAI-compatible server on a private
network, because the data leaves this process for a model we do not run (ADR-003).
"""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, get_args

from bojagi._types import Frozen
from bojagi.planning._gate import Sink

Provider = Literal["ollama", "openai", "anthropic"]
KEY_VARS: dict[str, str] = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
OLLAMA_DEFAULT = "http://127.0.0.1:11434"


class MissingKey(Exception):
    def __init__(self, provider: str, var: str) -> None:
        super().__init__(f"{provider} models need {var}; put it in .env (never commit it)")
        self.var = var


class ModelSpec(Frozen):
    provider: Provider
    name: str

    @classmethod
    def parse(cls, spec: str) -> "ModelSpec":
        provider, sep, name = spec.partition(":")
        if not sep or not name or provider not in get_args(Provider):
            raise ValueError(
                f"model must be <provider>:<name> with provider in {get_args(Provider)}: {spec!r}"
            )
        return cls(provider=provider, name=name)  # type: ignore[arg-type]

    def __str__(self) -> str:
        return f"{self.provider}:{self.name}"

    @property
    def sink(self) -> Sink:
        return Sink(name=str(self), locality="local" if self.provider == "ollama" else "external")


def load_env(path: Path) -> None:
    """KEY=VALUE lines; `#` comments and blank lines skipped; surrounding quotes stripped; set values win."""
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key and not key.startswith("#") and value.strip():
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def make_model(spec: ModelSpec | str, env: Mapping[str, str] | None = None):
    """The pydantic-ai model for `spec`. Raises MissingKey before any network call when the key is absent."""
    spec = ModelSpec.parse(spec) if isinstance(spec, str) else spec
    env = os.environ if env is None else env
    if spec.provider == "ollama":
        from pydantic_ai.models.openai import OpenAIChatModel
        from pydantic_ai.providers.ollama import OllamaProvider

        host = env.get("OLLAMA_HOST") or OLLAMA_DEFAULT
        return OpenAIChatModel(
            spec.name, provider=OllamaProvider(base_url=host.rstrip("/") + "/v1")
        )
    var = KEY_VARS[spec.provider]
    if not (key := env.get(var)):
        raise MissingKey(spec.provider, var)
    if spec.provider == "openai":
        from pydantic_ai.models.openai import OpenAIChatModel, OpenAIResponsesModel
        from pydantic_ai.providers.openai import OpenAIProvider

        # api.openai.com: Responses API, the only one where newer models (gpt-6-*) take tools with reasoning.
        # Compatible servers behind OPENAI_BASE_URL mostly speak Chat Completions only.
        if base := env.get("OPENAI_BASE_URL"):
            return OpenAIChatModel(spec.name, provider=OpenAIProvider(api_key=key, base_url=base))
        return OpenAIResponsesModel(spec.name, provider=OpenAIProvider(api_key=key))
    from pydantic_ai.models.anthropic import AnthropicModel
    from pydantic_ai.providers.anthropic import AnthropicProvider

    return AnthropicModel(spec.name, provider=AnthropicProvider(api_key=key))
