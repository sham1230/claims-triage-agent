"""Unit tests for the citation check. No model is needed."""

import pytest
from pydantic import ValidationError

from app import llm
from app.llm import SupportCheck
from app.schemas import Assessment, Clause

CLAUSE = Clause(
    clause_id="9.9",
    wording="test",
    section="Test Section",
    text="9.9 Test Clause\nWe will pay for\n• falling objects, and\n• the car’s glass.",
    distance=0.1,
)


def make_assessment(*citations: tuple[str, str]) -> Assessment:
    return Assessment(
        rationale="A stone broke the glass.",
        citations=[{"clause_id": id, "quote": quote} for id, quote in citations],
        flags=[],
        complexity="low",
    )


@pytest.mark.parametrize(
    "citations, problem",
    [
        ([("9.9", "we will pay for falling objects")], None),
        ([("9.9", "falling objects, and the car's glass.")], None),
        ([], "No clause was cited"),
        ([("1.1", "We will pay for falling objects")], "Clause 1.1 was not retrieved"),
        ([("9.9", "We will pay for flood damage")], "Quote is not in clause 9.9"),
        ([("9.9", "We will pay")], "Quote from clause 9.9 is too short"),
    ],
)
def test_find_citation_problems(citations, problem):
    problems = llm.find_citation_problems(make_assessment(*citations), [CLAUSE])
    assert problems == ([problem] if problem else [])


@pytest.mark.parametrize("supported, problem_count", [(True, 0), (False, 1)])
def test_support_verdict_decides_the_result(monkeypatch, supported, problem_count):
    verdict = SupportCheck(reason="Test", supported=supported)
    monkeypatch.setattr(llm, "ask", lambda *args: verdict)
    assessment = make_assessment(("9.9", "We will pay for falling objects"))
    assert len(llm.check_citations(assessment, [CLAUSE])) == problem_count


def test_bad_citation_skips_the_second_model_call(monkeypatch):
    def fail(*args):
        raise AssertionError("The model should not be called")

    monkeypatch.setattr(llm, "ask", fail)
    assert llm.check_citations(make_assessment(), [CLAUSE])


def test_model_can_only_raise_the_flags_it_should_judge():
    reply = '{"rationale": "x", "citations": [], "flags": ["%s"], "complexity": "low"}'
    assert Assessment.model_validate_json(reply % "injury").flags == ["injury"]
    with pytest.raises(ValidationError):
        Assessment.model_validate_json(reply % "duplicate_claim")
