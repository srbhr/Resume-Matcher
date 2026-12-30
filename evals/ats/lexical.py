"""Candidate-only document frequencies and sparse postings shared by both baselines."""

import math
from collections import Counter, defaultdict

import numpy as np

from resume_matcher.metrics import WORDS


def tokens(text):
    return WORDS.findall(text.casefold())


class Lexical:
    def __init__(self, candidates):
        self.ids = sorted(candidates)
        self.postings = {}
        raw = defaultdict(list)
        lengths = []
        for i, key in enumerate(self.ids):
            bag = Counter(tokens(candidates[key]))
            lengths.append(bag.total())
            for term, count in bag.items():
                raw[term].append((i, count))
        n = len(self.ids)
        if not n or not sum(lengths):
            raise ValueError("Need candidates with words")
        norm = np.zeros(n)
        penalty = 1.5 * (0.25 + 0.75 * np.array(lengths) / np.mean(lengths))
        for term, hits in raw.items():
            idx, freq = np.asarray(hits, dtype=np.int32).T
            df = len(idx)
            idf = 1 + math.log((1 + n) / (1 + df))
            weights = freq * idf
            norm[idx] += weights**2
            bm = (
                math.log1p((n - df + 0.5) / (df + 0.5))
                * freq
                * 2.5
                / (freq + penalty[idx])
            )
            self.postings[term] = (idx, idf, weights, bm)
        norm = np.sqrt(norm)
        for idx, _, weights, _ in self.postings.values():
            weights /= norm[idx]

    def scores(self, text, method):
        result = np.zeros(len(self.ids))
        norm = 0.0
        for term, count in Counter(tokens(text)).items():
            if term not in self.postings:
                continue
            idx, idf, weights, bm = self.postings[term]
            if method == "BM25":
                result[idx] += bm * count
            elif method == "TF-IDF":
                norm += (count * idf) ** 2
                result[idx] += weights * count * idf
            else:
                raise ValueError(method)
        if norm:
            result /= math.sqrt(norm)
        return result

    def top(self, text, method, k):
        scores = self.scores(text, method)
        return [self.ids[i] for i in np.argsort(-scores, stable=True)[:k]]
