"""
Candidate review UI — run with: streamlit run review.py
Reads store/candidates.json, shows items by axis in tabs,
lets you mark items reviewed and add notes.
"""

import json

import streamlit as st
from lab_storage import LocalStorage

CANDIDATES_PATH = LocalStorage().path("state/research-landscape/candidates.json")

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


def load() -> list[dict]:
    if not CANDIDATES_PATH.exists():
        return []
    return json.loads(CANDIDATES_PATH.read_text())


def save(items: list[dict]) -> None:
    CANDIDATES_PATH.parent.mkdir(parents=True, exist_ok=True)
    CANDIDATES_PATH.write_text(json.dumps(items, indent=2))


def fmt_date(iso: str) -> str:
    """2026-05-25 → May 25, 2026"""
    if not iso or len(iso) < 10:
        return iso or "—"
    try:
        from datetime import date

        d = date.fromisoformat(iso[:10])
        return d.strftime("%b %-d, %Y")
    except Exception:
        return iso[:10]


def badge(item_type: str) -> str:
    color = TYPE_COLORS.get(item_type, "#999")
    return (
        f'<span style="font-size:0.68rem;font-weight:600;text-transform:uppercase;'
        f"letter-spacing:0.08em;padding:2px 8px;border-radius:3px;"
        f'border:1px solid {color};color:{color}">{item_type}</span>'
    )


def render_items(items: list[dict], all_items: list[dict], show_reviewed: bool) -> bool:
    """Render a list of items. Returns True if any were changed."""
    changed = False
    visible = [i for i in items if show_reviewed or not i.get("reviewed")]

    if not visible:
        st.caption("nothing here yet — run `python3 run.py` to fetch")
        return False

    pending = sum(1 for i in visible if not i.get("reviewed"))
    st.caption(f"{len(visible)} items · {pending} unreviewed")

    for item in visible:
        global_idx = all_items.index(item)

        col_main, col_action = st.columns([7, 1])
        with col_main:
            st.markdown(
                f"{badge(item.get('item_type', ''))} "
                f"<span style='font-size:0.8rem;color:#888'>"
                f"{item.get('source', '')} · {fmt_date(item.get('date', ''))}"
                f"</span>",
                unsafe_allow_html=True,
            )
            st.markdown(f"**[{item['title']}]({item['url']})**")

            text = (item.get("text") or "").strip()
            if text:
                with st.expander("abstract / excerpt"):
                    st.write(text[:1500] + ("…" if len(text) > 1500 else ""))

        with col_action:
            checked = st.checkbox(
                "done",
                value=item.get("reviewed", False),
                key=f"rev_{global_idx}",
            )
            if checked != item.get("reviewed", False):
                all_items[global_idx]["reviewed"] = checked
                changed = True

        st.divider()

    return changed


def main():
    st.set_page_config(page_title="Research Radar — Review", layout="wide")
    st.markdown(
        """
        <style>
        .block-container { padding-top: 2rem; max-width: 860px; }
        h1 { font-size: 1.4rem !important; font-weight: 400 !important; }
        </style>
    """,
        unsafe_allow_html=True,
    )

    st.title("research radar — review")

    all_items = load()
    if not all_items:
        st.info("No candidates yet — run `python3 run.py` first.")
        return

    total = len(all_items)
    reviewed = sum(1 for i in all_items if i.get("reviewed"))
    st.caption(
        f"**{total}** total · **{reviewed}** reviewed · **{total - reviewed}** pending"
    )

    # ── Sidebar ──────────────────────────────────────
    with st.sidebar:
        st.markdown("### options")
        show_reviewed = st.checkbox("show reviewed items", value=False)
        run_dates = sorted({i.get("run_date", "") for i in all_items}, reverse=True)
        selected_run = st.selectbox("run date", ["all"] + run_dates)

    # Filter by run date if selected
    filtered = (
        all_items
        if selected_run == "all"
        else [i for i in all_items if i.get("run_date") == selected_run]
    )

    # ── Tabs — one per axis ──────────────────────────
    tab_labels = []
    for axis_id, axis_label in AXES:
        count = sum(
            1 for i in filtered if i["axis"] == axis_id and not i.get("reviewed")
        )
        tab_labels.append(f"{axis_label} ({count})" if count else axis_label)

    tabs = st.tabs(tab_labels)
    changed = False

    for tab, (axis_id, _) in zip(tabs, AXES, strict=True):
        with tab:
            axis_items = [i for i in filtered if i["axis"] == axis_id]
            if render_items(axis_items, all_items, show_reviewed):
                changed = True

    if changed:
        save(all_items)
        st.rerun()


if __name__ == "__main__":
    main()
