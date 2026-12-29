"""Skill coverage tests use synthetic claims, independent of actual hiring decisions."""

import unittest

from scripts.matching import assess, criteria, manual_criteria


def grades(resume: str, job: str) -> dict[str, str]:
    return {item.skill: item.status for item in assess(resume, criteria(job)).items}


class RequirementsTests(unittest.TestCase):
    def test_job_sections_and_duplicate_aliases(self) -> None:
        job = (
            "About us\nOur AWS team uses Azure.\nMinimum qualifications\n"
            "• Python, SQL, Amazon Web Services\nPreferred qualifications\n"
            "• AWS, Docker\nBenefits\nDiscounts on Excel courses."
        )
        result = assess("Skills\nPython and AWS", criteria(job))
        self.assertEqual(
            [row.skill for row in result.items], ["Python", "SQL", "AWS", "Docker"]
        )
        self.assertEqual(
            [row.priority for row in result.items], ["required"] * 3 + ["preferred"]
        )
        self.assertEqual(result.required, 66.67)
        self.assertEqual(result.preferred, 0)
        self.assertEqual(result.score, 53.33)
        self.assertEqual(result.items[0].job_line, 4)
        self.assertEqual(result.items[0].resume_line, 2)

    def test_required_group_matters_more_than_preferred(self) -> None:
        reqs = criteria("Required: Python. Preferred: Go, SQL, Kubernetes.")
        self.assertEqual(assess("Built Python APIs.", reqs).score, 80)
        self.assertEqual(assess("Go SQL K8s", reqs).score, 20)

    def test_alternative_groups_need_only_one_match(self) -> None:
        for job in (
            "Python or Java",
            "React, Vue, or Angular",
            "one of Python, Java, Go",
        ):
            with self.subTest(job=job):
                reqs = criteria("Must have: " + job)
                self.assertEqual(len(reqs), 1)
                self.assertEqual(assess("Built with Vue.js and Java.", reqs).score, 100)
        self.assertEqual(assess("Python", criteria("Python and SQL or Java")).score, 50)

    def test_choice_groups_are_independent_and_wrap_across_lines(self) -> None:
        for job, expected in [
            ("one of Python, Java, or Go", [("Python", "Java", "Go")]),
            ("Python or Go, SQL or C#", [("Python", "Go"), ("SQL", "C#")]),
            ("Languages such as Python, Ruby and Java.", [("Python", "Ruby", "Java")]),
            (
                "Languages: HTML, CSS and JavaScript",
                [("HTML",), ("CSS",), ("JavaScript",)],
            ),
            (
                "At least one framework (JSF, Wicket,\nGWT, Spring MVC).",
                [("JSF", "Wicket", "GWT", "Spring MVC")],
            ),
            ("Requirements\nReact, Vue or Angu-\nlar.", [("React", "Vue", "Angular")]),
        ]:
            with self.subTest(job=job):
                self.assertEqual([r.options for r in criteria(job)], expected)

    def test_priority_changes_within_one_line(self) -> None:
        for job in [
            "Python is required, AWS is preferred",
            "Python required, but AWS is a plus",
            "Required: Python, AWS preferred",
        ]:
            with self.subTest(job=job):
                self.assertEqual(
                    [c.priority for c in criteria(job)], ["required", "preferred"]
                )
        self.assertEqual(
            [
                row.options
                for row in criteria("Python is not required, but SQL is required")
            ],
            [("SQL",)],
        )
        self.assertEqual(
            [
                row.options
                for row in criteria("Required: Java or Python. Preferred: Java.")
            ],
            [("Java", "Python")],
        )

    def test_ignore_negated_job_and_do_not_invent_requirements(self) -> None:
        job = "Python required. No Java experience required. SQL is not required."
        self.assertEqual(grades("Java SQL", job), {"Python": "missing"})
        self.assertIsNone(
            assess("Python", criteria("We like thoughtful colleagues.")).score
        )
        self.assertEqual(assess("CSS", criteria("Nice to have: CSS")).score, 100)
        self.assertEqual(assess("CSS", criteria("HTML, CSS")).score, 50)

    def test_editable_criteria_and_regex_literals(self) -> None:
        reqs = manual_criteria(
            ["K8s", "Kubernetes", "Sales Operations or Zendesk"], ["A[B]"]
        )
        result = assess("Kubernetes and Sales Operations. AB", reqs)
        self.assertEqual(len(result.items), 3)
        self.assertEqual(result.score, 80)
        for values in ([""], ["a" * 101], ["Python"] * 41, ["Java or "]):
            with self.assertRaises(ValueError):
                manual_criteria(values, [])

    def test_seniority_and_degree_are_for_review(self) -> None:
        from scripts.matching import checks

        job = "Requirements\n5+ years of experience with Python\nBachelor’s degree or equivalent\nAWS preferred"
        self.assertEqual(
            [(item.topic, item.job_line) for item in checks(job)],
            [("Experience", 2), ("Education", 3)],
        )
        self.assertEqual(assess("Python", criteria(job)).score, 80)


class EvidenceTests(unittest.TestCase):
    def test_no_substring_or_technical_punctuation_collisions(self) -> None:
        for wanted, actual in [
            ("Java", "JavaScript"),
            ("SQL", "NoSQL"),
            ("C", "C++ and C#"),
            ("C++", "C#"),
            (".NET", "internet"),
            ("React", "reactive"),
            ("Go", "We go to market"),
            ("JS", "Node.js"),
            ("Git", "GitHub"),
        ]:
            with self.subTest(wanted=wanted):
                result = assess(actual, criteria("Required: " + wanted))
                self.assertEqual(result.score, 0)
        self.assertEqual(assess("C# C++ .NET", criteria("C# C++ .NET")).score, 100)

    def test_aliases_and_unicode(self) -> None:
        cases = [
            ("K8s", "Kubernetes"),
            ("Amazon Web Services", "AWS"),
            ("Node JS", "Node.js"),
            ("Postgres", "PostgreSQL"),
            ("continuous integration and continuous delivery", "CI/CD"),
            ("machine‑learning", "Machine learning"),
        ]
        for actual, target in cases:
            with self.subTest(skill=target):
                result = assess("Deployed " + actual, criteria(target))
                self.assertEqual(result.score, 100)
                self.assertIn(result.items[0].status, ("alias", "exact"))

    def test_weak_or_negative_claims_do_not_count(self) -> None:
        for line in [
            "No experience with Python",
            "Not familiar with Python",
            "Never used Python",
            "Learning Python",
            "Plan to learn Python",
            "Python: no experience",
            "Without Python or Java",
        ]:
            with self.subTest(line=line):
                self.assertEqual(grades(line, "Python"), {"Python": "review"})
        self.assertEqual(
            grades("No Java, but used Python.", "Java and Python"),
            {"Java": "review", "Python": "exact"},
        )

    def test_negation_does_not_leak_into_unrelated_skills(self) -> None:
        self.assertEqual(
            grades("Machine Learning and Python", "Python"), {"Python": "exact"}
        )
        self.assertEqual(grades("Not only SQL but Python", "SQL"), {"SQL": "exact"})
        self.assertEqual(
            grades("Completed courses in Python. No SQL experience.", "Python and SQL"),
            {"Python": "exact", "SQL": "review"},
        )

    def test_positive_context_beats_negation_and_list_spam(self) -> None:
        resume = "Currently learning SQL.\n\nSkills: SQL SQL\nExperience\nBuilt pipelines with SQL."
        result = assess(resume, criteria("SQL, Python"))
        self.assertEqual(result.score, 50)
        self.assertEqual(result.items[0].resume_line, 5)
        self.assertEqual(result.items[0].context, "Experience")
        self.assertEqual(assess("SQL " * 300, criteria("SQL, Python")).score, 50)

    def test_contact_fields_and_copied_requirements_are_not_evidence(self) -> None:
        for line in (
            "python@example.org",
            "https://github.com/user/python",
            "Requirements:\nPython, Java",
            "Looking for someone with Python.",
            "References\nPython",
        ):
            with self.subTest(line=line):
                self.assertEqual(assess(line, criteria("Python")).score, 0)

    def test_technical_and_nontechnical_terms(self) -> None:
        result = assess(
            "Prepared financial reports in Microsoft Excel.",
            criteria("Required: Excel and Financial reporting. Preferred: Tableau."),
        )
        self.assertEqual(result.score, 80)
        self.assertEqual(
            assess(
                "Administered medication and provided patient care.",
                criteria("Patient care"),
            ).score,
            100,
        )
