"""Candidate review UI.

    uv run streamlit run projects/research-landscape/src/research_landscape/monitoring/review.py

Shows monitoring candidates by axis, with their records read from the shared
publications and technology-releases products, and saves review status to the
application state.
"""

from dataclasses import dataclass
from datetime import date

import streamlit as st
from lab_publications import open_store as open_publications
from lab_releases import open_store as open_releases
from lab_storage import LocalStorage

from research_landscape.state import Candidate, LandscapeState, state_path

AXES = [
    ("capability_frontier", "Capability Frontier"),
    ("agentic_systems", "Agentic Systems"),
    ("healthcare_onco_ai", "Healthcare & Onco AI"),
    ("ai_for_science", "AI for Science"),
    ("platform_engineering", "Platform Engineering"),
    ("strategic_landscape", "Strategic Landscape"),
    ("leadership_craft", "Leadership & Craft"),
]

TYPE_COLORS = {
    "paper": "#1a9aaa",
    "preprint": "#7a8fa6",
    "blog": "#7a6fa0",
    "repo": "#5a9a6a",
    "essay": "#8a7a60",
    "policy": "#a06060",
    "dataset": "#6a8a60",
}


@dataclass(frozen=True)
class View:
    candidate: Candidate
    title: str
    url: str
    source: str
    date: str
    text: str
    item_type: str


def load(storage: LocalStorage) -> list[View]:
    with LandscapeState(state_path(storage)) as state:
        candidates = state.candidates()
    pub_ids = [c.item_id for c in candidates if c.product == "publications"]
    rel_ids = [c.item_id for c in candidates if c.product == "technology-releases"]
    with open_publications(storage) as p, open_releases(storage) as r:
        pubs, rels = p.get_many(pub_ids), r.get_many(rel_ids)
    views = []
    for c in candidates:
        if (pub := pubs.get(c.item_id)) is not None:
            views.append(
                View(
                    c,
                    pub.title,
                    pub.url,
                    pub.venue,
                    pub.published.isoformat() if pub.published else "",
                    pub.abstract,
                    "preprint" if pub.is_preprint else "paper",
                )
            )
        elif (rel := rels.get(c.item_id)) is not None:
            views.append(
                View(
                    c,
                    rel.title,
                    rel.url,
                    rel.publisher,
                    rel.published.isoformat() if rel.published else "",
                    rel.summary,
                    rel.kind,
                )
            )
    return views


def fmt_date(iso: str) -> str:
    """2026-05-25 → May 25, 2026"""
    if not iso or len(iso) < 10:
        return iso or "—"
    try:
        return date.fromisoformat(iso[:10]).strftime("%b %-d, %Y")
    except ValueError:
        return iso[:10]


def badge(item_type: str) -> str:
    color = TYPE_COLORS.get(item_type, "#999")
    return (
        f'<span style="font-size:0.68rem;font-weight:600;text-transform:uppercase;'
        f"letter-spacing:0.08em;padding:2px 8px;border-radius:3px;"
        f'border:1px solid {color};color:{color}">{item_type}</span>'
    )


def render_items(items: list[View], state: LandscapeState, show_reviewed: bool) -> bool:
    """Render a list of items. Returns True if any were changed."""
    changed = False
    visible = [v for v in items if show_reviewed or not v.candidate.reviewed]

    if not visible:
        st.caption("nothing here yet — run the monitoring job to fetch")
        return False

    pending = sum(1 for v in visible if not v.candidate.reviewed)
    st.caption(f"{len(visible)} items · {pending} unreviewed")

    for view in visible:
        c = view.candidate
        col_main, col_action = st.columns([7, 1])
        with col_main:
            st.markdown(
                f"{badge(view.item_type)} "
                f"<span style='font-size:0.8rem;color:#888'>"
                f"{view.source} · {fmt_date(view.date)}"
                f"</span>",
                unsafe_allow_html=True,
            )
            st.markdown(f"**[{view.title}]({view.url})**")

            text = view.text.strip()
            if text:
                with st.expander("abstract / excerpt"):
                    st.write(text[:1500] + ("…" if len(text) > 1500 else ""))

        with col_action:
            checked = st.checkbox("done", value=c.reviewed, key=f"rev_{c.item_id}")
            if checked != c.reviewed:
                state.set_reviewed(c.item_id, checked)
                changed = True

        st.divider()

    return changed


def main() -> None:
    st.set_page_config(page_title="Research Landscape — Review", layout="wide")
    st.markdown(
        """
        <style>
        .block-container { padding-top: 2rem; max-width: 860px; }
        h1 { font-size: 1.4rem !important; font-weight: 400 !important; }
        </style>
    """,
        unsafe_allow_html=True,
    )

    st.title("research landscape — review")

    storage = LocalStorage()
    views = load(storage)
    if not views:
        st.info("No candidates yet — run the monitoring job first.")
        return

    total = len(views)
    reviewed = sum(1 for v in views if v.candidate.reviewed)
    st.caption(
        f"**{total}** total · **{reviewed}** reviewed · **{total - reviewed}** pending"
    )

    with st.sidebar:
        st.markdown("### options")
        show_reviewed = st.checkbox("show reviewed items", value=False)
        run_dates = sorted({v.candidate.run_date for v in views}, reverse=True)
        selected_run = st.selectbox("run date", ["all", *run_dates])

    filtered = (
        views
        if selected_run == "all"
        else [v for v in views if v.candidate.run_date == selected_run]
    )

    tab_labels = []
    for axis_id, axis_label in AXES:
        count = sum(
            1
            for v in filtered
            if v.candidate.axis == axis_id and not v.candidate.reviewed
        )
        tab_labels.append(f"{axis_label} ({count})" if count else axis_label)

    changed = False
    with LandscapeState(state_path(storage)) as state:
        for tab, (axis_id, _) in zip(st.tabs(tab_labels), AXES, strict=True):
            with tab:
                axis_items = [v for v in filtered if v.candidate.axis == axis_id]
                if render_items(axis_items, state, show_reviewed):
                    changed = True

    if changed:
        st.rerun()


if __name__ == "__main__":
    main()
