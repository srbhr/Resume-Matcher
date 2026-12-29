"""The two English tagging passes needed for Classic-compatible comparisons."""

import re
from functools import cache
from threading import Lock
from typing import TYPE_CHECKING

from ..errors import InferenceError

if TYPE_CHECKING:
    from spacy.language import Language

_LOCK = Lock()
REGEX_PATTERNS = {
    "email_pattern": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    "phone_pattern": r"\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}",
    "link_pattern": r"\b(?:https?://|www\.)\S+\b",
}


@cache
def _tagger(name: str) -> Language:
    try:
        import spacy

        return spacy.load(name, enable=["tok2vec", "tagger", "attribute_ruler"])
    except (ImportError, OSError) as exc:
        raise InferenceError("Install the classic extra for noun comparison.") from exc


def extract_nouns(text: str) -> list[str]:
    with _LOCK:
        medium = _tagger("en_core_web_md")
        small = _tagger("en_core_web_sm")
        with medium.memory_zone(), small.memory_zone():
            # Both cleanup passes affect the historical noun order and counts.
            for _ in range(2):
                for pattern in REGEX_PATTERNS.values():
                    text = re.sub(pattern, "", text)
                for token in medium(text):
                    if token.pos_ == "PUNCT":
                        text = text.replace(token.text, "")
            return [
                token.text for token in small(text) if token.pos_ in {"NOUN", "PROPN"}
            ]
