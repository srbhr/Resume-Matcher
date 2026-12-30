"""BGE cosine similarity, with one local ONNX session per batch."""

import json
import subprocess
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import NamedTuple

import numpy as np
from numpy.typing import NDArray
from tokenizers import Encoding, Tokenizer

from ..errors import InferenceError, InputError
from .model import MODEL, MODEL_DIR, TOKENIZER, checked_file

WINDOW = 512
DIMENSIONS = 768
WORKER = Path(__file__).with_name("encode.cjs")
type Vectors = NDArray[np.float32]


@cache
def _tokenizer() -> Callable[[str], Encoding]:
    tokenizer = Tokenizer.from_file(str(checked_file(MODEL_DIR / TOKENIZER)))
    # FastEmbed requires the pre-1.0 tokenizer API on Python 3.14.
    if hasattr(tokenizer, "compile"):
        tokenizer = tokenizer.compile()
    return tokenizer.encode


def _encoding(text: str) -> Encoding:
    if not text.strip():
        raise InputError("Cannot embed empty text.")
    encoded = _tokenizer()(text)
    if len(encoded.ids) <= 2:
        raise InputError("No tokens found in the input.")
    return encoded


def tokenize(text: str) -> list[int]:
    """Return untruncated BERT IDs including the boundary tokens."""
    return _encoding(text).ids


def text_windows(text: str) -> list[str]:
    """FastEmbed accepts text, so split on token boundaries before it truncates."""
    offsets = _encoding(text).offsets[1:-1]
    width = WINDOW - 2
    return [
        text[offsets[i][0] : offsets[min(i + width, len(offsets)) - 1][1]]
        for i in range(0, len(offsets), width)
    ]


def windows(text: str) -> list[tuple[int, ...]]:
    ids = tokenize(text)
    width = WINDOW - 2
    return [
        (ids[0], *ids[start : min(start + width, len(ids) - 1)], ids[-1])
        for start in range(1, len(ids) - 1, width)
    ]


def encode(sequences: list[tuple[int, ...]]) -> Vectors:
    """Return normalized CLS vectors. Never pass resume text on a command line."""
    if not sequences:
        return np.empty((0, DIMENSIONS), dtype=np.float32)
    unique = dict.fromkeys(sequences)
    model = checked_file(MODEL_DIR / MODEL)
    try:
        result = subprocess.run(
            ["node", str(WORKER), str(model)],
            input=json.dumps(list(unique)).encode(),
            capture_output=True,
            timeout=120,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise InferenceError(
            "Local inference failed. Check Node.js and run npm ci --ignore-scripts."
        ) from exc
    if len(result.stdout) != len(unique) * DIMENSIONS * 4:
        raise InferenceError("Unexpected response size from the local model.")
    vectors = np.frombuffer(result.stdout, dtype=np.float32).reshape(-1, DIMENSIONS)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms == 0).any():
        raise InferenceError("The local model returned invalid vectors.")
    indices = {key: i for i, key in enumerate(unique)}
    return (vectors / norms)[[indices[key] for key in sequences]]


def embed(texts: list[str]) -> Vectors:
    """Reproduce the first 512-token window of the historical scorer."""
    return encode([windows(text)[0] for text in texts])


class Hit(NamedTuple):
    score: float


def get_score(resume_string: str, job_description_string: str) -> list[Hit]:
    resume, job = embed([resume_string, job_description_string])
    return [Hit(float(resume @ job))]
