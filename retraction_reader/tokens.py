"""Token and cost estimates. SubQ does not publish a tokenizer, so we estimate:
~4 characters per token for English scientific text, plus a 15% safety margin for the
cost ceiling. The real count comes back in `usage.prompt_tokens` after a live call."""
from __future__ import annotations

import math

# SubQ Savant 1.4 list prices (USD per 1M tokens), as given for this project, Dec 2026.
PRICE_IN = 0.10
PRICE_OUT = 0.50  # reasoning tokens bill as output
SAFETY = 1.15


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


def messages_tokens(messages: list[dict]) -> int:
    return sum(estimate_tokens(m["content"]) + 4 for m in messages)


def cost(input_tokens: int, output_tokens: int) -> float:
    return input_tokens * PRICE_IN / 1e6 + output_tokens * PRICE_OUT / 1e6
