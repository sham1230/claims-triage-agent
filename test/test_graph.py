"""Workflow tests with a fake search and a fake model."""

import pytest
from langgraph.types import Command
from pydantic import ValidationError

from app.graph import open_graph
from app.schemas import Claim, ClaimType, Coverage, Flag, Route

CONFIG = {"configurable": {"thread_id": "CLM-TEST"}}


def make_claim(**changes) -> Claim:
    """A clean claim on a real synthetic policy record."""
    values = {
        "claim_id": "CLM-TEST",
        "policy_number": "SYN-1001",
        "claim_type": "glass",
        "loss_date": "2026-08-14",
        "reported_date": "2026-08-15",
        "description": "A stone from a truck cracked my windshield on the highway.",
        "claimed_amount": 1200,
    }
    return Claim(**values | changes)


@pytest.mark.parametrize(
    "changes, route",
    [
        ({}, Route.FAST_TRACK),
        ({"flags": [Flag.INJURY]}, Route.SENIOR_ADJUSTER),
        ({"problems": ["bad quote"]}, Route.MANUAL_REVIEW),
        ({"clauses": []}, Route.MANUAL_REVIEW),
        ({"error": ValueError("refusal")}, Route.MANUAL_REVIEW),
    ],
)
def test_recommended_route(fakes, tmp_path, changes, route):
    fakes.update(changes)
    state = open_graph(tmp_path / "db").invoke({"claim": make_claim()}, CONFIG)
    assert state["decision"].recommended_route == route
    assert "review" not in state


def test_missing_information_skips_the_model(fakes, tmp_path):
    fakes["error"] = AssertionError("The model should not be called")
    claim = make_claim(loss_date=None)
    state = open_graph(tmp_path / "db").invoke({"claim": claim}, CONFIG)
    assert state["decision"].recommended_route == Route.MANUAL_REVIEW


def test_setup_mistakes_are_not_hidden(fakes, tmp_path):
    fakes["error"] = TypeError("no API key")
    with pytest.raises(TypeError):
        open_graph(tmp_path / "db").invoke({"claim": make_claim()}, CONFIG)


def test_review_resumes_after_a_restart(fakes, tmp_path):
    open_graph(tmp_path / "db").invoke({"claim": make_claim()}, CONFIG)

    reopened = open_graph(tmp_path / "db")
    saved = reopened.get_state(CONFIG)
    assert saved.next == ("human_review",)
    assert isinstance(saved.values["claim"].claim_type, ClaimType)
    assert isinstance(saved.values["record"].coverages[0], Coverage)
    review = {"reviewer": "Sam", "final_route": "standard_adjuster"}
    state = reopened.invoke(Command(resume=review), CONFIG)

    assert state["decision"].recommended_route == Route.FAST_TRACK
    assert state["review"].final_route == Route.STANDARD_ADJUSTER
    steps_run = [entry.split(":")[0] for entry in state["audit"]]
    assert steps_run == ["check", "retrieve", "assess", "route", "review"]
    assert "Sam changed the recommendation" in state["audit"][-1]
    assert reopened.get_state(CONFIG).next == ()


def test_invalid_review_leaves_the_claim_waiting(fakes, tmp_path):
    graph = open_graph(tmp_path / "db")
    graph.invoke({"claim": make_claim()}, CONFIG)
    with pytest.raises(ValidationError):
        graph.invoke(Command(resume={"reviewer": "Sam", "final_route": "pay"}), CONFIG)

    review = {"reviewer": "Sam", "final_route": "fast_track"}
    assert graph.invoke(Command(resume=review), CONFIG)["review"].reviewer == "Sam"
