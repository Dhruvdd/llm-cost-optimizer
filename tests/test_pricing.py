"""Tests for the pricing logic (the core of a cost tool — must be correct)."""

from llm_cost_optimizer.utils.pricing import (
    calculate_cost,
    get_model_pricing,
    suggest_cheaper_model,
    MODEL_TIERS,
    PRICING,
    SUGGESTED_MODELS,
)


def test_exact_match_pricing():
    assert get_model_pricing("openai", "gpt-4o") == (2.5, 10.0)
    assert get_model_pricing("anthropic", "claude-haiku-4-5") == (1.0, 5.0)


def test_longest_prefix_match_not_shortest():
    # Regression: a dated gpt-4o variant must resolve to gpt-4o ($2.50/$10),
    # NOT gpt-4 ($30/$60) just because it also starts with "gpt-4".
    assert get_model_pricing("openai", "gpt-4o-2024-08-06") == (2.5, 10.0)
    assert get_model_pricing("openai", "gpt-4-turbo-2024-04-09") == (10.0, 30.0)


def test_unknown_model_is_free_not_guessed():
    assert get_model_pricing("openai", "totally-made-up") == (0.0, 0.0)
    assert calculate_cost("openai", "totally-made-up", 1000, 1000) == 0.0
    assert calculate_cost("nope", "x", 1000, 1000) == 0.0


def test_calculate_cost_math():
    # 1M input @ $2.50 + 1M output @ $10 = $12.50
    assert calculate_cost("openai", "gpt-4o", 1_000_000, 1_000_000) == 12.5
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
    assert suggest_cheaper_model("openai", "gpt-6-luna", 1000, 1000) == {}
    assert suggest_cheaper_model("anthropic", "claude-haiku-5-5", 1000, 1000) == {}


def test_suggestions_stay_in_the_same_tier_and_are_current():
    for provider, models in PRICING.items():
        for model in models:
            s = suggest_cheaper_model(provider, model, 1000, 500)
            if s:
                assert s["suggested_model"] in SUGGESTED_MODELS[provider]
                assert MODEL_TIERS[s["suggested_model"]] == MODEL_TIERS[model]


def test_every_priced_model_has_a_tier():
    assert {m for models in PRICING.values() for m in models} == set(MODEL_TIERS)


def test_savings_allow_for_newer_claude_tokenizer():
    # Sonnet 4.6 -> 5.6 is 33% cheaper per token, but the same text becomes about
    # 30% more tokens: $18.00 vs $12.00 * 1.3 = $15.60, a 13.3% saving.
    s = suggest_cheaper_model("anthropic", "claude-sonnet-4-6", 1_000_000, 1_000_000)
    assert s["suggested_model"] == "claude-sonnet-5-6"
    assert abs(s["suggested_cost"] - 15.6) < 1e-9
    assert abs(s["savings_percent"] - 13.333) < 0.01


def test_no_suggestion_when_extra_tokens_cancel_the_lower_price():
    # Opus 5.6 is 20% cheaper per token than 4.6, but 0.8 * 1.3 = 1.04, so
    # switching would cost about 4% more.
    assert suggest_cheaper_model("anthropic", "claude-opus-4-6", 1000, 1000) == {}
