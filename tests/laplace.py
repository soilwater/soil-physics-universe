"""Numerical inversion of records that are solutions in the Laplace domain."""
from fractions import Fraction
from math import factorial

import numpy as np


def _weights(n):
    """Stehfest (1970). The terms nearly cancel, so the sums are exact fractions."""
    half = n // 2
    return np.array([float((-1) ** (i + half) * sum(
        Fraction(k**half * factorial(2 * k), factorial(half - k) * factorial(k) * factorial(k - 1)
                 * factorial(i - k) * factorial(2 * k - i))
        for k in range((i + 1) // 2, min(i, half) + 1))) for i in range(1, n + 1)])


def invert(transform, t, terms=16):
    """f(t) from its Laplace transform F(p), a function that takes an array of p in s-1. Zero for t <= 0.

    For smooth functions of time, with a relative error near 1e-6 once the signal has arrived. Before that, while f is still a tiny
    fraction of its later value, the relative error reaches several percent. A pulse is not smooth: invert continuous heating
    and subtract the same curve delayed by the heating time, f(t) - f(t - t_h).
    """
    t = np.asarray(t, float)
    after = np.where(t > 0, t, 1.0)[..., None]
    p = np.log(2) / after * np.arange(1, terms + 1)
    return np.where(t > 0, np.log(2) / after[..., 0] * (np.asarray(transform(p)) @ _weights(terms)), 0.0)
