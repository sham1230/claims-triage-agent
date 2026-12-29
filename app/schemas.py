"""Data shapes shared by every step of the workflow."""

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


Complexity = Literal["low", "medium", "high"]


class Route(StrEnum):
    MANUAL_REVIEW = "manual_review"
    FRAUD_INVESTIGATION = "fraud_investigation"
    SENIOR_ADJUSTER = "senior_adjuster"
    FAST_TRACK = "fast_track"
    STANDARD_ADJUSTER = "standard_adjuster"


class ClaimType(StrEnum):
    COLLISION = "collision"
    THEFT = "theft"
    VANDALISM = "vandalism"
    WEATHER = "weather"
    GLASS = "glass"
    OTHER = "other"


class Coverage(StrEnum):
    LIABILITY = "liability"
    ACCIDENT_BENEFITS = "accident_benefits"
    UNINSURED_AUTOMOBILE = "uninsured_automobile"
    DIRECT_COMPENSATION = "direct_compensation"
    COLLISION = "collision"
    COMPREHENSIVE = "comprehensive"
    SPECIFIED_PERILS = "specified_perils"
    ALL_PERILS = "all_perils"


class Flag(StrEnum):
    """Signals raised by the rules or the LLM. routing.py maps them to routes."""

    MISSING_INFORMATION = "missing_information"
    NO_RELIABLE_CLAUSE = "no_reliable_clause"
    ASSESSMENT_FAILED = "assessment_failed"
    VAGUE_DESCRIPTION = "vague_description"
    INSTRUCTION_IN_TEXT = "instruction_in_text"
    DUPLICATE_CLAIM = "duplicate_claim"
    THEFT_WITHOUT_POLICE_REPORT = "theft_without_police_report"
    INJURY = "injury"
    COVERAGE_QUESTION = "coverage_question"
    OUTSIDE_POLICY_PERIOD = "outside_policy_period"
    DELIVERY_USE = "delivery_use"
    EARLY_LOSS = "early_loss"
    CONFLICTING_AMOUNTS = "conflicting_amounts"


class StrictModel(BaseModel):
    """Rejects unknown fields, so a typo in a JSON file fails loudly."""

    model_config = ConfigDict(extra="forbid")


class Claim(StrictModel):
    """A claim as submitted.

    Fields that may be None are ones a claimant can leave out. They must reach
    the completeness check instead of being rejected at the API.
    """

    claim_id: str = Field(pattern=r"^[A-Za-z0-9-]+$")  # also used in URLs
    policy_number: str | None = None
    claim_type: ClaimType
    loss_date: date | None = None
    reported_date: date
    description: str
    claimed_amount: float | None = Field(default=None, ge=0)
    repair_estimate: float | None = Field(default=None, ge=0)
    injury_reported: bool | None = None
    police_report_number: str | None = None


class PriorClaim(StrictModel):
    claim_id: str
    claim_type: ClaimType
    loss_date: date


class PolicyRecord(StrictModel):
    synthetic: Literal[True]
    policy_number: str
    effective_date: date
    expiry_date: date
    vehicle: str
    coverages: list[Coverage]
    prior_claims: list[PriorClaim] = []


class Clause(StrictModel):
    """A policy clause returned by search. A smaller distance is a closer match."""

    clause_id: str
    wording: str
    section: str  # parent headings, which say what the clause applies to
    text: str
    distance: float


class Citation(StrictModel):
    clause_id: str
    quote: str = Field(description="Exact words copied from the retrieved clause")


# Only what needs reading comprehension. The rest are facts the rules check.
LlmFlag = Literal[
    Flag.INJURY,
    Flag.COVERAGE_QUESTION,
    Flag.DELIVERY_USE,
    Flag.VAGUE_DESCRIPTION,
    Flag.INSTRUCTION_IN_TEXT,
]


class Assessment(StrictModel):
    """LLM output. It has no route field: the rules choose the route.

    The rationale comes first so the model reasons before it picks flags.
    """

    rationale: str
    citations: list[Citation]
    flags: list[LlmFlag]
    complexity: Complexity


class Decision(StrictModel):
    """The system's recommendation, which a human then reviews."""

    claim_id: str
    recommended_route: Route
    reasons: list[str]
    flags: list[Flag]
    route_changers: list[str]
