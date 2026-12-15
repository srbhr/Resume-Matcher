"""LaTeX / Overleaf export service for single-column resume templates."""

from __future__ import annotations

import html
import io
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

SUPPORTED_LATEX_TEMPLATES = frozenset(
    {"latex", "clean", "modern", "swiss-single"}
)

_ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets" / "latex"
_STY_PATH = _ASSETS_DIR / "resume-matcher.sty"

_LATEX_ESCAPE_RE = re.compile(r"([\\&%$#_{}~^])")
_LATEX_ESCAPE_MAP = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}

_ACCENT_HEX_MAP = {
    "blue": "1D4ED8",
    "green": "15803D",
    "orange": "F97316",
    "red": "DC2626",
}

_SECTION_GAP_PT = {1: 6, 2: 8, 3: 10, 4: 13, 5: 16}
_ITEM_GAP_PT = {1: 2, 2: 3, 3: 5, 4: 7, 5: 9}
_LINE_SPREAD = {1: "1.00", 2: "1.04", 3: "1.08", 4: "1.14", 5: "1.20"}
_NAME_SIZE_PT = {1: 20, 2: 23, 3: 26, 4: 29, 5: 32}


def escape_latex(text: str | None) -> str:
    """Escape LaTeX special characters in plain text."""
    if not text:
        return ""
    return _LATEX_ESCAPE_RE.sub(lambda m: _LATEX_ESCAPE_MAP[m.group(1)], text)


class _HtmlToLatexParser(HTMLParser):
    """Convert simple rich-text editor HTML into LaTeX macros."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.parts: list[str] = []
        self._link_stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in ("b", "strong"):
            self.parts.append(r"\textbf{")
        elif tag in ("i", "em"):
            self.parts.append(r"\textit{")
        elif tag == "u":
            self.parts.append(r"\underline{")
        elif tag == "a":
            href = dict(attrs).get("href") or ""
            self._link_stack.append(href)
            self.parts.append(rf"\href{{{escape_latex(href)}}}{{")
        elif tag == "br":
            self.parts.append(r"\\ ")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in ("b", "strong", "i", "em", "u"):
            self.parts.append("}")
        elif tag == "a" and self._link_stack:
            self._link_stack.pop()
            self.parts.append("}")
        elif tag == "p":
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        self.parts.append(escape_latex(data))

    def handle_entityref(self, name: str) -> None:
        self.parts.append(escape_latex(html.unescape(f"&{name};")))

    def handle_charref(self, name: str) -> None:
        self.parts.append(escape_latex(html.unescape(f"&#{name};")))


def html_to_latex(value: str | None) -> str:
    """Convert editor HTML (bold, italic, underline, links) to LaTeX."""
    if not value:
        return ""
    if "<" not in value and "&" not in value:
        return escape_latex(value)
    parser = _HtmlToLatexParser()
    parser.feed(value)
    parser.close()
    return "".join(parser.parts).strip()


def _split_name(full_name: str | None) -> tuple[str, str]:
    parts = (full_name or "").strip().split(None, 1)
    if not parts:
        return ("", "")
    if len(parts) == 1:
        return (parts[0], "")
    return (parts[0], parts[1])


def _format_dates(start: str | None, end: str | None, is_current: bool = False) -> str:
    s = (start or "").strip()
    e = "Present" if is_current else (end or "").strip()
    if s and e:
        return f"{escape_latex(s)} -- {escape_latex(e)}"
    return escape_latex(s or e)


def generate_main_tex(resume_data: dict[str, Any], print_settings: Any) -> str:
    """Generate main.tex configured with PrintSettings."""
    template = getattr(print_settings, "template", "latex")
    if template not in SUPPORTED_LATEX_TEMPLATES:
        raise ValueError(
            f"Template '{template}' is not supported for LaTeX export yet. "
            f"Supported: {', '.join(sorted(SUPPORTED_LATEX_TEMPLATES))}"
        )

    page_size = (
        "letterpaper"
        if str(getattr(print_settings, "pageSize", "A4")).upper() == "LETTER"
        else "a4paper"
    )
    top = getattr(print_settings, "marginTop", 12)
    bottom = getattr(print_settings, "marginBottom", 12)
    left = getattr(print_settings, "marginLeft", 12)
    right = getattr(print_settings, "marginRight", 12)

    sec_gap = _SECTION_GAP_PT.get(getattr(print_settings, "sectionSpacing", 3), 10)
    item_gap = _ITEM_GAP_PT.get(getattr(print_settings, "itemSpacing", 3), 5)
    line_spread = _LINE_SPREAD.get(getattr(print_settings, "lineHeight", 3), "1.08")
    name_size = _NAME_SIZE_PT.get(getattr(print_settings, "headerScale", 3), 26)

    accent_key = str(getattr(print_settings, "accentColor", "blue")).lower()
    accent_hex = _ACCENT_HEX_MAP.get(accent_key, "1D4ED8")
    icons_cmd = (
        r"\ResumeIconstrue"
        if getattr(print_settings, "showContactIcons", False)
        else r"\ResumeIconsfalse"
    )

    personal = resume_data.get("personalInfo") or {}
    full_name = escape_latex(personal.get("name") or "Resume")

    return (
        "% SPDX-License-Identifier: Apache-2.0\n"
        "% OVERLEAF: main document = main.tex; compiler = pdfLaTeX.\n"
        f"\\documentclass[10pt,{page_size}]{{article}}\n"
        f"\\usepackage[{template}]{{resume-matcher}}\n\n"
        f"\\geometry{{top={top}mm,bottom={bottom}mm,left={left}mm,right={right}mm}}\n"
        f"\\setlength{{\\ResumeSectionGap}}{{{sec_gap}pt}}\n"
        f"\\setlength{{\\ResumeItemGap}}{{{item_gap}pt}}\n"
        f"\\renewcommand{{\\ResumeLineSpread}}{{{line_spread}}}\n"
        f"\\renewcommand{{\\ResumeNameSize}}{{{name_size}}}\n"
        f"\\definecolor{{ResumeAccent}}{{HTML}}{{{accent_hex}}}\n"
        f"{icons_cmd}\n\n"
        f"\\hypersetup{{pdftitle={{{full_name} - Resume}},pdfauthor={{{full_name}}}}}\n\n"
        "\\begin{document}\n"
        "\\input{resume}\n"
        "\\end{document}\n"
    )


def _render_highlights(
    bullets: list[str] | None, *, plain: bool = False
) -> list[str]:
    items = [b for b in (bullets or []) if b and b.strip()]
    if not items:
        return []
    if plain:
        return [rf"\plainitem{{{html_to_latex(b)}}}" for b in items]
    lines = [r"\begin{highlights}"]
    for b in items:
        lines.append(rf"  \item {html_to_latex(b)}")
    lines.append(r"\end{highlights}")
    return lines


def generate_resume_tex(resume_data: dict[str, Any], print_settings: Any) -> str:
    """Generate resume.tex from ResumeData."""
    personal = resume_data.get("personalInfo") or {}
    first_name, rest_name = _split_name(personal.get("name"))
    title = escape_latex(personal.get("title") or "")
    location = escape_latex(personal.get("location") or "")

    contacts: list[str] = []
    if personal.get("email"):
        em = personal["email"].strip()
        contacts.append(rf"\contact{{envelope}}{{mailto:{escape_latex(em)}}}{{{escape_latex(em)}}}")
    if personal.get("phone"):
        ph = personal["phone"].strip()
        contacts.append(rf"\contact{{phone}}{{tel:{escape_latex(ph)}}}{{{escape_latex(ph)}}}")
    if personal.get("linkedin"):
        li = personal["linkedin"].strip()
        contacts.append(rf"\contact{{linkedin}}{{{escape_latex(li)}}}{{LinkedIn}}")
    if personal.get("github"):
        gh = personal["github"].strip()
        contacts.append(rf"\contact{{github}}{{{escape_latex(gh)}}}{{GitHub}}")
    if personal.get("website"):
        ws = personal["website"].strip()
        contacts.append(rf"\contact{{globe}}{{{escape_latex(ws)}}}{{{escape_latex(ws)}}}")

    contact_lines: list[str] = []
    for i in range(0, len(contacts), 2):
        pair = r"\contactsep ".join(contacts[i : i + 2])
        contact_lines.append(f"  \\contactline{{\n    {pair}\n  }}")

    lines: list[str] = [
        "% SPDX-License-Identifier: Apache-2.0",
        rf"\resumeheader{{{escape_latex(first_name)}}}{{{escape_latex(rest_name)}}}{{{title}}}{{{location}}}{{",
        *contact_lines,
        "}",
        "",
    ]

    desc_styles = resume_data.get("descriptionStyles") or {}
    section_meta = resume_data.get("sectionMeta") or []

    default_order = [
        {"id": "summary", "isVisible": True, "displayName": "Summary"},
        {"id": "workExperience", "isVisible": True, "displayName": "Experience"},
        {"id": "personalProjects", "isVisible": True, "displayName": "Projects"},
        {"id": "education", "isVisible": True, "displayName": "Education"},
        {"id": "additional", "isVisible": True, "displayName": "Additional Information"},
    ]
    ordered_meta = (
        sorted(section_meta, key=lambda s: s.get("order", 999))
        if section_meta
        else default_order
    )

    custom_sections = {
        cs.get("id"): cs
        for cs in (resume_data.get("customSections") or [])
        if cs.get("id")
    }

    for meta in ordered_meta:
        if meta.get("isVisible", True) is False:
            continue
        sec_id = meta.get("id", "")
        heading = escape_latex(meta.get("displayName") or sec_id.title())

        if sec_id == "summary" and resume_data.get("summary"):
            lines.append(rf"\resumesection{{{heading}}}")
            lines.append(html_to_latex(resume_data["summary"]))
            lines.append("")

        elif sec_id == "workExperience" and resume_data.get("workExperience"):
            lines.append(rf"\resumesection{{{heading}}}")
            plain = desc_styles.get("workExperience") == "plain"
            for exp in resume_data["workExperience"]:
                dates = _format_dates(
                    exp.get("startDate"), exp.get("endDate"), bool(exp.get("isCurrent"))
                )
                lines.append(
                    rf"\experience{{{escape_latex(exp.get('company'))}}}"
                    rf"{{{escape_latex(exp.get('title'))}}}"
                    rf"{{{escape_latex(exp.get('location'))}}}"
                    rf"{{{dates}}}"
                )
                lines.extend(_render_highlights(exp.get("description"), plain=plain))
                lines.append("")

        elif sec_id == "personalProjects" and resume_data.get("personalProjects"):
            lines.append(rf"\resumesection{{{heading}}}")
            plain = desc_styles.get("personalProjects") == "plain"
            for proj in resume_data["personalProjects"]:
                dates = _format_dates(proj.get("startDate"), proj.get("endDate"))
                url = escape_latex(proj.get("url") or "")
                lines.append(
                    rf"\project{{{escape_latex(proj.get('name'))}}}"
                    rf"{{{escape_latex(proj.get('role'))}}}"
                    rf"{{{dates}}}{{{url}}}"
                )
                lines.extend(_render_highlights(proj.get("description"), plain=plain))
                lines.append("")

        elif sec_id == "education" and resume_data.get("education"):
            lines.append(rf"\resumesection{{{heading}}}")
            for edu in resume_data["education"]:
                dates = _format_dates(edu.get("startDate"), edu.get("endDate"))
                lines.append(
                    rf"\education{{{escape_latex(edu.get('institution'))}}}"
                    rf"{{{escape_latex(edu.get('degree'))}}}"
                    rf"{{{escape_latex(edu.get('location'))}}}"
                    rf"{{{dates}}}"
                )
            lines.append("")

        elif sec_id == "additional" and resume_data.get("additional"):
            add = resume_data["additional"]
            skill_lines: list[str] = []
            for key, label in (
                ("technicalSkills", "Technical skills"),
                ("languages", "Languages"),
                ("certificationsTraining", "Certifications"),
                ("awards", "Awards"),
            ):
                vals = [escape_latex(v) for v in (add.get(key) or []) if v and v.strip()]
                if vals:
                    skill_lines.append(rf"\skillgroup{{{label}}}{{{', '.join(vals)}}}")
            if skill_lines:
                lines.append(rf"\resumesection{{{heading}}}")
                lines.extend(skill_lines)
                lines.append("")

        elif sec_id in custom_sections:
            cs = custom_sections[sec_id]
            cs_type = cs.get("sectionType", "text")
            lines.append(rf"\resumesection{{{heading}}}")
            if cs_type == "text" and cs.get("text"):
                lines.append(html_to_latex(cs["text"]))
            elif cs_type == "stringList" and cs.get("strings"):
                vals = [escape_latex(s) for s in cs["strings"] if s and s.strip()]
                if vals:
                    lines.append(", ".join(vals))
            elif cs_type == "itemList" and cs.get("items"):
                for item in cs["items"]:
                    dates = _format_dates(item.get("startDate"), item.get("endDate"))
                    lines.append(
                        rf"\experience{{{escape_latex(item.get('title'))}}}"
                        rf"{{{escape_latex(item.get('subtitle'))}}}"
                        rf"{{{escape_latex(item.get('location'))}}}"
                        rf"{{{dates}}}"
                    )
                    lines.extend(_render_highlights(item.get("description")))
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def build_latex_zip(resume_data: dict[str, Any], print_settings: Any) -> bytes:
    """Build an in-memory ZIP archive containing main.tex, resume.tex, and resume-matcher.sty."""
    main_tex = generate_main_tex(resume_data, print_settings)
    resume_tex = generate_resume_tex(resume_data, print_settings)
    sty_content = _STY_PATH.read_text(encoding="utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("main.tex", main_tex)
        zf.writestr("resume.tex", resume_tex)
        zf.writestr("resume-matcher.sty", sty_content)
    return buf.getvalue()
