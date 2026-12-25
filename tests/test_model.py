"""The blend against cases that can be worked out by hand."""

import numpy as np
import pytest

from road_collision_risk.model import FEWER, MORE, THIN, blend, fit_spread, held, later_range, needed, together, verdict


def test_the_blend_lies_between_the_record_and_the_expected_number():
    # weight of the record is expected / (expected + spread): here 2 / (2 + 2), a half
    mid, lo, hi, chance = blend(6, 2.0, 2.0)
    assert mid == pytest.approx(4.0) and lo < 4 < hi and 0.8 < chance < 1


def test_no_record_and_little_expected_changes_nothing_much():
    mid, _, _, chance = blend(0, 0.1, 1.0)
    assert mid == pytest.approx(0.1 / 1.1) and str(verdict(chance)) == THIN


def test_a_wide_spread_trusts_the_record_more():
    assert blend(8, 2.0, 0.5)[0] > blend(8, 2.0, 5.0)[0]


def test_verdicts():
    assert str(verdict(blend(12, 2.0, 1.5)[3])) == MORE
    assert str(verdict(blend(0, 12.0, 3.0)[3])) == FEWER
    assert str(verdict(blend(2, 2.0, 1.5)[3])) == THIN


@pytest.mark.parametrize("mu,k", [(0.05, 0.4), (0.5, 1.0), (3.0, 1.5), (40.0, 2.0)])
def test_the_number_it_takes_is_the_smallest(mu, k):
    need, _ = needed(mu, k)
    assert str(verdict(blend(need, mu, k)[3])) == MORE and str(verdict(blend(need - 1, mu, k)[3])) != MORE


def test_the_spread_is_found_again():
    rng = np.random.default_rng(1)
    mu = rng.uniform(0.5, 5, 40_000)
    y = rng.poisson(mu * rng.gamma(1.5, 1 / 1.5, len(mu)))
    assert fit_spread(y, mu) == pytest.approx(1.5, rel=0.15)


@pytest.mark.parametrize("true", [0.1, 0.4, 1.0, 3.0, 30.0])
def test_halving_finds_the_same_spread_as_trying_them_all(true):
    from scipy.stats import nbinom

    rng = np.random.default_rng(3)
    mu = rng.uniform(0.02, 4, 5_000)
    y = rng.poisson(mu * rng.gamma(true, 1 / true, len(mu)))
    grid = np.exp(np.linspace(np.log(0.05), np.log(100), 60))
    assert fit_spread(y, mu) == pytest.approx(grid[np.argmax([nbinom.logpmf(y, k, k / (k + mu)).sum() for k in grid])])


def test_the_range_holds_what_it_should_when_the_model_is_right():
    rng = np.random.default_rng(2)
    mu = rng.uniform(0.1, 8, 40_000)
    luck = rng.gamma(1.2, 1 / 1.2, len(mu))
    past, later = rng.poisson(mu * luck), rng.poisson(mu * luck * 2 / 3)
    shape, p = later_range(past, mu, 1.2, 2 / 3)
    assert held(later, shape, p).mean() == pytest.approx(0.8, abs=0.01)


def test_stretches_taken_as_one():
    mu, k = np.array([1.0, 1.0]), np.array([2.0, 2.0])
    of = lambda alike: float(together(mu.sum(), (mu**2 / k).sum(), (mu / k).sum(), alike))  # noqa: E731
    assert of(1.0) == pytest.approx(2.0) and of(0.0) == pytest.approx(4.0) and 2 < of(0.5) < 4
    one = float(together(3.0, 9.0 / 1.5, 3.0 / 1.5, 0.3))
    assert one == pytest.approx(1.5)  # a road of one stretch keeps its own spread
