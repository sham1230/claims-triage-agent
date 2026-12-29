"""Page: enter a claim and send it for triage."""

import json
from datetime import date, datetime
from pathlib import Path

import streamlit as st

from app.schemas import ClaimType
from ui.api import ApiError, submit_claim
from ui.text import label

SAMPLE_DIR = Path(__file__).parent.parent / "data" / "claims"
SAMPLES = {
    "Cracked windshield": "CLM-011",
    "Child hit her head": "CLM-021",
    "Parcel delivery": "CLM-023",
    "Theft, no police report": "CLM-007",
    "Text that instructs the system": "CLM-009",
}
INJURY_ANSWERS = {"Not answered": None, "No": False, "Yes": True}
DATE_FIELDS = ["loss_date", "reported_date"]


def fill_form() -> None:
    """Copy the chosen sample into the form fields."""
    name = st.session_state["sample"]
    if name is None:
        return
    path = SAMPLE_DIR / f"{SAMPLES[name]}.json"
    claim = json.loads(path.read_text())["claim"]
    for field in DATE_FIELDS:
        claim[field] = date.fromisoformat(claim[field]) if claim[field] else None
    for field in ["claimed_amount", "repair_estimate"]:
        claim[field] = None if claim[field] is None else float(claim[field])
    claim["injury_reported"] = next(
        text
        for text, value in INJURY_ANSWERS.items()
        if value is claim["injury_reported"]
    )
    del claim["claim_id"]  # each submission gets a new one
    st.session_state.update(claim)


def show_form() -> tuple[bool, dict]:
    """Return whether the form was sent, and the claim in the API's format."""
    claim = {"claim_id": f"WEB-{datetime.now():%y%m%d-%H%M%S}"}
    with st.form("claim"):
        claim["description"] = st.text_area(
            "What happened?", key="description", height=120
        )
        left, right = st.columns(2)
        claim["claim_type"] = left.selectbox(
            "Type", list(ClaimType), format_func=label, key="claim_type"
        )
        claim["policy_number"] = right.text_input(
            "Policy number", key="policy_number", placeholder="SYN-1001"
        )
        claim["loss_date"] = left.date_input("Loss date", None, key="loss_date")
        claim["reported_date"] = right.date_input("Reported date", key="reported_date")
        claim["claimed_amount"] = left.number_input(
            "Claimed amount ($)", 0.0, value=None, step=100.0, key="claimed_amount"
        )
        claim["repair_estimate"] = right.number_input(
            "Repair estimate ($)", 0.0, value=None, step=100.0, key="repair_estimate"
        )
        injury = left.selectbox(
            "Was anyone hurt?", list(INJURY_ANSWERS), key="injury_reported"
        )
        claim["police_report_number"] = right.text_input(
            "Police report number", key="police_report_number"
        )
        sent = st.form_submit_button("Get recommendation", type="primary")

    claim["injury_reported"] = INJURY_ANSWERS[injury]
    for field in DATE_FIELDS:
        claim[field] = claim[field].isoformat() if claim[field] else None
    for field in ["policy_number", "police_report_number"]:
        claim[field] = (claim[field] or "").strip() or None
    return sent, claim


st.title("New claim", anchor=False)
st.caption("Use made-up details only. Claim text is sent to the Claude API.")
st.pills("Start from a sample", list(SAMPLES), key="sample", on_change=fill_form)
messages = st.container()  # above the form, so it is seen without scrolling
sent, claim = show_form()

if sent and not claim["description"].strip():
    messages.error("Describe what happened.")
elif sent and claim["reported_date"] is None:
    messages.error("Enter the reported date.")
elif sent:
    try:
        with messages, st.spinner("Checking the claim. This takes about 10 seconds."):
            submit_claim(claim)
    except ApiError as error:
        messages.error(str(error))
    else:
        st.session_state["open_claim"] = claim["claim_id"]
        st.switch_page("review_claims.py")
