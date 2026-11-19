"""M21 - Jobs · the module's only route to a language model.

Same approach as M15's llm.py (one small protocol, a null implementation when no key is
configured, the model tier chosen from the environment), reduced to what M21 needs: one
plain-text call. Nothing else imports `anthropic`. With no ANTHROPIC_API_KEY every caller
gets `NullLLM`, so tests and keyless runs never touch a network.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any, Protocol

log = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-sonnet-5"


def model_for_summary() -> str:
    return os.getenv("M21_MODEL_SUMMARY", "").strip() or DEFAULT_MODEL


class LLM(Protocol):
    name: str

    def complete(self, *, system: str, user: str, max_tokens: int = 600) -> str | None: ...


@dataclass
class NullLLM:
    """No key configured: asks nothing, answers nothing."""

    name: str = "null"

    def complete(self, *, system: str, user: str, max_tokens: int = 600) -> str | None:
        return None


@dataclass
class AnthropicLLM:
    api_key: str
    name: str = "anthropic"
    _client: Any = field(default=None, repr=False)

    def complete(self, *, system: str, user: str, max_tokens: int = 600) -> str | None:
        try:
            if self._client is None:
                import anthropic  # lazy: a keyless checkout never needs it

                self._client = anthropic.Anthropic(api_key=self.api_key, timeout=20, max_retries=1)
            response = self._client.messages.create(
                model=model_for_summary(),
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
        except Exception as exc:  # noqa: BLE001 - an outage must not become ours
            # Type only: an exception message could echo the prompt.
            log.warning("summary model call failed: %s", type(exc).__name__)
            return None
        if getattr(response, "stop_reason", None) in ("refusal", "max_tokens"):
            return None
        for block in getattr(response, "content", []):
            if getattr(block, "type", "") == "text" and block.text:
                return block.text
        return None


_cached: LLM | None = None


def get_llm() -> LLM:
    global _cached
    if _cached is None:
        key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        _cached = AnthropicLLM(api_key=key) if key else NullLLM()
    return _cached


def set_llm(llm: LLM | None) -> None:
    """Inject an implementation (tests); None forgets it so the next call resolves again."""
    global _cached
    _cached = llm
