"""Calls to the triage API. The front end holds no claims logic of its own."""

import os

import httpx

API_URL = os.environ.get("TRIAGE_API", "http://127.0.0.1:8000")
TIMEOUT_SECONDS = 120  # a new claim waits for the model


class ApiError(Exception):
    """A message that can be shown to the user."""


def call(method: str, path: str, body: dict | None = None) -> dict | list:
    try:
        response = httpx.request(
            method, API_URL + path, json=body, timeout=TIMEOUT_SECONDS
        )
    except httpx.ConnectError as error:
        raise ApiError(f"The API is not running at {API_URL}.") from error
    except httpx.TimeoutException as error:
        raise ApiError("The API took too long to answer. Try again.") from error

    if response.status_code >= 500:
        raise ApiError("The API failed. The reason is in its terminal window.")
    if response.is_error:
        raise ApiError(f"The API rejected this: {response.json()['detail']}")
    return response.json()


def list_claims() -> list[dict]:
    return call("GET", "/claims")


def submit_claim(claim: dict) -> dict:
    return call("POST", "/claims", claim)


def send_review(claim_id: str, review: dict) -> dict:
    return call("POST", f"/claims/{claim_id}/review", review)
