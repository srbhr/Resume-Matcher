"""Pinned files shared by setup and local inference."""

import hashlib
import os
from functools import lru_cache
from pathlib import Path

from ..errors import InferenceError

MODEL_NAME = "BAAI/bge-base-en"
REVISION = "c6080e5aaeee3b64f52aa336e414e74d168ff5a9"
MODEL_DIR = Path(
    os.environ.get("RM_MODEL_DIR", Path(__file__).resolve().parents[2] / ".models")
)
MODEL = "model_optimized.onnx"
TOKENIZER = "tokenizer.json"
CHECKSUMS = {
    "tokenizer_config.json": "9261e7d79b44c8195c1cada2b453e55b00aeb81e907a6664974b4d7776172ab3",
    MODEL: "897988473806adc40fae280c676f56dd4e79b402ec237609dbb078e5062c5913",
    TOKENIZER: "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
}


@lru_cache(maxsize=4)
def _digest(path: Path, stat: os.stat_result) -> str:
    """Cache only the digest of an unchanged local file."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checked_file(path: Path) -> Path:
    try:
        digest = _digest(path, path.stat())
    except OSError as exc:
        raise InferenceError("Missing model. Run python download_model.py.") from exc
    if digest != CHECKSUMS[path.name]:
        raise InferenceError(
            "Invalid model checksum. Run python download_model.py again."
        )
    return path
