"""Selective test split evaluation with train-only calibration."""

import argparse
import csv
import hashlib
import unicodedata
from collections import Counter
from statistics import fmean

from resume_matcher import Document, InputError, ResumeMatcher

from .common import sample, save, source, write

LABELS = ["No Fit", "Potential Fit", "Good Fit"]


def signature(text):
    normalized = " ".join(unicodedata.normalize("NFKC", text).casefold().split())
    return hashlib.sha256(normalized.encode()).hexdigest()


def load(split):
    path, meta = source(split + ".csv")
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = [
            (
                row["resume_text"],
                row["job_description_text"],
                LABELS.index(row["label"]),
            )
            for row in csv.DictReader(f)
        ]
    if {label for _, _, label in rows} != {0, 1, 2}:
        raise ValueError("Review label set")
    meta["labels"] = dict(Counter(LABELS[label] for _, _, label in rows))
    return rows, meta


def overlap(train, test):
    def keys(rows):
        return {(signature(cv), signature(job)) for cv, job, _ in rows}

    left, right = keys(train), keys(test)
    return {
        "pairs": len(left & right),
        **{
            key: len({a[i] for a in left} & {a[i] for a in right})
            for i, key in enumerate(("resumes", "jobs"))
        },
    }


def stats(actual, predicted):
    matrix = [[0] * 3 for _ in LABELS]
    for a, b in zip(actual, predicted, strict=True):
        matrix[a][b] += 1
    classes = {}
    for i, name in enumerate(LABELS):
        tp = matrix[i][i]
        support = sum(matrix[i])
        chosen = sum(r[i] for r in matrix)
        classes[name] = {
            "support": support,
            "precision": tp / (chosen or 1),
            "recall": tp / (support or 1),
            "f1": 2 * tp / ((chosen + support) or 1),
        }
    return {
        "matrix": matrix,
        "classes": classes,
        "macro_f1": fmean(c["f1"] for c in classes.values()),
    }


def predict(score, low, high):
    return int(score >= low) + int(score >= high)


def calibrate(scores, labels):
    cuts = sorted({0.0, *scores, 101.0})

    def quality(pair):
        return stats(labels, [predict(s, *pair) for s in scores])["macro_f1"]

    return max(((lo, hi) for lo in cuts for hi in cuts if lo < hi), key=quality)


def scored(rows, n, split):
    results = {}
    for idx in sample(range(len(rows)), n):
        cv, job, label = rows[idx]
        try:
            score = ResumeMatcher(job).rank([Document(cv)])[0].score
        except InputError:
            score = None
        results[f"{split}-{idx:05}"] = {"score": score, "label": label}
        if len(results) % 10 == 0:
            write(f"{split}.progress.json", results)
            print(split, len(results), flush=True)
    valid = [r for r in results.values() if r["score"] is not None]
    if not valid:
        raise ValueError("No usable pairs")
    return results, [r["score"] for r in valid], [r["label"] for r in valid]


def run(validation_size, test_size):
    train, a = load("train")
    test, b = load("test")
    leak = overlap(train, test)
    print("Distinct normalized overlaps", leak, flush=True)
    val, vs, vl = scored(train, validation_size, "validation")
    cuts = calibrate(vs, vl)
    majority = Counter(y for _, _, y in train).most_common(1)[0][0]
    queries, scores, labels = scored(test, test_size, "test")
    counts = {
        "train": len(train),
        "test": len(test),
        "validation_sample": validation_size,
        "validation_retained": len(vs),
        "test_sample": test_size,
        "test_retained": len(labels),
        "input_errors": validation_size + test_size - len(labels) - len(vs),
    }
    metrics = {
        "counts": counts,
        "overlap": leak,
        "thresholds": cuts,
        "methods": {
            "ATS": stats(labels, [predict(s, *cuts) for s in scores]),
            "Majority": stats(labels, [majority] * len(scores)),
        },
    }
    save("classification", {"train": a, "test": b}, metrics, val | queries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--validation", type=int, default=60)
    parser.add_argument("--test", type=int, default=100)
    args = parser.parse_args()
    run(args.validation, args.test)
