"""API tests with a fake search and a fake model."""

import pytest
from fastapi.testclient import TestClient

from app import main

CLAIM = {
    "claim_id": "CLM-TEST",
    "policy_number": "SYN-1001",
    "claim_type": "glass",
    "loss_date": "2026-08-14",
    "reported_date": "2026-08-15",
    "description": "A stone from a truck cracked my windshield on the highway.",
    "claimed_amount": 1200,
}
REVIEW = {"reviewer": "Sam", "final_route": "standard_adjuster"}


@pytest.fixture
def client(fakes, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "claims.sqlite")
    with TestClient(main.app, raise_server_exceptions=False) as client:
        yield client


def test_submit_view_and_review(client):
    submitted = client.post("/claims", json=CLAIM)
    assert submitted.status_code == 201
    assert submitted.json()["status"] == "waiting_for_review"
    assert submitted.json()["decision"]["recommended_route"] == "fast_track"
    assert client.get("/claims/CLM-TEST").json() == submitted.json()

    reviewed = client.post("/claims/CLM-TEST/review", json=REVIEW)
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "reviewed"
    assert reviewed.json()["review"]["final_route"] == "standard_adjuster"
    assert reviewed.json()["decision"]["recommended_route"] == "fast_track"
    assert client.get("/claims/CLM-TEST").json() == reviewed.json()


def test_claim_survives_a_restart(client):
    submitted = client.post("/claims", json=CLAIM).json()
    with TestClient(main.app) as restarted:
        assert restarted.get("/claims/CLM-TEST").json() == submitted
        response = restarted.post("/claims/CLM-TEST/review", json=REVIEW)
        assert response.status_code == 200


def test_missing_information_is_accepted_for_manual_review(client):
    response = client.post("/claims", json=CLAIM | {"loss_date": None})
    assert response.status_code == 201
    assert response.json()["decision"]["recommended_route"] == "manual_review"


def test_list_leaves_out_crashed_claims(client, fakes):
    assert client.get("/claims").json() == []
    client.post("/claims", json=CLAIM)
    fakes["error"] = TypeError("no API key")
    client.post("/claims", json=CLAIM | {"claim_id": "CLM-CRASH"})

    listed = client.get("/claims").json()
    assert listed == [client.get("/claims/CLM-TEST").json()]


def test_unknown_claim(client):
    assert client.get("/claims/CLM-NONE").status_code == 404
    assert client.post("/claims/CLM-NONE/review", json=REVIEW).status_code == 404


def test_same_claim_or_review_twice(client):
    client.post("/claims", json=CLAIM)
    assert client.post("/claims", json=CLAIM).status_code == 409

    client.post("/claims/CLM-TEST/review", json=REVIEW)
    second = REVIEW | {"final_route": "fast_track"}
    assert client.post("/claims/CLM-TEST/review", json=second).status_code == 409
    saved = client.get("/claims/CLM-TEST").json()
    assert saved["review"]["final_route"] == "standard_adjuster"


@pytest.mark.parametrize(
    "changes", [{"claim_id": "a/b"}, {"claim_type": "boat"}, {"typo": 1}]
)
def test_invalid_claim(client, changes):
    assert client.post("/claims", json=CLAIM | changes).status_code == 422


@pytest.mark.parametrize("changes", [{"final_route": "pay"}, {"reviewer": ""}])
def test_invalid_review_leaves_the_claim_waiting(client, changes):
    client.post("/claims", json=CLAIM)
    response = client.post("/claims/CLM-TEST/review", json=REVIEW | changes)
    assert response.status_code == 422
    assert client.get("/claims/CLM-TEST").json()["status"] == "waiting_for_review"


def test_crashed_claim_can_be_submitted_again(client, fakes):
    fakes["error"] = TypeError("no API key")
    assert client.post("/claims", json=CLAIM).status_code == 500
    assert client.get("/claims/CLM-TEST").status_code == 404

    fakes["error"] = None
    response = client.post("/claims", json=CLAIM)
    assert response.status_code == 201
    assert len(response.json()["audit"]) == 4


def test_claim_being_processed_is_rejected(client):
    with main.reserve("CLM-TEST"):
        assert client.post("/claims", json=CLAIM).status_code == 409
    assert client.post("/claims", json=CLAIM).status_code == 201
