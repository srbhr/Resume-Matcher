"""Optional local ranking. The index stores vectors and ordinal IDs only."""

from collections.abc import Callable, Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass
from itertools import batched

import numpy as np

from .errors import InferenceError, InputError
from .matching import Criterion, EvidenceLines, assess_lines, criteria, evidence_lines
from .metrics import Embeddings, percent
from .parsing.documents import Document
from .similarity.embeddings import DIMENSIONS, text_windows
from .similarity.model import CHECKSUMS, MODEL_DIR, MODEL_NAME, checked_file

SKILL_WEIGHT = 0.70
BATCH_SIZE = 128


@dataclass(frozen=True)
class Rank:
    resume: int
    coverage: float | None
    similarity: float
    score: float


type Vectors = list[list[float]]


def _node_vectors(texts: list[str]) -> Vectors:
    model = Embeddings(texts)
    return [model[t].mean(axis=0).tolist() for t in texts]


def _vectorizer(fastembed: bool) -> Callable[[list[str]], Vectors]:
    if not fastembed:
        return _node_vectors

    try:
        from fastembed import TextEmbedding
    except ImportError as exc:
        raise InferenceError(
            "FastEmbed needs Python 3.14 and uv sync --locked --extra fastembed."
        ) from exc

    for name in CHECKSUMS:
        checked_file(MODEL_DIR / name)
    encoder = TextEmbedding(
        MODEL_NAME,
        specific_model_path=str(MODEL_DIR),
        local_files_only=True,
        providers=["CPUExecutionProvider"],
        threads=4,
    )

    def embed(texts: list[str]) -> Vectors:
        chunks = [text_windows(t) for t in texts]
        vectors = iter(
            encoder.embed([part for group in chunks for part in group], batch_size=8)
        )
        return [
            np.mean([next(vectors) for _ in group], axis=0).tolist() for group in chunks
        ]

    return embed


def similarities(
    queries: list[str], documents: list[str], limit: int, *, fastembed: bool = False
) -> list[list[tuple[int, float]]]:
    if limit < 1 or not queries or not documents:
        raise InputError("Provide resumes, jobs and a positive result limit.")
    vectors = _vectorizer(fastembed)(documents + queries)
    return _query(vectors[: len(documents)], vectors[len(documents) :], limit)


def _query(
    documents: Vectors, queries: Vectors, limit: int
) -> list[list[tuple[int, float]]]:
    try:
        from qdrant_client import QdrantClient, models
    except ImportError as exc:
        raise InferenceError(
            "Enable local ranking with uv sync --locked --extra search."
        ) from exc

    results = []
    with closing(QdrantClient(":memory:")) as client:
        client.create_collection(
            "documents",
            vectors_config=models.VectorParams(
                size=DIMENSIONS, distance=models.Distance.COSINE
            ),
        )
        client.upsert(
            "documents",
            points=[
                models.PointStruct(id=i, vector=vector)
                for i, vector in enumerate(documents)
            ],
        )
        for query in queries:
            hits = client.query_points(
                "documents",
                query=query,
                limit=min(limit, len(documents)),
                with_payload=False,
            )
            results.append([(int(p.id), percent(p.score)) for p in hits.points])
    return results


def rank_resumes(
    job: Document,
    resumes: list[Document],
    *,
    fastembed: bool = False,
    overrides: list[Criterion] | None = None,
) -> list[Rank]:
    """Score the whole pool before limiting. Break ties by original upload order."""
    if not resumes:
        raise InputError("Provide at least one resume.")
    numbered = ((i, evidence_lines(doc)) for i, doc in enumerate(resumes, 1))
    rows = score_resumes(job, numbered, fastembed=fastembed, overrides=overrides)
    return sorted(rows, key=lambda row: -row.score)


def score_resumes(
    job: Document,
    numbered: Iterable[tuple[int, EvidenceLines]],
    *,
    fastembed: bool = False,
    overrides: list[Criterion] | None = None,
) -> Iterator[Rank]:
    """Stream all scores in input order. Keep only one batch and the job vector."""
    requirements = criteria(job.body) if overrides is None else overrides
    embed = _vectorizer(fastembed)
    query: Vectors = []
    for batch in batched(numbered, BATCH_SIZE):
        texts = [
            "\n".join(dict.fromkeys(line for line, _ in lines.values()))
            for _, lines in batch
        ]
        usable = [i for i, text in enumerate(texts) if text]
        scores = [0.0] * len(batch)
        if usable:
            inputs = [texts[i] for i in usable]
            if query:
                vectors = embed(inputs)
            else:
                # Include the job on the first call to avoid a second Node launch.
                *vectors, job_vector = embed([*inputs, job.body])
                query = [job_vector]
            for i, similarity in _query(vectors, query, len(usable))[0]:
                scores[usable[i]] = max(0.0, similarity)
        for (number, lines), similarity in zip(batch, scores, strict=True):
            coverage = assess_lines(lines, requirements).score
            score = (
                similarity
                if coverage is None
                else (SKILL_WEIGHT * coverage + (1 - SKILL_WEIGHT) * similarity)
            )
            yield Rank(number, coverage, similarity, round(score, 2))
