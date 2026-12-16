#!/usr/bin/env python3
"""CAIN-42 V13 — Exact Non-Parametric Statistics (No Approximate Sign Tests).

Uses exact integer combinatorics (`math.comb`) for binomial sign tests,
deterministic family/seed cluster bootstrap for 95% confidence intervals,
and exact Holm-Bonferroni step-down multiplicity correction.
"""
from __future__ import annotations

import math
import random
from typing import Iterable, Sequence


def exact_binomial_two_sided(k: int, n: int) -> float:
    """Exact two-sided binomial p-value for H0: p = 0.5 using integer math.comb."""
    if n <= 0:
        return 1.0
    m = min(k, n - k)
    tail = sum(math.comb(n, i) for i in range(0, m + 1))
    # Exact two-sided probability capped at 1.0
    num = 2 * tail
    den = 1 << n
    return min(1.0, num / den)


def exact_binomial_one_sided_greater(k: int, n: int) -> float:
    """Exact one-sided P(X >= k | n, p=0.5) using integer math.comb."""
    if n <= 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(k, n + 1))
    return tail / (1 << n)


def exact_paired_sign_test(
    a_vals: Sequence[float],
    b_vals: Sequence[float],
    eps: float = 1e-12,
) -> dict:
    """Exact paired sign test on (a_i - b_i)."""
    assert len(a_vals) == len(b_vals), "Length mismatch in paired test"
    wins = 0
    losses = 0
    ties = 0
    diffs = []
    for a, b in zip(a_vals, b_vals):
        d = float(a) - float(b)
        diffs.append(d)
        if d > eps:
            wins += 1
        elif d < -eps:
            losses += 1
        else:
            ties += 1
    n_eff = wins + losses
    mean_diff = sum(diffs) / len(diffs) if diffs else 0.0
    p_two = exact_binomial_two_sided(wins, n_eff)
    p_one = exact_binomial_one_sided_greater(wins, n_eff)
    return {
        "n_pairs": len(diffs),
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "n_non_tied": n_eff,
        "mean_diff": mean_diff,
        "p_two_sided": p_two,
        "p_one_sided_greater": p_one,
    }


def paired_cluster_bootstrap_ci(
    clusters_a: Sequence[float],
    clusters_b: Sequence[float],
    n_boot: int = 4000,
    seed: int = 20261216,
    alpha: float = 0.05,
) -> tuple[float, float, float]:
    """Deterministic percentile bootstrap 95% CI on paired cluster means (a - b)."""
    assert len(clusters_a) == len(clusters_b)
    n = len(clusters_a)
    if n == 0:
        return 0.0, 0.0, 0.0
    diffs = [float(a) - float(b) for a, b in zip(clusters_a, clusters_b)]
    obs = sum(diffs) / n
    rng = random.Random(seed)
    boots = []
    for _ in range(n_boot):
        s = 0.0
        for _ in range(n):
            s += diffs[rng.randrange(n)]
        boots.append(s / n)
    boots.sort()
    lo_idx = max(0, int(math.floor((alpha / 2.0) * n_boot)))
    hi_idx = min(n_boot - 1, int(math.ceil((1.0 - alpha / 2.0) * n_boot)) - 1)
    return obs, boots[lo_idx], boots[hi_idx]


def holm_bonferroni(p_values: Sequence[float]) -> list[float]:
    """Exact Holm-Bonferroni step-down adjusted p-values preserving original order."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    adj = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        val = min(1.0, p * (m - rank))
        if val > running_max:
            running_max = val
        adj[orig_idx] = running_max
    return adj


def summarize_paired_contrast(
    name: str,
    seed_a: Sequence[float],
    seed_b: Sequence[float],
    task_wins: int | None = None,
    task_losses: int | None = None,
    boot_seed: int = 20261216,
) -> dict:
    """Combined seed-level exact sign test + bootstrap CI (+ optional task-level McNemar exact)."""
    sign = exact_paired_sign_test(seed_a, seed_b)
    mean_diff, ci_lo, ci_hi = paired_cluster_bootstrap_ci(seed_a, seed_b, seed=boot_seed)
    out = {
        "contrast": name,
        "mean_a": sum(seed_a) / len(seed_a) if seed_a else 0.0,
        "mean_b": sum(seed_b) / len(seed_b) if seed_b else 0.0,
        "diff": mean_diff,
        "ci_95": [ci_lo, ci_hi],
        "seed_wins": sign["wins"],
        "seed_losses": sign["losses"],
        "seed_ties": sign["ties"],
        "p_seed_two_sided": sign["p_two_sided"],
        "p_seed_one_sided": sign["p_one_sided_greater"],
    }
    if task_wins is not None and task_losses is not None:
        out["task_gained"] = int(task_wins)
        out["task_lost"] = int(task_losses)
        out["p_task_mcnemar_two_sided"] = exact_binomial_two_sided(task_wins, task_wins + task_losses)
    return out
