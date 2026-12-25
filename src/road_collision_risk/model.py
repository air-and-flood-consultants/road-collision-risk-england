"""The blend: a road's own record, pulled towards what roads like it have. Known as empirical Bayes.

Roads like this one do not all have the same long-run number of collisions. They spread around the expected number, and ``spread`` says how
tightly: 1 is a wide spread, 10 a narrow one. The record moves the answer more when the spread is wide or when a lot was expected.
"""

from __future__ import annotations

import numpy as np
from scipy.special import gammaln
from scipy.stats import gamma, nbinom

KINDS = ["motorway", "trunk A road", "A road", "B road", "C road", "unclassified road", "local road", "roundabout", "slip road"]
TOWN = 10
"""Postcodes in the 500 m square around the road, on average along it. From this number on a road counts as in a built-up area."""
SURE = 0.9
"""How sure the record must make us before the tool says "more" or "fewer"."""
MORE, FEWER, THIN = "more than expected", "fewer than expected", "too thin to judge"


def blend(recorded, expected, spread):
    """The long-run number for the same period: middle, low and high (8 in 10), and the chance that it is above the expected number."""
    recorded, expected, spread = (np.asarray(x, float) for x in (recorded, expected, spread))
    shape, scale = spread + recorded, 1 / (spread / expected + 1)
    return shape * scale, gamma.ppf(0.1, shape, scale=scale), gamma.ppf(0.9, shape, scale=scale), gamma.sf(expected, shape, scale=scale)


def verdict(chance):
    return np.where(np.asarray(chance) >= SURE, MORE, np.where(np.asarray(chance) <= 1 - SURE, FEWER, THIN))


def needed(expected: float, spread: float) -> tuple[int, bool]:
    """The smallest record that would be called "more than expected", and whether an empty record would be called "fewer"."""
    y = np.arange(0, int(20 + 6 * expected))
    chance = blend(y, expected, spread)[3]
    return int(y[np.argmax(chance >= SURE)]), bool(chance[0] <= 1 - SURE)


def fit_spread(recorded, expected) -> float:
    """The spread that makes the records most likely, searched on a fine grid."""
    y, mu = np.asarray(recorded, float), np.asarray(expected, float)
    grid = np.exp(np.linspace(np.log(0.05), np.log(100), 60))
    each, many = np.unique(y, return_counts=True)  # most roads share a few small counts, so the slow part is worked out once for each
    fixed = np.sum(y * np.log(mu))
    base = lambda k: np.sum(many * (gammaln(k + each) - gammaln(k))) + len(y) * k * np.log(k) + fixed - np.sum((k + y) * np.log(k + mu))  # noqa: E731
    lo, hi = 0, len(grid) - 1  # the likelihood has one peak, so halving finds the same step as trying all of them
    while lo < hi:
        mid = (lo + hi) // 2
        if base(grid[mid]) < base(grid[mid + 1]):
            lo = mid + 1
        else:
            hi = mid
    return float(grid[lo])


def together(expected, squares, shares, alike: float):
    """The spread for several stretches of one road taken as one. ``squares`` is the sum of expected²/spread and ``shares`` the sum of
    expected/spread over its stretches. ``alike`` is 0 if stretches of one road have nothing in common and 1 if they all share one luck."""
    return np.asarray(expected, float) ** 2 / ((1 - alike) * np.asarray(squares, float) + alike * np.asarray(shares, float) * expected)


def later_range(recorded, expected, spread, share: float):
    """What a later period should hold, ``share`` times as long as the record: the chance of each count, as (shape, probability) of a negative binomial."""
    shape, rate = np.asarray(spread, float) + recorded, np.asarray(spread, float) / expected + 1
    return shape, rate / (rate + share)


def held(later, shape, p, low=0.1, high=0.9):
    """How much of the middle ``high - low`` a count uses up, sharing out the counts on the edge. Its average should be ``high - low``."""
    below, upto = nbinom.cdf(np.asarray(later) - 1, shape, p), nbinom.cdf(later, shape, p)
    return np.clip(np.minimum(upto, high) - np.maximum(below, low), 0, None) / np.maximum(upto - below, 1e-12)
