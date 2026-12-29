"""A missing measure must remain visible in a pairwise comparison."""

import unittest

from tools.evaluate_matching import CASES, evaluate, order, read_cases


class RankingTests(unittest.TestCase):
    def test_ties_and_unavailable_scores_do_not_count_as_wins(self) -> None:
        for values, expected in (
            ((0, 0), "tie"),
            ((90, 80), "win"),
            ((0, 1), "loss"),
            ((None, 1), "unavailable"),
            ((10, None), "unavailable"),
        ):
            self.assertEqual(order(*values), expected)

    def test_ranking_uses_the_real_comparison(self) -> None:
        cases = read_cases(CASES)
        self.assertEqual(len(cases), len({pair.id for pair in cases}))
        result = evaluate([cases[0]])
        self.assertEqual(result["pairs"]["backend"]["skills"], [100.0, 50.0])
        for counts in result["summary"].values():
            self.assertEqual(sum(counts.values()), 1)
