from app.models.usage import UsageOperation
from app.services.usage.pricing import estimate_cost_usd


def test_estimate_cost_gpt4o_mini_chat():
    cost = estimate_cost_usd(
        model="gpt-4o-mini",
        prompt_tokens=1_000_000,
        completion_tokens=0,
        operation=UsageOperation.chat_completion,
    )
    assert cost == 0.15


def test_estimate_cost_embedding_small():
    cost = estimate_cost_usd(
        model="text-embedding-3-small",
        prompt_tokens=1_000_000,
        completion_tokens=0,
        operation=UsageOperation.embedding,
    )
    assert cost == 0.02


def test_estimate_cost_unknown_model_returns_zero():
    cost = estimate_cost_usd(
        model="unknown-model-xyz",
        prompt_tokens=10_000,
        completion_tokens=5_000,
        operation=UsageOperation.chat_completion,
    )
    assert cost == 0.0
