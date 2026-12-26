"""
Pricing information for different LLM providers and models.
Prices are in USD per 1M tokens.
"""

from typing import Any, Dict, Tuple

# Standard-tier list prices, USD per 1M tokens. Checked 2026-12-26 against
# https://platform.claude.com/docs/en/about-claude/pricing and
# https://developers.openai.com/api/docs/pricing
# Older models stay in the table so past calls can still be priced. Those marked
# "legacy" are no longer on the provider's page, so their last known price is kept.
PRICING: Dict[str, Dict[str, Tuple[float, float]]] = {
    "openai": {
        # Current models (input, output) per 1M tokens
        "gpt-6.3-astra": (8.0, 40.0),
        "gpt-6.2-sol": (2.0, 10.0),
        "gpt-6.1-terra": (1.0, 5.0),
        "gpt-6-luna": (0.10, 0.50),
        "gpt-4.1": (2.0, 8.0),
        "gpt-4.1-mini": (0.40, 1.60),
        "gpt-4o": (2.5, 10.0),
        "gpt-4o-mini": (0.15, 0.60),
        # Legacy GPT-4 models
        "gpt-4": (30.0, 60.0),
        "gpt-4-32k": (60.0, 120.0),
        "gpt-4-turbo": (10.0, 30.0),
        "gpt-4-turbo-preview": (10.0, 30.0),
        # Legacy GPT-3.5 models
        "gpt-3.5-turbo": (0.5, 1.5),
        "gpt-3.5-turbo-16k": (3.0, 4.0),
        # Legacy O1 models
        "o1": (15.0, 60.0),
        "o1-mini": (3.0, 12.0),
    },
    "anthropic": {
        # Current models (input, output) per 1M tokens
        "claude-opus-5-6": (4.0, 20.0),
        "claude-sonnet-5-6": (2.0, 10.0),
        # Price for prompts up to 100K tokens. Longer prompts cost (0.50, 2.50).
        "claude-haiku-5-5": (0.10, 0.50),
        # Claude 4.6 models
        "claude-opus-4-6": (5.0, 25.0),
        "claude-sonnet-4-6": (3.0, 15.0),
        # Claude 4.5 models
        "claude-haiku-4-5": (1.0, 5.0),
        "claude-sonnet-4-5": (3.0, 15.0),
        # Legacy Claude 3 models
        "claude-3-opus": (15.0, 75.0),
        "claude-3-sonnet": (3.0, 15.0),
        "claude-3-haiku": (0.25, 1.25),
        "claude-3-5-sonnet": (3.0, 15.0),
    },
}

# Rough size class of each model. A swap is only suggested within a class, so the
# tool never tells you to replace a large model with the smallest one just because
# it is cheaper. These classes are a judgement call: adjust them to your workload.
MODEL_TIERS: Dict[str, str] = {
    "gpt-6.3-astra": "large", "gpt-6.2-sol": "large", "gpt-6.1-terra": "medium", "gpt-6-luna": "small",
    "gpt-4": "large", "gpt-4-32k": "large", "gpt-4-turbo": "large", "gpt-4-turbo-preview": "large",
    "o1": "large", "o1-mini": "medium", "gpt-4o": "medium", "gpt-4.1": "medium",
    "gpt-4.1-mini": "small", "gpt-4o-mini": "small", "gpt-3.5-turbo": "small", "gpt-3.5-turbo-16k": "small",
    "claude-opus-5-6": "large", "claude-opus-4-6": "large", "claude-3-opus": "large",
    "claude-sonnet-5-6": "medium", "claude-sonnet-4-6": "medium", "claude-sonnet-4-5": "medium",
    "claude-3-5-sonnet": "medium", "claude-3-sonnet": "medium",
    "claude-haiku-5-5": "small", "claude-haiku-4-5": "small", "claude-3-haiku": "small",
}

# Only current models are ever suggested, never a retired one.
SUGGESTED_MODELS: Dict[str, Tuple[str, ...]] = {
    "openai": ("gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-terra", "gpt-6-luna"),
    "anthropic": ("claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"),
}

# Claude 4.7 and later count roughly 30% more tokens for the same text than
# earlier Claude models, so a lower per-token price is partly cancelled out.
# This is Anthropic's published average; the real increase depends on the text.
# Source: https://platform.claude.com/docs/en/about-claude/pricing
# Models not listed here use 1.0 (no adjustment).
TOKEN_COUNT_FACTOR: Dict[str, float] = {
    "claude-opus-5-6": 1.3,
    "claude-sonnet-5-6": 1.3,
    "claude-haiku-5-5": 1.3,
}


def resolve_model(provider: str, model: str) -> str:
    """Return the pricing-table key for a model, or "" if it is unknown.

    Uses the LONGEST matching prefix so dated variants resolve correctly
    (e.g. "gpt-4o-2024-08-06" -> "gpt-4o", not "gpt-4").
    """
    table = PRICING.get(provider.lower(), {})
    if model in table:
        return model
    return max((key for key in table if model.startswith(key)), key=len, default="")


def calculate_cost(
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> float:
    """
    Calculate the cost of an LLM API call.

    Args:
        provider: Provider name (openai, anthropic)
        model: Model name
        input_tokens: Number of input tokens
        output_tokens: Number of output tokens

    Returns:
        Cost in USD
    """
    provider = provider.lower()

    if provider not in PRICING:
        return 0.0

    input_price, output_price = get_model_pricing(provider, model)
    if (input_price, output_price) == (0.0, 0.0):
        return 0.0

    # Calculate cost (prices are per 1M tokens)
    input_cost = (input_tokens / 1_000_000) * input_price
    output_cost = (output_tokens / 1_000_000) * output_price

    return input_cost + output_cost


def get_model_pricing(provider: str, model: str) -> Tuple[float, float]:
    """
    Get the pricing for a specific model.

    Args:
        provider: Provider name
        model: Model name

    Returns:
        Tuple of (input_price_per_1m, output_price_per_1m)
    """
    key = resolve_model(provider, model)
    return PRICING[provider.lower()][key] if key else (0.0, 0.0)


def suggest_cheaper_model(
    provider: str,
    current_model: str,
    input_tokens: int,
    output_tokens: int,
) -> Dict[str, Any]:
    """
    Suggest the cheapest current model in the same size class.

    Token counts are those measured on ``current_model``. They are scaled to
    each alternative's tokenizer before comparing costs.

    Args:
        provider: Provider name
        current_model: Current model being used
        input_tokens: Number of input tokens
        output_tokens: Number of output tokens

    Returns:
        Dictionary with suggestion details
    """
    current_cost = calculate_cost(provider, current_model, input_tokens, output_tokens)

    if current_cost == 0.0:
        return {}

    provider = provider.lower()
    if provider not in PRICING:
        return {}

    # Find cheaper alternatives
    suggestions = []

    current_key = resolve_model(provider, current_model)
    tier = MODEL_TIERS.get(current_key)
    for model in SUGGESTED_MODELS.get(provider, ()):
        if MODEL_TIERS[model] != tier:
            continue
        token_ratio = TOKEN_COUNT_FACTOR.get(model, 1.0) / TOKEN_COUNT_FACTOR.get(current_key, 1.0)
        alternative_cost = token_ratio * calculate_cost(
            provider, model, input_tokens, output_tokens
        )

        if alternative_cost < current_cost:
            savings = current_cost - alternative_cost
            savings_percent = (savings / current_cost) * 100

            suggestions.append({
                "model": model,
                "cost": alternative_cost,
                "savings": savings,
                "savings_percent": savings_percent,
            })

    # Sort by savings
    suggestions.sort(key=lambda x: x["savings"], reverse=True)

    if suggestions:
        best_suggestion = suggestions[0]
        return {
            "current_model": current_model,
            "current_cost": current_cost,
            "suggested_model": best_suggestion["model"],
            "suggested_cost": best_suggestion["cost"],
            "savings": best_suggestion["savings"],
            "savings_percent": best_suggestion["savings_percent"],
            "all_alternatives": suggestions,
        }

    return {}
