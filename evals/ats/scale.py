"""Single-client warm queries. No supervised relevance claims on unjudged jobs."""

import argparse
import pickle
import resource
import subprocess
import sys
from pathlib import Path
from time import perf_counter

import numpy as np

from .common import save, source, write
from .corpus import jobs, resumes
from .lexical import Lexical


def bench(run, docs, reps):
    run(next(iter(docs.values())))
    timings, results = [], {}
    for _ in range(reps):
        for i, doc in enumerate(docs.values()):
            start = perf_counter()
            ids = run(doc)
            ms = (perf_counter() - start) * 1000
            key = f"q{i+1:03}"
            if len(set(ids)) != 10 or (key in results and ids != results[key]["top"]):
                raise ValueError("Incomplete or unstable top ten")
            results.setdefault(key, {"top": ids, "ms": []})["ms"].append(ms)
            timings.append(ms)
    return (
        {
            "p50_ms": float(np.median(timings)),
            "p95_ms": float(np.percentile(timings, 95)),
            "qps": 1000 / float(np.mean(timings)),
            "calls": len(timings),
            "failures": 0,
        },
        results,
    )


def run(args):
    if args.queries < 1 or args.jobs < 10 or args.reps < 1:
        raise ValueError("Use at least 10 jobs, one query and one repetition")
    postings, a = source("postings.csv", args.postings)
    archive, b = source("Resume Dataset.zip", args.resumes)
    candidates, counts = jobs(postings, args.jobs)
    docs, pdf_counts, c = resumes(archive, args.queries)
    counts.update(pdf_counts)
    if not docs:
        raise ValueError("No usable PDFs")
    name = "dense" if args.dense else "scale"
    write(name + ".ids.json", {"jobs": list(candidates), "resumes": list(docs)})
    counts.update(
        sample_jobs=len(candidates),
        sample_resumes=len(docs),
        possible_pairs=len(candidates) * len(docs),
    )
    t = perf_counter()
    lex = Lexical(candidates)
    lexical_seconds = perf_counter() - t
    index = {
        "lexical_seconds": lexical_seconds,
        "lexical_serialized_bytes": len(pickle.dumps(lex, protocol=5)),
    }
    opaque = {k: f"j{i:05}" for i, k in enumerate(lex.ids)}
    methods, queries = {}, {}

    def time_method(method, fn):
        metrics, rows = bench(fn, docs, args.reps)
        for key, row in rows.items():
            row["top"] = [opaque[k] for k in row["top"]]
            queries.setdefault(key, {})[method] = row
        methods[method] = metrics
        print(method, metrics, flush=True)

    for method in ("TF-IDF", "BM25"):
        time_method(method, lambda doc, method=method: lex.top(doc.body, method, 10))
    if args.dense:
        from .dense import compare

        compare(candidates, lex, time_method, index, counts, args.reps)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    try:
        cpu = subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        import platform

        cpu = platform.machine()
    metrics = {
        "cpu": cpu,
        "concurrency": 1,
        "warmups": 1,
        "repetitions": args.reps,
        "index": index,
        "counts": counts,
        "methods": methods,
        "peak_parent_mib": peak / (1024**2 if sys.platform == "darwin" else 1024),
    }
    save(name, {"postings": a, "resumes": b, "annotations": c}, metrics, queries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--postings", type=Path, default=Path.home() / "Downloads/postings.csv"
    )
    parser.add_argument(
        "--resumes", type=Path, default=Path.home() / "Downloads/Resume Dataset.zip"
    )
    parser.add_argument("--jobs", type=int, default=10000)
    parser.add_argument("--queries", type=int, default=100)
    parser.add_argument("--reps", type=int, default=2)
    parser.add_argument("--dense", action="store_true")
    run(parser.parse_args())
