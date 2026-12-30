"""Replay the local sample selection and verify scores without reusing the test split."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from resume_matcher import Document, ResumeMatcher
from revisited.presentation import Report

from .common import ROOT, digest, write
from .corpus import jobs, resumes
from .human import load
from .lexical import Lexical


def read(name):
    return json.loads((ROOT / name).read_text())


def check_human():
    expected = read("human.queries.json")
    candidates, docs, _, meta = load()
    if meta["sha256"] != read("human.manifest.json")["sources"]["human"]["sha256"]:
        raise ValueError("Human input changed")
    index = Lexical(candidates)
    ids = [int(key[1:]) - 1 for key in expected]
    for i in ids:
        scores = expected[f"q{i+1:03}"]["scores"]
        for method in ("TF-IDF", "BM25"):
            replay = index.scores(docs[i].body, method)
            if not np.array_equal(replay, [scores[method][str(k)] for k in index.ids]):
                raise ValueError("Lexical score mismatch")
    for k, text in candidates.items():
        ranked = ResumeMatcher(text).rank([docs[i] for i in ids])
        for row in ranked:
            key = f"q{ids[row.resume-1]+1:03}"
            if row.score != expected[key]["scores"]["ATS"][str(k)]:
                raise ValueError("ATS score mismatch")
    return len(ids) * len(candidates)


def check_scale(postings, archive):
    selected = read("scale.ids.json")
    sources = read("scale.manifest.json")["sources"]
    if (
        digest(postings) != sources["postings"]["sha256"]
        or digest(archive) != sources["resumes"]["sha256"]
    ):
        raise ValueError("Scale input changed")
    candidates, _ = jobs(postings, len(selected["jobs"]))
    t = perf_counter()
    docs, _, _ = resumes(archive, len(selected["resumes"]))
    parse = perf_counter() - t
    if list(candidates) != selected["jobs"] or list(docs) != selected["resumes"]:
        raise ValueError("Sample ID mismatch")
    print("Replay matched all selected IDs", flush=True)
    names = [f"Resume {i+1}" for i in range(len(docs))]
    pool = list(docs.values())
    t = perf_counter()
    report = Report.build(1, Document(next(iter(candidates.values()))), pool, names)
    report.detail(1, pool)
    build = perf_counter() - t
    timings = []
    for i in range(1, len(pool) + 1):
        t = perf_counter()
        detail = report.detail(i, pool)
        timings.append(1000 * (perf_counter() - t))
        if detail.overlap != report.rows[i - 1].overlap:
            raise ValueError("Report keyword mismatch")
    return {
        "selected_jobs": len(candidates),
        "selected_resumes": len(pool),
        "pdf_preparation_s": parse,
        "report_s": build,
        "detail_median_ms": float(np.median(timings)),
        "detail_p95_ms": float(np.percentile(timings, 95)),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--postings", type=Path, default=Path.home() / "Downloads/postings.csv"
    )
    p.add_argument(
        "--resumes", type=Path, default=Path.home() / "Downloads/Resume Dataset.zip"
    )
    args = p.parse_args()
    result = {"replayed_pairs_per_method": check_human()}
    print(result, flush=True)
    write("replay.json", result)
    result.update(check_scale(args.postings, args.resumes))
    write("replay.json", result)
    print(result)
