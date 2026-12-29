"""A fake search and a fake model, shared by the workflow and API tests."""

import pytest

from app import steps
from app.schemas import Assessment, Clause

CLAUSE = Clause(clause_id="9.9", wording="w", section="s", text="t", distance=0.1)


@pytest.fixture
def fakes(monkeypatch):
    """Replace search and model. Tests can change what each one returns."""
    answers = {"clauses": [CLAUSE], "flags": [], "problems": [], "error": None}

    def fake_assess(claim, record, clauses):
        if answers["error"]:
            raise answers["error"]
        return Assessment(
            rationale="r", citations=[], flags=answers["flags"], complexity="low"
        )

    monkeypatch.setattr(steps, "search_for_claim", lambda *_: answers["clauses"])
    monkeypatch.setattr(steps, "assess", fake_assess)
    monkeypatch.setattr(steps, "check_citations", lambda *_: answers["problems"])
    return answers
