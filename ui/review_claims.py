"""Page: read the evidence for one claim and record the decision."""

import streamlit as st

from ui.api import ApiError, list_claims, send_review
from ui.evidence import show_claim, show_evidence, show_recommendation
from ui.text import ROUTE_COLORS, label, money, plain, spell_out


def choose_claim(views: list[dict]) -> dict | None:
    """Show the queue in the sidebar and return the selected claim."""
    names = {"waiting_for_review": "Waiting", "reviewed": "Reviewed"}
    by_id = {view["claim"]["claim_id"]: view for view in views}
    opened = by_id.get(st.session_state.pop("open_claim", None))
    if opened:
        st.session_state["status"] = opened["status"]
        st.session_state["claim_id"] = opened["claim"]["claim_id"]

    with st.sidebar:
        status = st.segmented_control(
            "Claims",
            list(names),
            format_func=lambda key: (
                f"{names[key]} ({sum(view['status'] == key for view in views)})"
            ),
            default=None if "status" in st.session_state else "waiting_for_review",
            required=True,
            key="status",
        )
        shown = [key for key, view in by_id.items() if view["status"] == status]
        if not shown:
            st.caption("No claims here.")
            return None
        claim_id = st.radio(
            "Choose a claim",
            shown,
            captions=[
                f"{label(by_id[key]['claim']['claim_type'])}, "
                f"{plain(money(by_id[key]['claim']['claimed_amount']))}"
                for key in shown
            ],
            label_visibility="collapsed",
            key="claim_id",
        )
    return by_id[claim_id]


def show_decision(view: dict) -> None:
    """Show the saved decision, or a form to make one."""
    with st.container(border=True):
        st.markdown("#### Your decision")
        if review := view["review"]:
            st.markdown(f"**{label(review['final_route'])}**")
            st.caption(f"Decided by {plain(review['reviewer'])}")
            st.markdown(plain(review["note"]))
            return

        claim_id = view["claim"]["claim_id"]
        with st.form(f"review-{claim_id}", border=False):
            # No default, so accepting the recommendation is a deliberate choice.
            route = st.radio(
                "Final route", list(ROUTE_COLORS), format_func=label, index=None
            )
            reviewer = st.text_input("Your name")
            note = st.text_area("Note (optional)", height=80)
            submitted = st.form_submit_button(
                "Save decision", type="primary", width="stretch"
            )
        st.caption("A saved decision cannot be changed.")

    if submitted and not (route and reviewer.strip()):
        st.error("Choose a route and enter your name.")
    elif submitted:
        review = {"reviewer": reviewer.strip(), "final_route": route, "note": note}
        send_review(claim_id, review)
        st.session_state["open_claim"] = claim_id
        st.toast("Decision saved")
        st.rerun()


def show_page() -> None:
    view = choose_claim(list_claims())
    if view is None:
        st.title("Review claims", anchor=False)
        st.write("Nothing to show. Add a claim on the New claim page.")
        return

    st.title(view["claim"]["claim_id"], anchor=False)
    evidence, decision = st.columns([2, 1], gap="large")
    with evidence:
        show_recommendation(view["decision"])
        show_claim(view["claim"], view["record"])
        show_evidence(view)
        with st.expander("Audit trail"):
            for entry in view["audit"]:
                entry = spell_out(entry, view["decision"]["flags"])
                st.markdown(f"- {plain(entry)}")
    with decision:
        show_decision(view)


try:
    show_page()
except ApiError as error:
    st.error(str(error))
