"""Front end tests with a fake API."""

import pytest
from streamlit.testing.v1 import AppTest

from ui import api
from ui.text import plain

VIEW = {
    "status": "waiting_for_review",
    "decision": {
        "recommended_route": "senior_adjuster",
        "reasons": ["Injury"],
        "flags": ["injury"],
        "route_changers": ["Injury: if resolved, fast track"],
    },
    "review": None,
    "claim": {
        "claim_id": "CLM-TEST",
        "policy_number": "SYN-1001",
        "claim_type": "collision",
        "loss_date": "2026-08-14",
        "reported_date": "2026-08-15",
        "description": "I hit a post. **My neck hurts.**",
        "claimed_amount": 1200,
        "repair_estimate": None,
        "police_report_number": None,
    },
    "record": None,
    "assessment": None,
    "cited_clauses": [],
    "audit": ["check: policy record not found"],
}


@pytest.fixture
def calls(monkeypatch):
    """Replace the API and record what the page sends to it."""
    sent = []

    def fake_call(method, path, body=None):
        if method == "GET":
            return [VIEW]
        sent.append((path, body))
        return VIEW

    monkeypatch.setattr(api, "call", fake_call)
    return sent


def open_page(name: str) -> AppTest:
    page = AppTest.from_file(f"../ui/{name}.py", default_timeout=10).run()
    assert not page.exception
    return page


def test_claim_text_cannot_format_the_page(calls):
    page = open_page("review_claims")
    shown = [block.value for block in page.markdown]
    assert plain(VIEW["claim"]["description"]) in shown
    assert plain("**bold** $x$ :red[x]") == r"\*\*bold\*\* \$x\$ \:red\[x\]"


def test_citation_problem_is_shown(calls, monkeypatch):
    assessment = {"rationale": "r", "citations": []}
    decision = VIEW["decision"] | {"flags": ["no_reliable_clause"]}
    audit = ["assess: flags: none; citations: No clause was cited"]
    changes = {"assessment": assessment, "decision": decision, "audit": audit}
    monkeypatch.setattr(api, "call", lambda *_: [VIEW | changes])
    page = open_page("review_claims")
    assert "No clause was cited" in page.warning[0].value


def test_audit_trail_uses_plain_words(calls, monkeypatch):
    decision = VIEW["decision"] | {"flags": ["missing_information"]}
    audit = [
        "check: policy record not found; flags: missing_information",
        "route: recommended fast_track",
    ]
    changes = {"decision": decision, "audit": audit}
    monkeypatch.setattr(api, "call", lambda *_: [VIEW | changes])
    page = open_page("review_claims")
    shown = " ".join(item.value for item in page.markdown)
    assert "recommended fast track" in shown
    assert "missing information" in shown
    assert "_" not in shown


def test_decision_needs_a_route_and_a_name(calls):
    page = open_page("review_claims")
    page.button[0].click().run()
    assert page.error[0].value == "Choose a route and enter your name."
    assert calls == []


def test_decision_is_sent(calls):
    page = open_page("review_claims")
    final_route = next(radio for radio in page.radio if radio.label == "Final route")
    final_route.set_value("fast_track")
    page.text_input[0].set_value(" Sam ")
    page.button[0].click().run()
    review = {"reviewer": "Sam", "final_route": "fast_track", "note": ""}
    assert calls == [("/claims/CLM-TEST/review", review)]


def test_sample_fills_the_form(calls):
    page = open_page("new_claim")
    page.button_group[0].set_value("Child hit her head").run()
    assert not page.exception
    assert "headaches" in page.text_area[0].value
    assert page.number_input[0].value == 2200


def test_stopped_api_is_explained(monkeypatch):
    monkeypatch.setattr(api, "API_URL", "http://127.0.0.1:9")
    page = open_page("review_claims")
    assert "The API is not running" in page.error[0].value
