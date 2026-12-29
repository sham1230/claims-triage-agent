"""Tests for the scoring and the baselines. No model is called."""

import pytest

from app.schemas import Claim, Route
from evaluation import baselines
from evaluation.baselines import (
    RouteChoice,
    route_with_rules,
    route_with_single_call,
)
from evaluation.compare import summarize
from evaluation.evaluate import Expected, LabelledClaim

CLAIM = Claim(
    claim_id="CLM-TEST",
    claim_type="glass",
    reported_date="2026-08-15",
    description="A stone from a truck cracked my windshield on the highway.",
)


def make_case(route: Route) -> LabelledClaim:
    expected = Expected(route=route, flags=[], why="", clauses=None)
    return LabelledClaim(synthetic=True, claim=CLAIM, expected=expected)


def test_only_risky_claims_count_as_wrongly_fast_tracked():
    wanted = [Route.SENIOR_ADJUSTER, Route.STANDARD_ADJUSTER, Route.MANUAL_REVIEW]
    routes = [Route.FAST_TRACK, Route.FAST_TRACK, Route.MANUAL_REVIEW]
    report = summarize("Test", [make_case(route) for route in wanted], routes)
    assert "correct routes            1/3" in report
    assert "risky claims fast-tracked 1/2" in report


def test_rules_send_an_incomplete_claim_to_manual_review():
    assert route_with_rules(CLAIM, None) == Route.MANUAL_REVIEW


def test_single_call_returns_the_model_route(monkeypatch):
    answer = RouteChoice(reason="r", route=Route.FAST_TRACK)
    monkeypatch.setattr(baselines, "ask", lambda *_: answer)
    assert route_with_single_call(CLAIM, None) == Route.FAST_TRACK


@pytest.mark.parametrize("error, hidden", [(ValueError, True), (TypeError, False)])
def test_single_call_failures(monkeypatch, error, hidden):
    def fail(*_):
        raise error("no answer")

    monkeypatch.setattr(baselines, "ask", fail)
    if hidden:
        assert route_with_single_call(CLAIM, None) == Route.MANUAL_REVIEW
    else:
        with pytest.raises(TypeError):
            route_with_single_call(CLAIM, None)
