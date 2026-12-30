"""Local dense retrieval and warm reranking. Only the encoder is memoized."""

from collections import Counter
from contextlib import closing
from itertools import batched
from time import perf_counter
from unittest.mock import patch

from qdrant_client import QdrantClient, models

from resume_matcher import ResumeMatcher
from resume_matcher.matching import evidence_lines
from resume_matcher.ranking import _node_vectors
from resume_matcher.similarity.embeddings import DIMENSIONS


def fusion(*lists):
    scores = Counter()
    for order in lists:
        for pos, key in enumerate(order, 1):
            scores[key] += 1 / (60 + pos)
    return sorted(scores, key=lambda k: (-scores[k], k))


def compare(jobs, lex, measure, index, counts, reps):
    start = perf_counter()
    ids = lex.ids
    vectors = []
    for batch in batched(ids, 32):
        vectors.extend(_node_vectors([jobs[k] for k in batch]))
    cache = dict(zip((jobs[k] for k in ids), vectors, strict=True))
    matchers = {k: ResumeMatcher(jobs[k]) for k in ids}
    with closing(QdrantClient(":memory:")) as client:
        client.create_collection(
            "jobs",
            vectors_config=models.VectorParams(
                size=DIMENSIONS, distance=models.Distance.COSINE
            ),
        )
        client.upsert(
            "jobs", points=models.Batch(ids=list(range(len(ids))), vectors=vectors)
        )
        index.update(
            dense_seconds=perf_counter() - start,
            vector_payload_bytes=len(ids) * DIMENSIONS * 4,
        )

        def dense(vector):
            hits = client.query_points(
                "jobs", query=vector, limit=min(100, len(ids)), with_payload=False
            ).points
            return [ids[p.id] for p in sorted(hits, key=lambda p: (-p.score, p.id))]

        def hybrid(text, vector):
            return fusion(
                lex.top(text, "TF-IDF", 100), lex.top(text, "BM25", 100), dense(vector)
            )

        def rerank(doc):
            lines = evidence_lines(doc)
            evidence = "\n".join(dict.fromkeys(line for line, _ in lines.values()))
            query, clean = _node_vectors([doc.body, evidence])
            pool = hybrid(doc.body, query)[:50]

            def lookup(texts):
                return [clean if text == evidence else cache[text] for text in texts]

            # Restrict substitution to this single-threaded benchmark. The native
            # ranker still calculates coverage, Qdrant cosine and the blend.
            with patch("resume_matcher.ranking._node_vectors", lookup):
                scores = {key: matchers[key].rank([doc])[0].score for key in pool}
            return sorted(pool, key=lambda k: (-scores[k], k))[:10]

        measure("Dense", lambda doc: dense(_node_vectors([doc.body])[0])[:10])
        measure(
            "Hybrid", lambda doc: hybrid(doc.body, _node_vectors([doc.body])[0])[:10]
        )
        measure("Hybrid + ATS", rerank)
        counts["ats_pairs"] = min(50, len(jobs)) * counts["sample_resumes"] * reps
        counts["ats_warmup_pairs"] = min(50, len(jobs))
