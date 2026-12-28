"""Put the original embedding model where FastEmbed 0.2.x looks for it.

FastEmbed 0.2.x downloads BAAI/bge-base-en from a Google Cloud Storage URL that now
returns 403. Qdrant publishes the same model on Hugging Face. See LEGACY.md.
"""

import hashlib

from fastembed.common.utils import define_cache_dir
from huggingface_hub import snapshot_download

REPO = "Qdrant/fast-bge-base-en"
REVISION = "c6080e5aaeee3b64f52aa336e414e74d168ff5a9"
MODEL_SHA256 = "897988473806adc40fae280c676f56dd4e79b402ec237609dbb078e5062c5913"

model_dir = define_cache_dir() / "fast-bge-base-en"
snapshot_download(
    REPO, revision=REVISION, local_dir=model_dir, local_dir_use_symlinks=False
)

digest = hashlib.sha256()
with open(model_dir / "model_optimized.onnx", "rb") as f:
    for chunk in iter(lambda: f.read(1 << 20), b""):
        digest.update(chunk)
if digest.hexdigest() != MODEL_SHA256:
    raise SystemExit(f"Unexpected model checksum in {model_dir}: {digest.hexdigest()}")
print(f"Model ready in {model_dir}")
