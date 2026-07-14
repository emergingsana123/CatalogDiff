from __future__ import annotations

import pytest

from catalogdiff.probes.task_suite import (
    _MIN_TARGET_WORDS,
    build_suite,
    select_tasks,
    target_words_for_budgets,
)


def test_target_is_geometric_mean_not_arithmetic_mean():
    # geometric mean of 2048 and 8192 is exactly 4096 (2x from each side),
    # unlike the arithmetic mean (5120), which sits much closer to 8192.
    target_tokens_equiv = target_words_for_budgets(2048, 8192) / 0.75
    assert target_tokens_equiv == pytest.approx(4096, rel=0.01)


def test_target_is_order_independent():
    assert target_words_for_budgets(2048, 8192) == target_words_for_budgets(8192, 2048)


def test_target_respects_minimum_floor():
    assert target_words_for_budgets(1, 1) >= _MIN_TARGET_WORDS


def test_no_prompt_asks_for_maximum_length():
    """Regression guard for the exact bug found via live testing: prompts
    that ask for 'as long as possible' saturate every budget, compressing
    the truncation-rate signal into noise. The suite must never regress to
    that phrasing."""
    suite = build_suite(2048, 8192)
    banned_phrases = ["as long as possible", "as thorough and long as possible", "longest, most detailed"]
    for prompt in suite:
        for phrase in banned_phrases:
            assert phrase not in prompt.lower()


def test_prompts_embed_the_computed_target():
    target = target_words_for_budgets(2048, 8192)
    suite = build_suite(2048, 8192)
    assert all(str(target) in prompt for prompt in suite)


def test_different_budget_pairs_produce_different_targets():
    suite_small_gap = build_suite(1000, 1200)
    suite_large_gap = build_suite(500, 20000)
    assert suite_small_gap != suite_large_gap


def test_select_tasks_deterministic_for_seed():
    a = select_tasks(seed=3, n=6, budget_a_tokens=2048, budget_b_tokens=8192)
    b = select_tasks(seed=3, n=6, budget_a_tokens=2048, budget_b_tokens=8192)
    assert a == b
