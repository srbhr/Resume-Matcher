"""Reconstruct ordered vacancy IDs from the annotation arrays, never execute them."""

import argparse
import ast
import csv
import io
import re
from concurrent.futures import ThreadPoolExecutor
from statistics import fmean
from zipfile import ZipFile

from resume_matcher import Document, InputError, ResumeMatcher, parse_bytes

from .common import save, source
from .lexical import Lexical
from .metrics import gains, interval, measure, summarize


def load():
    path, meta = source("human.zip")
    with ZipFile(path) as z:
        prefix = next(
            k.removesuffix("5_vacancies.csv")
            for k in z.namelist()
            if k.endswith("/5_vacancies.csv")
        )
        data = z.read(prefix + "5_vacancies.csv").decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(data)))
        if [r["id"] for r in rows] != ["8", "37", "90", "207", "499"]:
            raise ValueError("Review vacancy position mapping")
        jobs = {
            i: r["job_title"] + "\n" + r["job_description"]
            for i, r in enumerate(rows, 1)
        }
        text = z.read(prefix + "annotations-for-the-first-30-vacancies.txt").decode()
        if "for every CV vacancies 1-5 are ranked from the best" not in text:
            raise ValueError("Check annotation direction")
        parts = re.split(r"ANNOTATOR_[12]_RANKINGS\s*=", text)[1:]
        annotations = [ast.literal_eval(part.strip()) for part in parts]
        if [len(a) for a in annotations] != [30, 30]:
            raise ValueError("Check annotation counts")
        data = [z.read(prefix + f"CV/{i}.docx") for i in range(1, 31)]

    def parse(blob):
        try:
            return parse_bytes(blob, ".docx")
        except InputError:
            return None

    with ThreadPoolExecutor(4) as pool:
        docs = list(pool.map(parse, data))
    return jobs, docs, annotations, meta


def score(jobs, docs, lexical_only):
    index = Lexical(jobs)
    ids = [i for i, d in enumerate(docs) if d is not None]
    by_query = {i: {} for i in ids}
    for i in ids:
        for method in ("TF-IDF", "BM25"):
            by_query[i][method] = dict(
                zip(index.ids, index.scores(docs[i].body, method).tolist(), strict=True)
            )
    if not lexical_only:
        for k, text in jobs.items():
            rows = ResumeMatcher(Document(text)).rank([docs[i] for i in ids])
            for row in rows:
                by_query[ids[row.resume - 1]].setdefault("ATS", {})[k] = row.score

    return by_query


def judgments(by_query, annotations, jobs):
    queries, invalid, agreement = {}, [], []
    for i, scores in by_query.items():
        evaluated = {}
        labels = {}
        for a, arrays in enumerate(annotations, 1):
            try:
                labels[a] = gains(arrays[i], jobs)
            except ValueError:
                invalid.append([i + 1, a])
                continue
            evaluated[a] = {m: measure(s, labels[a]) for m, s in scores.items()}
        if len(labels) == 2:
            agreement.append(measure(labels[1], labels[2]))
        queries[f"q{i+1:03}"] = {"scores": scores, "raters": evaluated, "gains": labels}
    return queries, invalid, agreement


def aggregate(queries, complete, methods):
    results = {}
    for name in methods:
        groups = [
            [q["raters"][a][name] for q in queries.values() if a in q["raters"]]
            for a in (1, 2)
        ]
        results[name] = {
            f"rater_{i}": summarize(rows) for i, rows in enumerate(groups, 1)
        }
        results[name]["pooled"] = summarize(groups[0] + groups[1])
        results[name]["paired"] = summarize(
            [r[name] for q in complete for r in q["raters"].values()]
        )
    return results


def paired_deltas(complete):
    deltas = {}
    if complete:
        for key in ("ndcg", "rho"):
            differences = []
            for q in complete:
                pairs = [(r["ATS"][key], r["BM25"][key]) for r in q["raters"].values()]
                if all(None not in pair for pair in pairs):
                    differences.append(fmean(a - b for a, b in pairs))
            deltas[key] = interval(differences)
    return deltas


def evaluate(lexical_only=False):
    jobs, docs, annotations, meta = load()
    by_query = score(jobs, docs, lexical_only)
    queries, invalid, agreement = judgments(by_query, annotations, jobs)
    complete = [q for q in queries.values() if len(q["raters"]) == 2]
    methods = list(next(iter(by_query.values())))
    results = aggregate(queries, complete, methods)
    deltas = paired_deltas(complete) if "ATS" in methods else {}
    counts = {
        "raw": 30,
        "retained": len(by_query),
        "parse_failures": 30 - len(by_query),
        "complete": len(complete),
        "invalid_duplicate_ids": invalid,
        "jobs": 5,
        "missing_scores": 0,
        "ats_pairs": 0 if lexical_only else len(by_query) * 5,
    }
    metrics = {
        "counts": counts,
        "methods": results,
        "agreement": summarize(agreement),
        "differences": deltas,
    }
    save("baseline" if lexical_only else "human", {"human": meta}, metrics, queries)
    print({m: r["paired"] for m, r in results.items()}, deltas)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--lexical-only", action="store_true")
    evaluate(parser.parse_args().lexical_only)
