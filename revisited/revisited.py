"""Local Reflex interface for Classic Revisited."""

import reflex as rx

from resume_matcher.parsing.documents import MAX_BYTES, MAX_CHARS
from resume_matcher.ranking import SKILL_WEIGHT, Rank

from .presentation import Metric, Row
from .state import HAS_FASTEMBED, MAX_RESUMES, MODES, SAMPLES, TABS, safe_error
from .state import AnalysisState as State

el = rx.el


def document_input(side: str, label: str) -> rx.Component:
    resume = side == "resume"
    mode = State.resume_mode if resume else State.job_mode
    sample = State.resume_sample if resume else State.job_sample
    content = State.resume_text if resume else State.job_text
    name = State.resume_name if resume else State.job_name
    upload = State.upload_resume if resume else State.upload_job
    return el.fieldset(
        el.legend(label),
        el.div(
            *[
                el.button(
                    item.capitalize(),
                    type="button",
                    on_click=State.change_mode(side, item),
                    custom_attrs={"aria-pressed": mode == item},
                )
                for item in MODES
            ],
            class_name="choices",
        ),
        rx.cond(
            mode == "sample",
            el.select(
                *[el.option(key, value=key) for key in SAMPLES[side]],
                value=sample,
                on_change=lambda value: State.select_sample(side, value),
                custom_attrs={"aria-label": f"Sample {label.lower()}"},
            ),
            rx.cond(
                mode == "paste",
                el.textarea(
                    value=content,
                    on_change=lambda value: State.edit_text(side, value),
                    placeholder=f"Paste your {label.lower()} here",
                    max_length=MAX_CHARS,
                    rows=5,
                    custom_attrs={"aria-label": label},
                ),
                rx.upload.root(
                    el.strong(rx.cond(name, name, "Drop a file or click to browse")),
                    el.span(
                        f"Up to {MAX_RESUMES} resumes · 5 MiB each"
                        if resume
                        else "One job · Up to 5 MiB"
                    ),
                    el.span("PDF, DOCX or TXT"),
                    id=side,
                    class_name="upload",
                    multiple=resume,
                    max_files=MAX_RESUMES if resume else 1,
                    disabled=State.busy,
                    max_size=MAX_BYTES,
                    on_drop_rejected=State.reject_upload(side),
                    on_drop=upload(rx.upload_files(upload_id=side)),
                ),
            ),
        ),
        id=f"{side}-input",
        disabled=State.busy,
    )


def requirements() -> rx.Component:
    return el.div(
        el.button(
            rx.cond(State.custom, "Use detected skills", "Edit job requirements"),
            class_name="text-action",
            on_click=State.toggle_custom,
            disabled=State.busy,
            custom_attrs={"aria-expanded": State.custom},
        ),
        rx.cond(
            State.custom,
            el.div(
                el.p(
                    "Enter one skill per line. Use “or” for alternatives, such as Python or Java."
                ),
                *[
                    el.label(
                        level.title(),
                        el.textarea(
                            value=value,
                            max_length=4040,
                            on_change=lambda text, priority=level: State.edit_criteria(
                                priority, text
                            ),
                            rows=3,
                            disabled=State.busy,
                        ),
                    )
                    for level, value in (
                        ("required", State.required),
                        ("preferred", State.preferred),
                    )
                ],
                class_name="criteria",
            ),
        ),
    )


def inputs() -> rx.Component:
    return el.section(
        document_input("resume", "Resume"),
        document_input("job", "Job description"),
        rx.cond(
            (State.resume_mode == "upload") | (State.job_mode == "upload"),
            el.label(
                el.input(
                    type="checkbox",
                    checked=State.ocr,
                    on_change=State.toggle_ocr,
                    disabled=State.busy,
                ),
                "Use local OCR for new scans",
                class_name="ocr",
            ),
        ),
        rx.cond(
            State.batch,
            el.label(
                el.input(
                    type="checkbox",
                    checked=State.fastembed,
                    on_change=State.toggle_fastembed,
                    disabled=State.busy | (not HAS_FASTEMBED),
                ),
                "Use FastEmbed with Qdrant"
                if HAS_FASTEMBED
                else "FastEmbed needs Python 3.14 and the fastembed extra. Leave off for Node.",
                class_name="ocr",
            ),
        ),
        requirements(),
        el.button(
            rx.cond(
                State.busy,
                "Working…",
                rx.cond(State.batch, "Rank resumes", "Compare documents"),
            ),
            class_name="primary",
            on_click=State.analyze,
            disabled=State.busy,
        ),
        rx.cond(State.error, el.p(State.error, role="alert", class_name="warning")),
        el.p(
            "Files stay on this device. Clear the session when you’re done.",
            class_name="hint",
        ),
        class_name="inputs",
        custom_attrs={"aria-label": "Documents"},
    )


def evidence(row: rx.vars.ObjectVar[Row]) -> rx.Component:
    return el.details(
        el.summary(
            el.strong(row.skill),
            el.span(row.priority, class_name="priority"),
            el.span(row.label, class_name=f"status {row.status}"),
        ),
        el.div(
            el.p(row.reason),
            el.h4("Job · ", row.job_position),
            el.p(row.job_excerpt),
            rx.cond(
                row.resume_excerpt,
                rx.fragment(
                    el.h4("Resume · ", row.resume_position),
                    el.p(row.resume_excerpt),
                ),
            ),
            class_name="excerpts",
        ),
    )


def skills() -> rx.Component:
    return el.div(
        rx.cond(
            State.view.rows.length() > 0,
            rx.fragment(
                el.p(
                    "Open a skill to see the evidence. Only direct mentions and recognized alternatives count.",
                    class_name="hint",
                ),
                rx.foreach(State.view.rows, evidence),
            ),
            el.p(
                "No recognized skills in this job. Choose Edit job requirements to add your own.",
                class_name="empty",
            ),
        ),
        rx.cond(
            State.view.checks.length() > 0,
            el.div(
                el.h3("Check separately"),
                el.p(
                    "These requirements need your judgment. They carry no points.",
                    class_name="hint",
                ),
                el.ul(rx.foreach(State.view.checks, lambda line: el.li(line))),
                class_name="checks",
            ),
        ),
    )


def metric(item: rx.vars.ObjectVar[Metric]) -> rx.Component:
    return el.tr(
        el.th(item.name, el.span(item.note), scope="row"),
        el.td(item.original),
        el.td(item.current),
    )


def scores() -> rx.Component:
    return el.div(
        el.p(State.view.basis, class_name="hint"),
        el.table(
            el.thead(el.tr(el.th("Measure"), el.th("Classic"), el.th("Current"))),
            el.tbody(rx.foreach(State.view.metrics, metric)),
        ),
        el.p(State.view.windows, class_name="hint"),
        el.h3("How skill coverage works"),
        el.p(
            "Required skills carry 80% and preferred skills 20% when both appear. A single group carries the full score. Each alternative group counts once."
        ),
        el.p(
            "Similarity scores are cosine values multiplied by 100. These measures do not predict hiring outcomes."
        ),
        class_name="scores",
    )


def parser() -> rx.Component:
    return el.div(
        el.p(
            "Check the extracted wording and reading order. The numbers match the evidence lines in Skills.",
            class_name="hint",
        ),
        *[
            el.section(
                el.h3(name),
                el.pre(
                    value,
                    tab_index=0,
                    custom_attrs={"aria-label": f"Parsed {name.lower()}"},
                ),
            )
            for name, value in (
                ("Resume", State.view.resume),
                ("Job description", State.view.job),
            )
        ],
        class_name="transcript",
    )


def save_json(filename: str) -> rx.Component:
    return el.button(
        "Save JSON",
        class_name="text-action",
        on_click=rx.download(
            data=State.download, filename=filename, mime_type="application/json"
        ),
    )


def report() -> rx.Component:
    view = State.view
    return el.section(
        el.div(
            el.div(
                el.h2("Skill coverage"),
                el.strong(view.score, rx.cond(view.score != "—", el.span("%"))),
                el.p(view.count),
                class_name="coverage",
            ),
            el.div(
                el.h2("Classic"),
                el.strong(view.classic),
                el.p("Noun similarity"),
            ),
            class_name="display",
        ),
        rx.cond(
            (view.required != "") | (view.preferred != ""),
            el.div(
                rx.cond(
                    view.required, el.span("Required ", el.strong(view.required, "%"))
                ),
                rx.cond(
                    view.preferred,
                    el.span("Preferred ", el.strong(view.preferred, "%")),
                ),
                class_name="breakdown",
            ),
        ),
        rx.foreach(view.warnings, lambda text: el.p(text, class_name="warning")),
        el.div(
            *[
                el.button(
                    tab,
                    on_click=State.select_tab(tab),
                    custom_attrs={"aria-pressed": State.tab == tab},
                )
                for tab in TABS
            ],
            save_json("comparison.json"),
            class_name="tabs",
        ),
        rx.match(State.tab, ("Parser", parser()), ("Scores", scores()), skills()),
        custom_attrs={"aria-label": "Comparison"},
    )


def ranked(row: rx.vars.ObjectVar[Rank]) -> rx.Component:
    return el.tr(
        el.th(row.resume, " · ", State.resume_names[row.resume - 1], scope="row"),
        el.td(rx.cond(row.coverage.is_none(), "—", row.coverage)),
        el.td(row.similarity),
        el.td(el.strong(row.score)),
    )


def ranking() -> rx.Component:
    return el.section(
        el.h2("Resume ranking"),
        el.p(
            rx.cond(
                State.ranking[0].coverage.is_none(),
                "No skills detected. Ranked by similarity alone.",
                f"{SKILL_WEIGHT:.0%} skill coverage and {1 - SKILL_WEIGHT:.0%} similarity. Numbers identify upload order.",
            ),
            class_name="hint",
        ),
        el.table(
            el.thead(
                el.tr(
                    el.th("Resume"),
                    el.th("Skills"),
                    el.th("Similarity"),
                    el.th("Score"),
                )
            ),
            el.tbody(rx.foreach(State.ranking, ranked)),
        ),
        save_json("ranking.json"),
    )


def index() -> rx.Component:
    return el.main(
        el.header(
            el.div(
                el.span("Classic Revisited", class_name="edition"),
                el.h1("Resume Matcher"),
            ),
            el.button(
                "Clear session",
                class_name="clear",
                on_click=State.clear_all,
                disabled=State.busy,
            ),
        ),
        el.div(
            inputs(),
            rx.cond(
                State.ready,
                rx.cond(State.batch, ranking(), report()),
                el.section(
                    el.h2(
                        rx.cond(
                            State.busy, "Reading your documents…", "Ready to compare"
                        )
                    ),
                    el.p(
                        rx.cond(
                            State.busy,
                            "Processing locally. Your results will appear here.",
                            "Choose a resume and job description, then compare to see the matching skills.",
                        )
                    ),
                    class_name="notice",
                    role="status",
                ),
            ),
            class_name="workspace",
        ),
    )


app = rx.App(
    theme=None,
    backend_exception_handler=safe_error,
    stylesheets=[rx.asset("app.css", shared=True)],
)
app.add_page(
    index, route="/", title="Resume Matcher · Classic Revisited", on_load=State.analyze
)
