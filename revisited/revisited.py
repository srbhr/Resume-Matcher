"""Local applicant tracking reports."""

import reflex as rx

from resume_matcher.parsing.documents import MAX_CHARS

from .presentation import Row, Span
from .state import MAX_JOBS, MAX_RESUMES, safe_error
from .state import AnalysisState as State

el = rx.el


def folder_input():
    picker = rx.upload.root(
        rx.icon("folder-open", size=36),
        el.strong("Choose folder", class_name="primary"),
        el.span("or drop a folder here", class_name="muted"),
        id="folder",
        multiple=True,
        max_files=MAX_JOBS + MAX_RESUMES,
        disabled=State.busy,
        on_drop=State.upload_folder(rx.upload_files(upload_id="folder")),
        on_drop_rejected=State.reject_upload,
        class_name="picker",
        custom_attrs={"aria-label": "Choose folder"},
    )
    # Reflex wraps the dropzone input. Set the directory flag on the actual input.
    picker.children[0].children[0].custom_attrs["webkitdirectory"] = ""
    return el.div(
        picker,
        el.div(
            el.h3("Folder structure"),
            el.p("Choose one parent folder with these two subfolders."),
            el.div(
                rx.icon("folder", size=19),
                el.strong("Jobs"),
                el.span(f"1–{MAX_JOBS} descriptions"),
                class_name="tree",
            ),
            el.div(
                rx.icon("folder", size=19),
                el.strong("Resumes"),
                el.span(f"1–{MAX_RESUMES} resumes"),
                class_name="tree",
            ),
            el.p("PDF, DOCX or TXT · Up to 5 MiB per file", class_name="muted"),
            class_name="structure",
        ),
        class_name="split",
    )


def paste_input():
    def entry(label, key, hint):
        return el.label(
            label,
            el.textarea(
                name=key,
                placeholder=hint,
                required=True,
                max_length=MAX_CHARS,
                rows=10,
                disabled=State.busy,
            ),
        )

    return el.form(
        el.div(
            entry("Job description", "job", "Paste the full job description…"),
            entry("Resume", "resume", "Paste the resume text…"),
            class_name="split",
        ),
        el.button(
            "Create report",
            rx.icon("arrow-right", size=17),
            type="submit",
            disabled=State.busy,
            class_name="primary",
        ),
        on_submit=State.compare,
        reset_on_submit=False,
    )


def start():
    return el.section(
        el.h2("Match resumes to a job"),
        el.p(
            "Rank a folder of resumes or compare one resume with a job description.",
            class_name="lede",
        ),
        el.div(
            *[
                el.button(
                    rx.icon(icon, size=17),
                    label,
                    on_click=State.change_mode(mode),
                    disabled=State.busy,
                    custom_attrs={"aria-pressed": State.mode == mode},
                )
                for mode, label, icon in [
                    ("folder", "Folder", "folder"),
                    ("paste", "Paste text", "clipboard-paste"),
                ]
            ],
            class_name="modes",
        ),
        rx.cond(State.mode == "folder", folder_input(), paste_input()),
        class_name="start",
    )


def row(item: rx.vars.ObjectVar[Row]):
    return el.tr(
        el.td(item.position),
        el.th(
            el.button(
                "Resume ",
                item.resume,
                el.span(item.name),
                on_click=State.select_resume(item.position),
                disabled=State.busy,
                custom_attrs={"aria-pressed": State.detail.position == item.position},
            ),
            scope="row",
        ),
        el.td(el.strong(item.weighted)),
        el.td(item.similarity, custom_attrs={"data-label": "Similarity"}),
        el.td(item.coverage, custom_attrs={"data-label": "Skills"}),
        el.td(item.overlap, custom_attrs={"data-label": "Keywords"}),
        class_name=rx.cond(State.detail.position == item.position, "selected", ""),
    )


def ranking():
    return el.section(
        el.h3(
            "Resume ranking", el.span(State.rows.length(), " total", class_name="muted")
        ),
        el.div(
            el.table(
                el.thead(
                    el.tr(
                        *[
                            el.th(c, scope="col")
                            for c in [
                                "Rank",
                                "Resume",
                                "Weighted",
                                "Similarity",
                                "Skills",
                                "Keywords",
                            ]
                        ]
                    )
                ),
                el.tbody(rx.foreach(State.rows, row)),
            ),
            class_name="scroll",
            key=State.job,
            tab_index=0,
            custom_attrs={"aria-label": "Ranked resumes"},
        ),
        el.p(
            rx.cond(
                State.rows.length() > 1,
                "Select a resume to see its evidence. Ties follow file order. ",
                "",
            ),
            "Scores are out of 100.",
            class_name="muted note",
        ),
        class_name="ranking",
    )


def transcript(title, parts):
    def part(s: rx.vars.ObjectVar[Span]):
        return rx.cond(s.matched, el.mark(s.text), el.span(s.text))

    return el.section(
        el.h4(title),
        el.div(
            rx.foreach(parts, part),
            class_name="text",
            key=State.detail.position.to_string() + "-" + State.job.to_string(),
            tab_index=0,
        ),
    )


def evidence():
    d = State.detail

    def line(title, value, style):
        return rx.cond(value, el.p(el.strong(title, class_name=style), " ", value))

    return el.section(
        el.div(
            el.div(el.h3("Resume ", d.resume), el.p(d.name)),
            el.div(el.strong(d.score), el.span("Weighted score"), class_name="score"),
            class_name="summary",
        ),
        el.div(
            el.h4("Why this score"),
            rx.cond(d.reason, el.p(d.reason)),
            el.p(d.breakdown),
            line("Matched", d.found, "found"),
            line("Missing", d.missing, "missing"),
            line("Needs review · no credit", d.review, "review"),
            class_name="explain",
        ),
        el.div(
            el.h3(
                d.overlap,
                rx.cond(d.overlap == 1, " shared keyword", " shared keywords"),
            ),
            el.p(
                "Highlights show shared wording in the job and resume evidence. Repeated words count once. Overlap adds no extra points.",
                class_name="muted",
            ),
            transcript("Job description", d.job_text),
            transcript("Resume evidence", d.resume_text),
            rx.cond(
                d.resume_text.length() == 0,
                el.p("No eligible resume text.", class_name="muted"),
            ),
            class_name="comparison",
        ),
        class_name="evidence",
        custom_attrs={"aria-live": "polite"},
    )


def report():
    return el.section(
        el.div(
            el.div(
                el.h2("Match report"),
                el.label(
                    "Job description",
                    el.select(
                        rx.foreach(
                            State.jobs,
                            lambda name, i: el.option(
                                "Job ", i + 1, " · ", name, value=(i + 1).to_string()
                            ),
                        ),
                        value=State.job.to_string(),
                        on_change=State.select_job,
                        disabled=State.busy | (State.jobs.length() == 1),
                    ),
                ),
            ),
            el.button(
                rx.icon("download", size=16),
                "Save JSON",
                on_click=rx.download(
                    data=State.download,
                    filename="match-report.json",
                    mime_type="application/json",
                ),
            ),
            class_name="toolbar",
        ),
        el.div(ranking(), evidence(), class_name="results"),
    )


def index():
    return el.main(
        el.header(
            el.h1(rx.icon("list-ordered", size=25), "Resume Matcher"),
            rx.cond(
                State.rows.length() > 0,
                el.button("New match", on_click=State.clear_all, disabled=State.busy),
                el.span(
                    rx.icon("lock-keyhole", size=15),
                    "Processed locally",
                    class_name="privacy",
                ),
            ),
        ),
        rx.cond(State.error, el.p(State.error, role="alert", class_name="error")),
        rx.cond(
            State.busy,
            el.p(
                "Reading documents and calculating scores…",
                role="status",
                class_name="busy",
            ),
        ),
        rx.cond(State.rows.length() > 0, report(), start()),
    )


app = rx.App(
    theme=None,
    backend_exception_handler=safe_error,
    stylesheets=[rx.asset("app.css", shared=True)],
)
app.add_page(index, route="/", title="Resume Matcher")
