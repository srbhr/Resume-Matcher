"""Local inference contracts. These require the pinned model, never a provider."""

import tempfile
import unittest
from pathlib import Path

import numpy as np

from resume_matcher.similarity.embeddings import embed, get_score, tokenize
from resume_matcher.similarity.model import checked_file


class InferenceTests(unittest.TestCase):
    def test_inference_preserves_order_and_normalization(self) -> None:
        texts = ["Carbon accounting", "Python programming", "Carbon accounting"]
        vectors = embed(texts)
        self.assertEqual(vectors.shape, (3, 768))
        np.testing.assert_array_equal(vectors[0], vectors[2])
        np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-6)
        self.assertLess(float(vectors[0] @ vectors[1]), 0.95)
        self.assertAlmostEqual(get_score(texts[1], texts[1])[0].score, 1, places=5)

    def test_model_has_a_512_token_window_with_special_tokens(self) -> None:
        for count in (509, 510, 511):
            tokens = tokenize("yes " * count)
            self.assertEqual(len(tokens), count + 2)
            self.assertEqual((tokens[0], tokens[-1]), (101, 102))
        with self.assertRaises(ValueError):
            embed([" "])

    def test_a_bad_download_is_never_loaded(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, "tokenizer.json")
            with self.assertRaisesRegex(RuntimeError, "download-model"):
                checked_file(path)
            path.write_text("{}")
            with self.assertRaisesRegex(RuntimeError, "checksum"):
                checked_file(path)
