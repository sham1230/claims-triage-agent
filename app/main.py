"""The API: submit a claim, list and view claims, and record the human review."""

import os
from collections.abc import Iterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException
from langgraph.types import Command
from pydantic import BaseModel

from app.graph import open_graph
from app.schemas import Assessment, Claim, Clause, Decision, PolicyRecord
from app.steps import Review, State

DEFAULT_DB_PATH = Path(__file__).parent.parent / "claims.sqlite"
DB_PATH = Path(os.environ.get("TRIAGE_DB", DEFAULT_DB_PATH))

# Claims being changed right now. This only works within one server process.
busy_claims: set[str] = set()
busy_lock = Lock()


class ClaimView(BaseModel):
    """What a reviewer needs to accept or change the recommendation."""

    status: Literal["waiting_for_review", "reviewed"]
    decision: Decision
    review: Review | None
    claim: Claim
    record: PolicyRecord | None
    assessment: Assessment | None
    cited_clauses: list[Clause]
    audit: list[str]


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.graph = open_graph(DB_PATH)
    yield
    app.state.graph.checkpointer.conn.close()


app = FastAPI(title="Claims triage agent", lifespan=lifespan)


@contextmanager
def reserve(claim_id: str) -> Iterator[None]:
    """Reject a second request that would change the same claim at once."""
    with busy_lock:
        if claim_id in busy_claims:
            raise HTTPException(409, f"Claim {claim_id} is being processed")
        busy_claims.add(claim_id)
    try:
        yield
    finally:
        with busy_lock:
            busy_claims.remove(claim_id)


def config_for(claim_id: str) -> dict:
    return {"configurable": {"thread_id": claim_id}}


def load_state(claim_id: str) -> State:
    """Return the saved state, or an empty one if there is no decision yet."""
    state = app.state.graph.get_state(config_for(claim_id)).values
    return state if "decision" in state else {}


def load_decided_state(claim_id: str) -> State:
    state = load_state(claim_id)
    if not state:
        raise HTTPException(404, f"Claim {claim_id} has no recommendation yet")
    return state


def make_view(state: State) -> ClaimView:
    assessment = state.get("assessment")
    citations = assessment.citations if assessment else []
    cited_ids = {citation.clause_id for citation in citations}
    clauses = state.get("clauses", [])
    return ClaimView(
        status="reviewed" if "review" in state else "waiting_for_review",
        decision=state["decision"],
        review=state.get("review"),
        claim=state["claim"],
        record=state["record"],
        assessment=assessment,
        cited_clauses=[clause for clause in clauses if clause.clause_id in cited_ids],
        audit=state["audit"],
    )


@app.post("/claims", status_code=201)
def submit_claim(claim: Claim) -> ClaimView:
    """Run the workflow up to the human review. This takes several seconds."""
    with reserve(claim.claim_id):
        if load_state(claim.claim_id):
            raise HTTPException(409, f"Claim {claim.claim_id} already exists")
        # A run that crashed left partial state behind, so start it again.
        app.state.graph.checkpointer.delete_thread(claim.claim_id)
        state = app.state.graph.invoke({"claim": claim}, config_for(claim.claim_id))
        return make_view(state)


@app.get("/claims")
def list_claims() -> list[ClaimView]:
    """Return every claim that has a recommendation, newest report first."""
    checkpoints = app.state.graph.checkpointer.list(None)
    claim_ids = {item.config["configurable"]["thread_id"] for item in checkpoints}
    states = [load_state(claim_id) for claim_id in sorted(claim_ids)]
    views = [make_view(state) for state in states if state]
    return sorted(views, key=lambda view: view.claim.reported_date, reverse=True)


@app.get("/claims/{claim_id}")
def view_claim(claim_id: str) -> ClaimView:
    return make_view(load_decided_state(claim_id))


@app.post("/claims/{claim_id}/review")
def review_claim(claim_id: str, review: Review) -> ClaimView:
    """Record the human's final route. A review cannot be changed afterwards."""
    with reserve(claim_id):
        if "review" in load_decided_state(claim_id):
            raise HTTPException(409, f"Claim {claim_id} is already reviewed")
        command = Command(resume=review.model_dump(mode="json"))
        return make_view(app.state.graph.invoke(command, config_for(claim_id)))
