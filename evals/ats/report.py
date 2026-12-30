"""Generate a private local report from metrics. No document text or source IDs."""

import json
from statistics import fmean

from .common import ROOT, write


def read(name):
    return json.loads((ROOT / name).read_text())


def errors(queries):
    def gap(query):
        return fmean(
            row["ATS"]["ndcg"] - row["BM25"]["ndcg"] for row in query["raters"].values()
        )

    rows = [q for q in queries.values() if len(q["raters"]) == 2]
    lines = []
    for i, q in enumerate(sorted(rows, key=gap)[:3], 1):

        def top(method, q=q):
            scores = q["scores"][method]
            return min(scores, key=lambda k: (-scores[k], int(k)))

        def places(method, q=q, top=top):
            return " and ".join(
                str(5 - gains[top(method)]) for gains in q["gains"].values()
            )

        lines.append(
            f"| {i} | {q['scores']['ATS'][top('ATS')]:.2f} | {places('ATS')} | {places('BM25')} | {gap(q):+.3f} |"
        )
    return lines


def ranking(data):
    counts = data["counts"]
    lines = [
        "## Five jobs ranked for each resume",
        "",
        (
            f"The [Vanetik dataset](https://github.com/NataliaVanetik/vacancy-resume-matching-dataset) supplied {counts['raw']} CVs. "
            f"The parser retained {counts['retained']}. The first reviewer repeated a vacancy in two lists. "
            f"The main comparison uses {counts['complete']} CVs with two valid rankings each. "
            "The individual columns keep every valid ranking for each reviewer."
        ),
        "",
        "| Method | Reviewer 1 NDCG | Reviewer 2 NDCG | Paired NDCG@5 | Paired Spearman |",
        "|---|---:|---:|---:|---:|",
    ]
    winner = max(data["methods"], key=lambda m: data["methods"][m]["paired"]["ndcg"])
    lines[2:2] = [
        f"**{winner} had the highest average NDCG@5** on the paired human rankings. NDCG gives more weight to the first few results. A score of 1 means the order matches the reviewer’s ranking exactly.",
        "",
    ]
    for name, r in data["methods"].items():
        lines.append(
            f"| {name} | {r['rater_1']['ndcg']:.3f} | {r['rater_2']['ndcg']:.3f} | {r['paired']['ndcg']:.3f} | {r['paired']['rho']:.3f} |"
        )
    lines += [
        "",
        (
            f"Reviewer agreement averaged {data['agreement']['rho']:.3f} on Spearman’s scale. Higher scores mean closer agreement. "
            f"The evaluation recorded {counts['missing_scores']} missing scores and "
            f"{sum(m['paired']['rho_undefined'] for m in data['methods'].values())} undefined paired correlations."
        ),
        "",
    ]
    for key, label in [("ndcg", "NDCG@5"), ("rho", "Spearman")]:
        delta = data["differences"].get(key)
        if delta:
            lines.append(
                f"- ATS minus BM25 on {label} averaged {delta['mean']:+.3f}. The 95% bootstrap interval was [{delta['low']:+.3f}, {delta['high']:+.3f}]."
            )
    if "ATS" in data["methods"]:
        lines += [
            "",
            (
                "The bootstrap resampled whole CVs with both judgments 2,000 times using seed 42. "
                "The five vacancies stayed fixed. This small sample cannot establish performance across other roles or in the reverse task of ranking applicants for one job."
            ),
            "",
            "### Where rankings diverged",
            "",
            "These are the three largest NDCG losses against BM25. The two positions show how the reviewers ranked each method’s first choice. Position 1 is best.",
            "",
            "| Case | ATS top score | Reviewers’ positions for ATS pick | Positions for BM25 pick | NDCG difference |",
            "|---|---:|---:|---:|---:|",
            *errors(read("human.queries.json")),
            "",
            (
                "Compare the current blend with skill coverage alone, similarity alone and BM25 on new vacancies. "
                "For the app’s direction, have reviewers independently rank the same applicants per job before changing weights."
            ),
        ]
    return lines


def classification(data):
    c = data["counts"]
    overlap = data["overlap"]
    low, high = data["thresholds"]
    lines = [
        "## Pair classification",
        "",
        (
            f"The [fit dataset](https://huggingface.co/datasets/cnamuangtoun/resume-job-description-fit) supplied {c['train']:,} training and {c['test']:,} test pairs. "
            f"Cutoffs of {low:.2f} and {high:.2f} maximized macro F1 on {c['validation_retained']} training examples held out for calibration. "
            f"The test used {c['test_retained']} sampled pairs once. There were {c['input_errors']} input failures."
        ),
        "",
        (
            f"The splits share {overlap['resumes']} distinct normalized resumes, {overlap['jobs']} jobs and {overlap['pairs']} exact pairs. "
            "Resume overlap limits claims about unseen applicants. The source does not establish who assigned the labels."
        ),
        "",
        "| Method | Macro F1 | Label | Precision | Recall | F1 | Support | Predictions in label order |",
        "|---|---:|---|---:|---:|---:|---:|---|",
    ]
    for method, result in data["methods"].items():
        for (label, m), row in zip(
            result["classes"].items(), result["matrix"], strict=True
        ):
            lines.append(
                f"| {method} | {result['macro_f1']:.3f} | {label} | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f} | {m['support']} | {row} |"
            )
    missed = data["methods"]["ATS"]["matrix"][0][2]
    lines += [
        "",
        f"Each matrix row gives predictions in the order No Fit, Potential Fit, Good Fit. The ATS classified {missed} No Fit examples as Good Fit. The app does not use these cutoffs.",
    ]
    return lines


def performance(data):
    counts = data["counts"]
    idx = data["index"]
    lines = [
        f"### {counts['sample_jobs']:,} jobs and {counts['sample_resumes']} resumes",
        "",
        (
            f"{counts['possible_pairs']:,} possible pairs. The benchmark made {counts.get('ats_pairs',0):,} timed ATS pair calls and {counts.get('ats_warmup_pairs',0)} warm-up pair calls. "
            f"The shared lexical index took {idx['lexical_seconds']:.3f} s to build and serialized to {idx['lexical_serialized_bytes']/2**20:.2f} MiB. "
            f"Peak Python process memory was {data['peak_parent_mib']:.1f} MiB including data preparation. Child processes are excluded."
        ),
        "",
        "| Method | Queries | p50 ms | p95 ms | Queries/s | Failures |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, r in data["methods"].items():
        lines.append(
            f"| {name} | {r['calls']} | {r['p50_ms']:.2f} | {r['p95_ms']:.2f} | {r['qps']:.2f} | {r['failures']} |"
        )
    if "dense_seconds" in idx:
        lines += [
            "",
            (
                f"The in-memory Qdrant index and job encodings took {idx['dense_seconds']:.2f} s to prepare. Float32 vectors alone occupy {idx['vector_payload_bytes']:,} bytes. "
                "Hybrid combines the first 100 results from each retriever by reciprocal rank with constant 60. ATS reorders its first 50 using cached job vectors and a fresh query encoding. "
                "The local encoder starts Node for each query. These times include startup, encoding, retrieval and any reranking."
            ),
        ]
    return lines


def main():
    stages = [
        s
        for s in ("human", "classification", "scale", "dense")
        if (ROOT / f"{s}.metrics.json").exists()
    ]
    if "human" not in stages:
        stages.insert(0, "baseline")
    manifests = {s: read(f"{s}.manifest.json") for s in stages}
    metrics = {s: read(f"{s}.metrics.json") for s in stages}
    first = manifests[stages[0]]
    lines = [
        "# Resume Matcher evaluation",
        "",
        f"The local run used scoring code from commit {first['commit'][:10]}, Python {first['python']} and seed {first['seed']}.",
        "",
        *ranking(metrics[stages[0]]),
    ]
    if "classification" in metrics:
        lines += ["", *classification(metrics["classification"])]
    if "scale" in metrics:
        run = metrics["scale"]
        c = run["counts"]
        lines += [
            "",
            "## Time to retrieve ten jobs",
            "",
            (
                f"On {run['cpu']}, one client ran one warm-up per method and {run['repetitions']} passes over each sample. "
                "The jobs have no relevance judgments for these resumes. Timing starts after PDF parsing. Other local tasks could affect these measurements."
            ),
            "",
            (
                f"Of {c['raw_jobs']:,} postings, {c['missing_fields']} lacked fields, {c.get('duplicate_id',0)} repeated IDs and {c['duplicate_content']:,} repeated normalized content. "
                f"Sampling used {c['retained_jobs']:,} jobs and a ZIP with {c['raw_pdfs']:,} PDFs. "
                f"Of {c['attempted_pdfs']} attempted PDFs, {c.get('invalid_pdf',0)} failed parsing or evidence checks."
            ),
            "",
            *performance(run),
        ]
    if "dense" in metrics:
        lines += ["", *performance(metrics["dense"])]
    if (ROOT / "replay.json").exists():
        replay = read("replay.json")
        metrics["replay"] = replay
        lines += [
            "",
            "## Real folder workload",
            "",
            f"Replaying the human benchmark reproduced all {replay['replayed_pairs_per_method']} pair scores per method.",
        ]
        if "report_s" in replay:
            lines += [
                "",
                (
                    f"Seed 42 reproduced the selected IDs. PDF preparation including archive checks took {replay['pdf_preparation_s']:.2f} s. "
                    f"For one sampled job and {replay['selected_resumes']} parsed resumes, building the ranking and first detail took {replay['report_s']:.2f} s. "
                    f"Opening a detail took {replay['detail_median_ms']:.2f} ms at the median and {replay['detail_p95_ms']:.2f} ms at p95. These are backend times before browser rendering."
                ),
            ]
    lines += [
        "",
        "## What to optimize first",
        "",
        "The app parses files with four readers and caches completed rankings for each session. Opening a different resume only builds its highlights and explanation. Opening a new job still encodes the same resume pool again. Test a session-local cache of evidence vectors next. Compare the cold and second-job timings on identical documents and check every score before adopting it.",
        "",
        "## Scope",
        "",
        (
            "The ATS uses full-job similarity and the existing skill rules. Keyword highlights do not affect scores. "
            "The run omitted the optional cross-encoder and full-corpus dense indexing. Keep the source data and query files local."
        ),
    ]
    write("manifest.json", manifests)
    write("metrics.json", metrics)
    (ROOT / "report.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
