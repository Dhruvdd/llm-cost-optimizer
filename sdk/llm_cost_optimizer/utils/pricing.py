"""
Pricing information for different LLM providers and models.
Prices are in USD per 1M tokens.
"""

from typing import Any, Dict, Tuple

# Pricing in USD per 1M tokens. Update as providers change list prices.
PRICING: Dict[str, Dict[str, Tuple[float, float]]] = {
    "openai": {
        # GPT-4 models (input, output) per 1M tokens
        "gpt-4": (30.0, 60.0),
        "gpt-4-32k": (60.0, 120.0),
        "gpt-4-turbo": (10.0, 30.0),
        "gpt-4-turbo-preview": (10.0, 30.0),
        "gpt-4o": (5.0, 15.0),
        "gpt-4o-mini": (0.15, 0.60),
        # GPT-3.5 models
        "gpt-3.5-turbo": (0.5, 1.5),
        "gpt-3.5-turbo-16k": (3.0, 4.0),
        # O1 models
        "o1": (15.0, 60.0),
        "o1-mini": (3.0, 12.0),
    },
    "anthropic": {
        # Claude 4.6 models (input, output) per 1M tokens
        "claude-opus-4-6": (15.0, 75.0),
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
    provider = provider.lower()

    if provider not in PRICING:
        return (0.0, 0.0)

    # Exact match wins.
    if model in PRICING[provider]:
        return PRICING[provider][model]

    # Otherwise use the LONGEST matching prefix so dated variants resolve
    # correctly (e.g. "gpt-4o-2024-08-06" -> "gpt-4o", not "gpt-4").
    best_key = ""
    for model_key in PRICING[provider]:
        if model.startswith(model_key) and len(model_key) > len(best_key):
            best_key = model_key

    if best_key:
        return PRICING[provider][best_key]

    return (0.0, 0.0)


def suggest_cheaper_model(
    provider: str,
    current_model: str,
    input_tokens: int,
    output_tokens: int,
) -> Dict[str, Any]:
    """
    Suggest a cheaper alternative model.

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

    for model, (input_price, output_price) in PRICING[provider].items():
        alternative_cost = calculate_cost(provider, model, input_tokens, output_tokens)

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
