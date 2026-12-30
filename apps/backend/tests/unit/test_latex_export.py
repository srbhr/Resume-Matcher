"""Unit tests for LaTeX / Overleaf export service."""

from __future__ import annotations

import importlib.util
import io
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

_MODULE_PATH = Path(__file__).resolve().parents[2] / "app" / "services" / "latex_export.py"
_SPEC = importlib.util.spec_from_file_location("latex_export", _MODULE_PATH)
assert _SPEC and _SPEC.loader
_latex_export = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_latex_export)

SUPPORTED_LATEX_TEMPLATES = _latex_export.SUPPORTED_LATEX_TEMPLATES
build_latex_zip = _latex_export.build_latex_zip
escape_latex = _latex_export.escape_latex
generate_main_tex = _latex_export.generate_main_tex
generate_resume_tex = _latex_export.generate_resume_tex
html_to_latex = _latex_export.html_to_latex


def _settings(**overrides: Any) -> SimpleNamespace:
    defaults: dict[str, Any] = {
        "template": "latex",
        "pageSize": "A4",
        "marginTop": 12,
        "marginBottom": 12,
        "marginLeft": 12,
        "marginRight": 12,
        "sectionSpacing": 3,
        "itemSpacing": 3,
        "lineHeight": 3,
        "headerScale": 3,
        "accentColor": "blue",
        "showContactIcons": False,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_escape_latex_special_chars() -> None:
    raw = r"A & B % $ # _ { } ~ ^ \ end"
    escaped = escape_latex(raw)
    assert r"\&" in escaped
    assert r"\%" in escaped
    assert r"\$" in escaped
    assert r"\#" in escaped
    assert r"\_" in escaped
    assert r"\{" in escaped
    assert r"\}" in escaped
    assert r"\textasciitilde{}" in escaped
    assert r"\textasciicircum{}" in escaped
    assert r"\textbackslash{}" in escaped


def test_html_to_latex_formatting_and_links() -> None:
    html_in = (
        'Built <strong>fast</strong> <em>API</em> &amp; <u>UI</u> '
        '<a href="https://example.com/a_b">link</a> '
        '<a href="javascript:alert(1)">bad</a>'
    )
    out = html_to_latex(html_in)
    assert out == (
        r"Built \textbf{fast} \textit{API} \& \underline{UI} "
        r"\href{https://example.com/a\_b}{link} bad"
    )


def test_generate_main_tex_rejects_unsupported_template() -> None:
    with pytest.raises(ValueError, match="not supported"):
        generate_main_tex({}, _settings(template="deedy"))


@pytest.mark.parametrize("template", sorted(SUPPORTED_LATEX_TEMPLATES))
def test_generate_main_tex_single_column_templates(template: str) -> None:
    tex = generate_main_tex(
        {"personalInfo": {"name": "Sarah Chen"}},
        _settings(
            template=template,
            pageSize="LETTER",
            accentColor="orange",
            showContactIcons=True,
        ),
    )
    assert rf"\usepackage[{template}]{{resume-matcher}}" in tex
    assert r"\documentclass[10pt,letterpaper]{article}" in tex
    assert r"\definecolor{ResumeAccent}{HTML}{EA580C}" in tex
    assert r"\ResumeIconstrue" in tex


def test_generate_resume_tex_schema_fields_visibility_and_plain_style() -> None:
    data: dict[str, Any] = {
        "personalInfo": {
            "name": "Sarah Chen",
            "title": "Senior Engineer",
            "location": "San Francisco, CA",
            "email": "sarah@example.com",
        },
        "summary": "Backend engineer & <b>LLM</b> builder.",
        "workExperience": [
            {
                "company": "Fernway",
                "title": "Staff SWE",
                "location": "SF",
                "years": "2024 -- Present",
                "description": ["Cut cost by 46%"],
                "descriptionStyles": ["plain"],
            },
            {
                "company": "OldCo",
                "title": "Intern",
                "location": "NYC",
                "years": "2019",
                "condensed": True,
                "description": ["Hidden bullet"],
            },
        ],
        "personalProjects": [
            {
                "name": "promptdiff",
                "role": "Creator",
                "years": "2024",
                "website": "https://example.com/promptdiff",
                "description": ["CLI tool"],
            }
        ],
        "education": [
            {
                "institution": "UW",
                "degree": "B.S. CS",
                "location": "Seattle",
                "years": "2016 -- 2020",
                "description": "Magna Cum Laude",
            }
        ],
        "additional": {
            "technicalSkills": ["Languages:", "Python", "Go", "---", "Tools:", "Docker"],
            "languages": ["English"],
        },
        "customSections": {
            "custom_1": {
                "sectionType": "stringList",
                "strings": ["Open Source", "Mentoring"],
            }
        },
        "sectionMeta": [
            {"id": "summary", "key": "summary", "order": 1, "isVisible": False, "displayName": "Summary"},
            {"id": "workExperience", "key": "workExperience", "order": 2, "isVisible": True, "displayName": "Experience"},
            {"id": "personalProjects", "key": "personalProjects", "order": 3, "isVisible": True, "displayName": "Projects"},
            {"id": "education", "key": "education", "order": 4, "isVisible": True, "displayName": "Education"},
            {"id": "custom_1", "key": "custom_1", "sectionType": "stringList", "order": 5, "isVisible": True, "displayName": "Volunteering"},
            {"id": "additional", "key": "additional", "order": 6, "isVisible": True, "displayName": "Additional"},
        ],
    }
    tex = generate_resume_tex(data, _settings())
    assert r"\resumesection{Summary}" not in tex
    assert r"\resumesection{Experience}" in tex
    assert "2024 -- Present" in tex
    assert r"\plainitem{Cut cost by 46\%}" in tex
    assert "Hidden bullet" not in tex
    assert "https://example.com/promptdiff" in tex
    assert "Magna Cum Laude" in tex
    assert r"\resumesection{Volunteering}" in tex
    assert "Open Source, Mentoring" in tex
    assert r"\skillgroup{Languages}{Python, Go}" in tex
    assert r"\skillgroup{Tools}{Docker}" in tex


def test_build_latex_zip_contains_required_files() -> None:
    raw_zip = build_latex_zip({"personalInfo": {"name": "Jane Doe"}}, _settings())
    with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
        names = set(zf.namelist())
        assert names == {"main.tex", "resume.tex", "resume-matcher.sty"}


@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
def test_pdflatex_compiles_generated_zip() -> None:
    raw_zip = build_latex_zip(
        {
            "personalInfo": {"name": "Sarah Chen", "email": "sarah@example.com"},
            "summary": "Backend engineer.",
            "workExperience": [
                {
                    "company": "Fernway",
                    "title": "SWE",
                    "location": "SF",
                    "years": "2024",
                    "description": ["Plain row"],
                    "descriptionStyles": ["plain"],
                }
            ],
        },
        _settings(),
    )
    with tempfile.TemporaryDirectory() as tmpdir:
        with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
            zf.extractall(tmpdir)
        proc = subprocess.run(
            ["pdflatex", "-interaction=nonstopmode", "main.tex"],
            cwd=tmpdir,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert (Path(tmpdir) / "main.pdf").exists()
