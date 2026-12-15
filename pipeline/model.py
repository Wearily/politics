"""The one place the pipeline talks to an AI model.

Every AI stage asks the same thing: given fixed instructions and one document,
return an answer in a set shape. Two providers can answer, picked by which key
is set in the environment:

    OPENAI_API_KEY      with OPENAI_MODEL naming the model to use
    ANTHROPIC_API_KEY   uses claude-opus-5-5 unless ANTHROPIC_MODEL says otherwise

MODEL_PROVIDER=openai or =anthropic settles it when both keys are set.
"""

import os
from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)
MAX_OUTPUT_TOKENS = 16000


@dataclass
class Tokens:
    input: int = 0            # read at full price
    cache_read: int = 0       # repeated instructions, read at a discount
    cache_write: int = 0
    output: int = 0


@dataclass(frozen=True)
class Prices:
    """Dollars per million tokens."""
    input: float
    output: float
    cache_read: float
    cache_write: float

    def dollars(self, tokens: Tokens) -> float:
        return (tokens.input * self.input + tokens.output * self.output
                + tokens.cache_read * self.cache_read + tokens.cache_write * self.cache_write) / 1e6


class Reader(Protocol):
    name: str                 # provider and model, stored with every label
    prices: Prices | None     # None when the price is not known

    def read(self, instructions: str, document: str, shape: type[T]) -> tuple[T | None, Tokens]:
        """One call. The answer is None if the model declined or ran out of room."""


class AnthropicReader:
    def __init__(self) -> None:
        import anthropic
        self.client = anthropic.Anthropic()
        self.model = os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")
        self.name = f"anthropic:{self.model}"
        self.prices = Prices(4.0, 20.0, 0.4, 5.0) if self.model == "claude-opus-5-5" else None

    def read(self, instructions, document, shape):
        response = self.client.messages.parse(
            model=self.model,
            max_tokens=MAX_OUTPUT_TOKENS,
            # the instructions are identical for every document, so cache them
            system=[{"type": "text", "text": instructions, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": document}],
            output_format=shape,
        )
        usage = response.usage
        tokens = Tokens(usage.input_tokens or 0, usage.cache_read_input_tokens or 0,
                        usage.cache_creation_input_tokens or 0, usage.output_tokens or 0)
        if response.stop_reason in ("refusal", "max_tokens"):
            return None, tokens
        return response.parsed_output, tokens


class OpenAIReader:
    def __init__(self) -> None:
        import openai
        model = os.environ.get("OPENAI_MODEL")
        if not model:
            raise SystemExit("Set OPENAI_MODEL to the OpenAI model to use.")
        self.client = openai.OpenAI()
        self.model = model
        self.name = f"openai:{model}"
        self.prices = _prices_from_env()

    def read(self, instructions, document, shape):
        response = self.client.responses.parse(
            model=self.model,
            instructions=instructions,       # a repeated opening is cached automatically
            input=document,
            text_format=shape,
            max_output_tokens=MAX_OUTPUT_TOKENS,
        )
        tokens = Tokens()
        if response.usage:
            cached = response.usage.input_tokens_details.cached_tokens or 0
            tokens = Tokens(response.usage.input_tokens - cached, cached, 0, response.usage.output_tokens)
        if response.status != "completed":
            return None, tokens
        return response.output_parsed, tokens      # None when the model refused


def _prices_from_env() -> Prices | None:
    """OpenAI prices change by model, so they are given rather than assumed:
    OPENAI_PRICE_INPUT and OPENAI_PRICE_OUTPUT in dollars per million tokens,
    and optionally OPENAI_PRICE_CACHED."""
    try:
        price_in = float(os.environ["OPENAI_PRICE_INPUT"])
        price_out = float(os.environ["OPENAI_PRICE_OUTPUT"])
    except KeyError:
        return None
    return Prices(price_in, price_out, float(os.environ.get("OPENAI_PRICE_CACHED", price_in)), 0.0)


def provider() -> str:
    chosen = os.environ.get("MODEL_PROVIDER", "").lower()
    if chosen in ("openai", "anthropic"):
        return chosen
    if chosen:
        raise SystemExit(f"MODEL_PROVIDER must be openai or anthropic, not {chosen!r}.")
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    raise SystemExit("No AI model key found. Set OPENAI_API_KEY (with OPENAI_MODEL) or ANTHROPIC_API_KEY.")


def reader() -> Reader:
    return OpenAIReader() if provider() == "openai" else AnthropicReader()
