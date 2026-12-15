"""LaTeX / Overleaf export service for single-column resume templates."""

from __future__ import annotations

import html
import io
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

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
    "orange": "EA580C",
    "red": "DC2626",
}

_SAFE_URI_SCHEMES = frozenset({"http", "https", "mailto", "tel"})

_SECTION_GAP_PT = {1: 6, 2: 8, 3: 10, 4: 13, 5: 16}
_ITEM_GAP_PT = {1: 2, 2: 3, 3: 5, 4: 7, 5: 9}
_LINE_SPREAD = {1: "1.00", 2: "1.04", 3: "1.08", 4: "1.14", 5: "1.20"}
_NAME_SIZE_PT = {1: 20, 2: 23, 3: 26, 4: 29, 5: 32}


def escape_latex(text: str | None) -> str:
    """Escape LaTeX special characters in plain text."""
    if not text:
        return ""
    return _LATEX_ESCAPE_RE.sub(lambda m: _LATEX_ESCAPE_MAP[m.group(1)], text)


def _sanitize_uri(uri: str | None) -> str:
    """Return uri if its scheme is safe (http/https/mailto/tel), else empty string."""
    if not uri:
        return ""
    trimmed = uri.strip()
    scheme = urlsplit(trimmed).scheme.lower()
    if scheme and scheme not in _SAFE_URI_SCHEMES:
        return ""
    if not scheme and ":" in trimmed.split("/", 1)[0]:
        return ""
    return trimmed


class _HtmlToLatexParser(HTMLParser):
    """Convert simple rich-text editor HTML into LaTeX macros."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.parts: list[str] = []
        self._link_stack: list[bool] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in ("b", "strong"):
            self.parts.append(r"\textbf{")
        elif tag in ("i", "em"):
            self.parts.append(r"\textit{")
        elif tag == "u":
            self.parts.append(r"\underline{")
        elif tag == "a":
            href = _sanitize_uri(dict(attrs).get("href"))
            if href:
                self._link_stack.append(True)
                self.parts.append(rf"\href{{{escape_latex(href)}}}{{")
            else:
                self._link_stack.append(False)
        elif tag == "br":
            self.parts.append(r"\\ ")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in ("b", "strong", "i", "em", "u"):
            self.parts.append("}")
        elif tag == "a" and self._link_stack:
            if self._link_stack.pop():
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
    bullets: list[str] | None,
    styles: list[str] | None = None,
) -> list[str]:
    raw_items = bullets or []
    raw_styles = styles or []
    rows: list[tuple[str, str]] = []
    for idx, b in enumerate(raw_items):
        if b and b.strip():
            style = raw_styles[idx] if idx < len(raw_styles) else "bullet"
            rows.append((b, style))
    if not rows:
        return []

    lines: list[str] = []
    in_list = False
    for text, style in rows:
        if style == "plain":
            if in_list:
                lines.append(r"\end{highlights}")
                in_list = False
            lines.append(rf"\plainitem{{{html_to_latex(text)}}}")
        else:
            if not in_list:
                lines.append(r"\begin{highlights}")
                in_list = True
            lines.append(rf"  \item {html_to_latex(text)}")
    if in_list:
        lines.append(r"\end{highlights}")
    return lines


def _render_skill_groups(items: list[str] | None, default_label: str) -> list[str]:
    """Render skill items, honoring '---' dividers and 'Label:' group headers."""
    cleaned = [v.strip() for v in (items or []) if v and v.strip()]
    if not cleaned:
        return []

    groups: list[tuple[str, list[str]]] = []
    current_label = default_label
    current_items: list[str] = []

    for entry in cleaned:
        if entry == "---":
            if current_items:
                groups.append((current_label, current_items))
                current_items = []
                current_label = default_label
        elif entry.endswith(":") and len(entry) > 1:
            if current_items:
                groups.append((current_label, current_items))
                current_items = []
            current_label = entry[:-1].strip()
        else:
            current_items.append(escape_latex(entry))

    if current_items:
        groups.append((current_label, current_items))

    return [rf"\skillgroup{{{escape_latex(lbl)}}}{{{', '.join(vals)}}}" for lbl, vals in groups]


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
        li = _sanitize_uri(personal["linkedin"])
        if li:
            contacts.append(rf"\contact{{linkedin}}{{{escape_latex(li)}}}{{LinkedIn}}")
    if personal.get("github"):
        gh = _sanitize_uri(personal["github"])
        if gh:
            contacts.append(rf"\contact{{github}}{{{escape_latex(gh)}}}{{GitHub}}")
    if personal.get("website"):
        ws = _sanitize_uri(personal["website"])
        if ws:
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

    section_meta = resume_data.get("sectionMeta") or []
    default_order = [
        {"id": "summary", "key": "summary", "isVisible": True, "displayName": "Summary"},
        {"id": "workExperience", "key": "workExperience", "isVisible": True, "displayName": "Experience"},
        {"id": "personalProjects", "key": "personalProjects", "isVisible": True, "displayName": "Projects"},
        {"id": "education", "key": "education", "isVisible": True, "displayName": "Education"},
        {"id": "additional", "key": "additional", "isVisible": True, "displayName": "Additional Information"},
    ]
    ordered_meta = (
        sorted(section_meta, key=lambda s: s.get("order", 999))
        if section_meta
        else default_order
    )

    raw_custom = resume_data.get("customSections") or {}
    custom_sections: dict[str, dict[str, Any]] = (
        raw_custom if isinstance(raw_custom, dict) else {}
    )

    for meta in ordered_meta:
        if meta.get("isVisible", True) is False:
            continue
        sec_id = meta.get("id", "")
        sec_key = meta.get("key") or sec_id
        heading = escape_latex(meta.get("displayName") or sec_id.title())

        if sec_id == "summary" and resume_data.get("summary"):
            lines.append(rf"\resumesection{{{heading}}}")
            lines.append(html_to_latex(resume_data["summary"]))
            lines.append("")

        elif sec_id == "workExperience" and resume_data.get("workExperience"):
            lines.append(rf"\resumesection{{{heading}}}")
            for exp in resume_data["workExperience"]:
                condensed = bool(exp.get("condensed"))
                loc = "" if condensed else escape_latex(exp.get("location"))
                dates = escape_latex(exp.get("years") or "")
                lines.append(
                    rf"\experience{{{escape_latex(exp.get('company'))}}}"
                    rf"{{{escape_latex(exp.get('title'))}}}"
                    rf"{{{loc}}}"
                    rf"{{{dates}}}"
                )
                if not condensed:
                    lines.extend(
                        _render_highlights(
                            exp.get("description"), exp.get("descriptionStyles")
                        )
                    )
                lines.append("")

        elif sec_id == "personalProjects" and resume_data.get("personalProjects"):
            lines.append(rf"\resumesection{{{heading}}}")
            for proj in resume_data["personalProjects"]:
                dates = escape_latex(proj.get("years") or "")
                url = escape_latex(
                    _sanitize_uri(proj.get("website") or proj.get("github"))
                )
                lines.append(
                    rf"\project{{{escape_latex(proj.get('name'))}}}"
                    rf"{{{escape_latex(proj.get('role'))}}}"
                    rf"{{{dates}}}{{{url}}}"
                )
                lines.extend(
                    _render_highlights(
                        proj.get("description"), proj.get("descriptionStyles")
                    )
                )
                lines.append("")

        elif sec_id == "education" and resume_data.get("education"):
            lines.append(rf"\resumesection{{{heading}}}")
            for edu in resume_data["education"]:
                dates = escape_latex(edu.get("years") or "")
                lines.append(
                    rf"\education{{{escape_latex(edu.get('institution'))}}}"
                    rf"{{{escape_latex(edu.get('degree'))}}}"
                    rf"{{{escape_latex(edu.get('location'))}}}"
                    rf"{{{dates}}}"
                )
                if edu.get("description"):
                    lines.append(html_to_latex(edu["description"]))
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
                skill_lines.extend(_render_skill_groups(add.get(key), label))
            if skill_lines:
                lines.append(rf"\resumesection{{{heading}}}")
                lines.extend(skill_lines)
                lines.append("")

        elif sec_key in custom_sections:
            cs = custom_sections[sec_key]
            cs_type = meta.get("sectionType") or cs.get("sectionType", "text")
            lines.append(rf"\resumesection{{{heading}}}")
            if cs_type == "text" and cs.get("text"):
                lines.append(html_to_latex(cs["text"]))
            elif cs_type == "stringList" and cs.get("strings"):
                vals = [escape_latex(s) for s in cs["strings"] if s and s.strip()]
                if vals:
                    lines.append(", ".join(vals))
            elif cs_type == "itemList" and cs.get("items"):
                for item in cs["items"]:
                    dates = escape_latex(item.get("years") or "")
                    lines.append(
                        rf"\experience{{{escape_latex(item.get('title'))}}}"
                        rf"{{{escape_latex(item.get('subtitle'))}}}"
                        rf"{{{escape_latex(item.get('location'))}}}"
                        rf"{{{dates}}}"
                    )
                    lines.extend(
                        _render_highlights(
                            item.get("description"), item.get("descriptionStyles")
                        )
                    )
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
