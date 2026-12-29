"""The steps of the triage workflow. graph.py connects them."""

from operator import add, or_
from pathlib import Path
from typing import Annotated, TypedDict

import anthropic
from langgraph.types import interrupt
from pydantic import Field

from app.llm import assess, check_citations
from app.policies import wording_for
from app.rag import search_for_claim
from app.routing import make_decision
from app.rules import claim_amount, run_checks
from app.schemas import (
    Assessment,
    Claim,
    Clause,
    Decision,
    Flag,
    PolicyRecord,
    Route,
    StrictModel,
)

RECORD_DIR = Path(__file__).parent.parent / "data" / "records"

# Failures that say nothing about the claim, so a person takes over. A bad key
# or model name is not listed: that is a setup mistake and should stop the run.
MODEL_FAILURES = (
    ValueError,  # refused, cut off or badly formed answer
    anthropic.APIConnectionError,
    anthropic.RateLimitError,
    anthropic.InternalServerError,
)


class Review(StrictModel):
    """The human's final choice. It may differ from the recommendation."""

    reviewer: str = Field(min_length=1)
    final_route: Route
    note: str = ""


class State(TypedDict, total=False):
    claim: Claim
    record: PolicyRecord | None
    clauses: list[Clause]
    assessment: Assessment
    decision: Decision
    review: Review
    flags: Annotated[set[Flag], or_]  # steps can add flags, never remove them
    audit: Annotated[list[str], add]


def load_policy_records() -> dict[str, PolicyRecord]:
    paths = sorted(RECORD_DIR.glob("*.json"))
    records = [PolicyRecord.model_validate_json(path.read_text()) for path in paths]
    return {record.policy_number: record for record in records}


def check(state: State) -> State:
    claim = state["claim"]
    record = load_policy_records().get(claim.policy_number)
    flags = run_checks(claim, record)
    found = "found" if record else "not found"
    names = ", ".join(sorted(flags)) or "none"
    return {
        "record": record,
        "flags": flags,
        "audit": [f"check: policy record {found}; flags: {names}"],
    }


def retrieve(state: State) -> State:
    wording = wording_for(state["record"].effective_date)
    clauses = search_for_claim(state["claim"], wording)
    ids = ", ".join(clause.clause_id for clause in clauses) or "none"
    return {
        "clauses": clauses,
        "flags": set() if clauses else {Flag.NO_RELIABLE_CLAUSE},
        "audit": [f"retrieve: wording {wording}; clauses: {ids}"],
    }


def assess_claim(state: State) -> State:
    clauses = state["clauses"]
    try:
        assessment = assess(state["claim"], state["record"], clauses)
        problems = check_citations(assessment, clauses)
    except MODEL_FAILURES as error:
        return {
            "flags": {Flag.ASSESSMENT_FAILED},
            "audit": [f"assess: failed with {type(error).__name__}"],
        }

    flags = set(assessment.flags)
    if problems:
        flags.add(Flag.NO_RELIABLE_CLAUSE)
    names = ", ".join(sorted(assessment.flags)) or "none"
    citations = "; ".join(problems) or "supported"
    return {
        "assessment": assessment,
        "flags": flags,
        "audit": [f"assess: flags: {names}; citations: {citations}"],
    }


def route(state: State) -> State:
    claim, assessment = state["claim"], state.get("assessment")
    # Without an assessment a manual review flag is always set, so the
    # complexity used here cannot affect the route.
    complexity = assessment.complexity if assessment else "high"
    decision = make_decision(
        claim.claim_id, state["flags"], complexity, claim_amount(claim)
    )
    if assessment is None:
        decision.route_changers = ["Resolve the reasons above, then assess again"]
    return {
        "decision": decision,
        "audit": [f"route: recommended {decision.recommended_route}"],
    }


def human_review(state: State) -> State:
    """Pause until a person decides. This step re-runs from the top on resume."""
    decision = state["decision"]
    payload = decision.model_dump(mode="json")
    review = interrupt(payload, response_schema=Review)
    agreed = review.final_route == decision.recommended_route
    verdict = "agreed with" if agreed else "changed"
    return {
        "review": review,
        "audit": [
            f"review: {review.reviewer} {verdict} the recommendation; "
            f"final route {review.final_route}"
        ],
    }
