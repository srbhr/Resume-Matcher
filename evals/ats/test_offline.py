import unittest

from .common import sample
from .lexical import Lexical, tokens
from .metrics import gains, interval, measure, ranks


class EvaluationTests(unittest.TestCase):
    def test_direction_and_baselines(self):
        jobs = dict(enumerate(["C++ SQL", "SQL", "C#", ".NET", "painting"]))
        expected = gains(list(jobs), jobs)
        self.assertEqual(measure(expected, expected), {"ndcg": 1, "rho": 1})
        reversed_scores = {k: -v for k, v in expected.items()}
        self.assertEqual(measure(reversed_scores, expected)["rho"], -1)
        self.assertAlmostEqual(measure(reversed_scores, expected)["ndcg"], 0.61041736)
        self.assertEqual(tokens("C++ C# .NET"), ["c++", "c#", ".net"])
        for method in ("TF-IDF", "BM25"):
            self.assertEqual(Lexical(jobs).top("C++ SQL", method, 5), list(jobs))

    def test_ties_and_incomplete(self):
        truth = {1: 4, 2: 3, 3: 3, 4: 1, 5: 0}
        self.assertEqual(ranks(list(truth.values())), [1, 2.5, 2.5, 4, 5])
        tied = dict.fromkeys(reversed(truth), 1)
        self.assertEqual(measure(tied, truth), {"ndcg": 1, "rho": None})
        with self.assertRaises(ValueError):
            gains([1, 1, 3, 4, 5], truth)
        for scores in ({1: 2}, truth | {3: None}, truth | {1: float("nan")}):
            with self.assertRaises(ValueError):
                measure(scores, truth)

    def test_seed(self):
        self.assertEqual(sample(range(100), 5), [81, 14, 3, 94, 35])
        self.assertEqual(interval([0.5] * 5)["low"], 0.5)

    def test_thresholds_and_confusion_matrix(self):
        from .classify import calibrate, overlap, predict, stats

        self.assertEqual(calibrate([10, 20, 30], [0, 1, 2]), (20, 30))
        self.assertEqual([predict(n, 20, 30) for n in (19, 20, 29, 30)], [0, 1, 1, 2])
        summary = stats([0, 1, 2], [0, 0, 2])
        self.assertEqual(summary["matrix"], [[1, 0, 0], [1, 0, 0], [0, 0, 1]])
        self.assertAlmostEqual(summary["macro_f1"], 5 / 9)
        self.assertEqual(
            overlap([("C++   API", "java", 0)], [("c++ api", "c", 2)]),
            {"resumes": 1, "jobs": 0, "pairs": 0},
        )

    def test_multiline_csv_and_duplicates(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from .corpus import jobs

        with TemporaryDirectory() as directory:
            path = Path(directory) / "jobs.csv"
            path.write_text(
                'job_id,title,description\n1,Dev,"SQL\nand Python"\n1,Dev,R\n2,DEV,sql and python\n3,Dev,\n'
            )
            docs, counts = jobs(path, 1)
        self.assertEqual(docs, {"1": "Dev\nSQL\nand Python"})
        self.assertEqual(
            counts,
            {
                "raw_jobs": 4,
                "duplicate_content": 1,
                "duplicate_id": 1,
                "missing_fields": 1,
                "retained_jobs": 1,
            },
        )

    def test_incomplete_judgments_keep_the_other_annotator(self):
        from .human import judgments

        jobs = dict.fromkeys(range(1, 6))
        results, invalid, agreement = judgments(
            {0: {"ATS": dict.fromkeys(jobs, 0)}},
            [[[1, 1, 2, 3, 4]], [[1, 2, 3, 4, 5]]],
            jobs,
        )
        self.assertEqual(invalid, [[1, 1]])
        self.assertEqual(set(results["q001"]["raters"]), {2})
        self.assertFalse(agreement)

    def test_reciprocal_rank_fusion(self):
        from .dense import fusion

        self.assertEqual(fusion(["c", "a"], ["b", "a"]), ["a", "b", "c"])
