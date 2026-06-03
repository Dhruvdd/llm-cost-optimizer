"""Tests for the pricing logic (the core of a cost tool — must be correct)."""

from llm_cost_optimizer.utils.pricing import (
    calculate_cost,
    get_model_pricing,
    suggest_cheaper_model,
)


def test_exact_match_pricing():
    assert get_model_pricing("openai", "gpt-4o") == (5.0, 15.0)
    assert get_model_pricing("anthropic", "claude-haiku-4-5") == (1.0, 5.0)


def test_longest_prefix_match_not_shortest():
    # Regression: a dated gpt-4o variant must resolve to gpt-4o ($5/$15),
    # NOT gpt-4 ($30/$60) just because it also starts with "gpt-4".
    assert get_model_pricing("openai", "gpt-4o-2024-08-06") == (5.0, 15.0)
    assert get_model_pricing("openai", "gpt-4-turbo-2024-04-09") == (10.0, 30.0)


def test_unknown_model_is_free_not_guessed():
    assert get_model_pricing("openai", "totally-made-up") == (0.0, 0.0)
    assert calculate_cost("openai", "totally-made-up", 1000, 1000) == 0.0
    assert calculate_cost("nope", "x", 1000, 1000) == 0.0


def test_calculate_cost_math():
    # 1M input @ $5 + 1M output @ $15 = $20
    assert calculate_cost("openai", "gpt-4o", 1_000_000, 1_000_000) == 20.0
    # 1000 in / 500 out on gpt-4o-mini: 1000/1e6*0.15 + 500/1e6*0.60
    expected = (1000 / 1e6) * 0.15 + (500 / 1e6) * 0.60
    assert abs(calculate_cost("openai", "gpt-4o-mini", 1000, 500) - expected) < 1e-12


def test_suggest_cheaper_model():
    # gpt-4 is expensive; a cheaper alternative should be suggested.
    s = suggest_cheaper_model("openai", "gpt-4", 1000, 1000)
    assert s
    assert s["suggested_model"] != "gpt-4"
    assert s["suggested_cost"] < s["current_cost"]
    assert s["savings_percent"] > 0


def test_no_suggestion_for_cheapest_model():
    # gpt-4o-mini is the cheapest OpenAI model — nothing cheaper to suggest.
    assert suggest_cheaper_model("openai", "gpt-4o-mini", 1000, 1000) == {}
