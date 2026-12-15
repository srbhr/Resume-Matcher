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


def _settings(**overrides):
    defaults = {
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


def test_escape_latex_special_chars():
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


def test_html_to_latex_formatting_and_links():
    html_in = (
        'Built <strong>fast</strong> <em>API</em> &amp; <u>UI</u> '
        '<a href="https://example.com/a_b">link</a>'
    )
    out = html_to_latex(html_in)
    assert out == (
        r"Built \textbf{fast} \textit{API} \& \underline{UI} "
        r"\href{https://example.com/a\_b}{link}"
    )


def test_generate_main_tex_rejects_unsupported_template():
    with pytest.raises(ValueError, match="not supported"):
        generate_main_tex({}, _settings(template="deedy"))


@pytest.mark.parametrize("template", sorted(SUPPORTED_LATEX_TEMPLATES))
def test_generate_main_tex_single_column_templates(template):
    tex = generate_main_tex(
        {"personalInfo": {"name": "Sarah Chen"}},
        _settings(template=template, pageSize="LETTER", accentColor="green", showContactIcons=True),
    )
    assert rf"\usepackage[{template}]{{resume-matcher}}" in tex
    assert r"\documentclass[10pt,letterpaper]{article}" in tex
    assert r"\definecolor{ResumeAccent}{HTML}{15803D}" in tex
    assert r"\ResumeIconstrue" in tex


def test_generate_resume_tex_sections_visibility_and_plain_style():
    data = {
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
                "startDate": "2024",
                "isCurrent": True,
                "description": ["Cut cost by 46%"],
            }
        ],
        "personalProjects": [
            {
                "name": "promptdiff",
                "role": "Creator",
                "startDate": "2024",
                "url": "https://example.com",
                "description": ["CLI tool"],
            }
        ],
        "education": [
            {
                "institution": "UW",
                "degree": "B.S. CS",
                "location": "Seattle",
                "startDate": "2016",
                "endDate": "2020",
            }
        ],
        "additional": {
            "technicalSkills": ["Python", "Go"],
            "languages": ["English"],
        },
        "customSections": [
            {
                "id": "custom_1",
                "sectionType": "stringList",
                "strings": ["Open Source", "Mentoring"],
            }
        ],
        "sectionMeta": [
            {"id": "summary", "order": 1, "isVisible": False, "displayName": "Summary"},
            {"id": "workExperience", "order": 2, "isVisible": True, "displayName": "Experience"},
            {"id": "custom_1", "order": 3, "isVisible": True, "displayName": "Volunteering"},
            {"id": "additional", "order": 4, "isVisible": True, "displayName": "Additional"},
        ],
        "descriptionStyles": {"workExperience": "plain"},
    }
    tex = generate_resume_tex(data, _settings())
    assert r"\resumesection{Summary}" not in tex
    assert r"\resumesection{Experience}" in tex
    assert r"\plainitem{Cut cost by 46\%}" in tex
    assert r"\resumesection{Volunteering}" in tex
    assert "Open Source, Mentoring" in tex
    assert r"\skillgroup{Technical skills}{Python, Go}" in tex


def test_build_latex_zip_contains_required_files():
    raw_zip = build_latex_zip({"personalInfo": {"name": "Jane Doe"}}, _settings())
    with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
        names = set(zf.namelist())
        assert names == {"main.tex", "resume.tex", "resume-matcher.sty"}


@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
def test_pdflatex_compiles_generated_zip():
    raw_zip = build_latex_zip(
        {
            "personalInfo": {"name": "Sarah Chen", "email": "sarah@example.com"},
            "summary": "Backend engineer.",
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
            timeout=30,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert (Path(tmpdir) / "main.pdf").exists()
