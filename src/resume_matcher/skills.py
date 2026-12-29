"""A small, editable English skill vocabulary. Preserve technical punctuation."""

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .errors import InputError

MAX_LINES = 300
MAX_SKILLS = 40


def validate_skills(skills: list[str]) -> None:
    if len(skills) > MAX_SKILLS or any(
        not word.strip() or len(word) > 100 for word in skills
    ):
        raise InputError(
            f"Use up to {MAX_SKILLS} non-empty skills of at most 100 characters each."
        )


def normalize(value: str) -> str:
    text = unicodedata.normalize("NFKC", value)
    return re.sub("[‐‑‒–—−]", "-", text).replace("’", "'")


def _catalog() -> dict[str, str]:
    aliases = {}
    for row in (
        Path(__file__).with_suffix(".txt").read_text(encoding="utf-8").splitlines()
    ):
        if row and not row.startswith("#"):
            canonical, *variants = row.split("|")
            for term in (canonical, *variants):
                alias = normalize(term).casefold()
                if alias in aliases:
                    raise ValueError(f"Duplicate skill alias: {alias}")
                aliases[alias] = canonical
    return aliases


ALIASES = _catalog()


def pattern(terms: list[str]) -> re.Pattern[str]:
    # Consume the longest term first so "Java EE" and "Java" do not both fire.
    options = "|".join(re.escape(term) for term in sorted(terms, key=len, reverse=True))
    return re.compile(r"(?<![\w.+#])(?:" + options + r")(?![\w+#]|\.\w)", re.IGNORECASE)


_CATALOG_PATTERN = pattern(list(ALIASES))


@dataclass(frozen=True)
class Mention:
    skill: str
    start: int
    end: int
    alias: bool


_ORDINARY_USE = {
    "c": re.compile(r"[- ](?:level|suite)\b", re.IGNORECASE),
    "r": re.compile(r"\s*&\s*d\b", re.IGNORECASE),
    "excel": re.compile(r"\s+(?:at|in|when)\b", re.IGNORECASE),
    "react": re.compile(r"\s+to\b", re.IGNORECASE),
    "rest": re.compile(r"\s+of\b", re.IGNORECASE),
    "go": re.compile(
        r"(?:\s+|-)(?:to|on|into|for|with|live|beyond|through|above|out|back)\b",
        re.IGNORECASE,
    ),
}


_TOOL_CONTEXT = re.compile(
    r"\b(?:use|used|using|in|via|with|learned|including)\s+$", re.IGNORECASE
)


def mentions(text: str, custom: dict[str, str] | None = None) -> Iterator[Mention]:
    aliases = ALIASES if not custom else ALIASES | custom
    matcher = _CATALOG_PATTERN if not custom else pattern(list(aliases))
    for hit in matcher.finditer(text):
        word = hit.group()
        key = word.casefold()
        if key not in aliases:
            continue
        ordinary = _ORDINARY_USE.get(key)
        if ordinary and ordinary.match(text, hit.end()):
            context = text[max(0, hit.start() - 20) : hit.start()]
            if key not in {"excel", "react", "go"} or not _TOOL_CONTEXT.search(context):
                continue
        if key in {"r", "c"} and word.islower() and text.strip().casefold() != key:
            continue
        yield Mention(
            aliases[key], hit.start(), hit.end(), key != aliases[key].casefold()
        )
