"""Show the recommendation, the claim and the policy evidence behind it."""

import streamlit as st

from ui.clauses import format_clause
from ui.text import ROUTE_COLORS, label, money, plain


def show_recommendation(decision: dict) -> None:
    route = decision["recommended_route"]
    with st.container(border=True):
        st.caption("Recommended route")
        st.subheader(f":{ROUTE_COLORS[route]}[{label(route)}]", anchor=False)
        st.markdown(f"**Why:** {plain(', '.join(decision['reasons']))}")
        for changer in decision["route_changers"]:
            st.caption(f"What would change this: {plain(changer)}")


def show_claim(claim: dict, record: dict | None) -> None:
    st.markdown("#### What happened")
    st.markdown(plain(claim["description"]))
    facts = {
        "Type": label(claim["claim_type"]),
        "Claimed": money(claim["claimed_amount"]),
        "Repair estimate": money(claim["repair_estimate"]),
        "Loss date": claim["loss_date"] or "Not given",
        "Reported": claim["reported_date"],
        "Police report": claim["police_report_number"] or "None",
        "Policy": claim["policy_number"] or "Not given",
        "Vehicle": record["vehicle"] if record else "No policy record found",
    }
    for start in (0, 4):
        row = list(facts.items())[start : start + 4]
        for column, (name, value) in zip(st.columns(4), row):
            column.caption(name)
            column.markdown(plain(value))


def show_evidence(view: dict) -> None:
    st.markdown("#### Coverage check")
    st.caption("Policy wording related to this claim. It does not measure severity.")
    assessment = view["assessment"]
    if assessment is None:
        st.info("The model did not assess this claim. See the audit trail below.")
        return

    if "no_reliable_clause" in view["decision"]["flags"]:
        problem = next(entry for entry in view["audit"] if "citations: " in entry)
        st.warning(f"Check this evidence. {plain(problem.split('citations: ', 1)[1])}")
    st.markdown(plain(assessment["rationale"]))
    clauses = {clause["clause_id"]: clause for clause in view["cited_clauses"]}
    for citation in assessment["citations"]:
        clause = clauses.get(citation["clause_id"])
        st.markdown(f"> {plain(' '.join(citation['quote'].split()))}")
        with st.expander(f"Clause {plain(citation['clause_id'])}"):
            if clause:
                st.caption(plain(clause["section"]))
                st.markdown(format_clause(clause["text"]))
            else:
                st.warning("This clause was not in the search results.")
