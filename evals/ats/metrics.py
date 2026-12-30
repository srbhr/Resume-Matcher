"""All scores and gains are higher-is-better. Missing scores invalidate a ranking."""

import math
from collections import Counter
from random import Random
from statistics import correlation, fmean

from .common import SEED


def ranks(values):
    counts = Counter(values)
    result = {}
    start = 1
    for v in sorted(counts, reverse=True):
        result[v] = start + (counts[v] - 1) / 2
        start += counts[v]
    return [result[v] for v in values]


def gains(order, ids):
    if len(order) != len(ids) or set(order) != set(ids):
        raise ValueError("Missing or duplicate vacancy ID")
    return {key: len(ids) - i - 1 for i, key in enumerate(order)}


def measure(scores, judgment):
    if set(scores) != set(judgment) or not all(
        x is not None and math.isfinite(x) for x in scores.values()
    ):
        raise ValueError("Incomplete scores")
    ids = sorted(scores)
    actual = ranks([judgment[k] for k in ids])
    predicted = ranks([scores[k] for k in ids])
    rho = None
    if len(set(actual)) > 1 and len(set(predicted)) > 1:
        rho = correlation(actual, predicted)
    by_id = dict(zip(ids, actual, strict=True))

    def dcg(values):
        order = sorted(ids, key=lambda k: -values[k])[:5]
        return sum(
            (len(ids) - by_id[k]) / math.log2(i + 2) for i, k in enumerate(order)
        )

    ideal = dcg(judgment)
    return {"ndcg": dcg(scores) / ideal if ideal else None, "rho": rho}


def summarize(rows):
    result = {"judgments": len(rows)}
    for key in ("ndcg", "rho"):
        values = [r[key] for r in rows if r[key] is not None]
        result[key] = fmean(values) if values else None
        result[key + "_undefined"] = len(rows) - len(values)
    return result


def interval(deltas):
    rng = Random(SEED)
    if not deltas:
        return None
    means = sorted(fmean(rng.choices(deltas, k=len(deltas))) for _ in range(2000))
    return {
        "mean": fmean(deltas),
        "low": means[49],
        "high": means[1949],
        "queries": len(deltas),
    }
