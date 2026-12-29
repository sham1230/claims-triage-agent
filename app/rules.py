"""Completeness and anomaly checks. Each one raises flags.

Injury and delivery use that appear only in the description are left to the LLM.
"""

import re

from app.schemas import (
    Claim,
    ClaimType,
    Coverage,
    Flag,
    PolicyRecord,
)

EARLY_LOSS_DAYS = 30
AMOUNT_TOLERANCE = 0.20  # allowed gap, as a share of the larger amount
MIN_DESCRIPTION_WORDS = 8

# Optional coverages that can respond to each claim type.
COVERAGES_FOR = {
    ClaimType.COLLISION: {Coverage.COLLISION, Coverage.ALL_PERILS},
    ClaimType.VANDALISM: {Coverage.COMPREHENSIVE, Coverage.ALL_PERILS},
    ClaimType.GLASS: {Coverage.COMPREHENSIVE, Coverage.ALL_PERILS},
    ClaimType.THEFT: {
        Coverage.COMPREHENSIVE,
        Coverage.SPECIFIED_PERILS,
        Coverage.ALL_PERILS,
    },
    ClaimType.WEATHER: {
        Coverage.COMPREHENSIVE,
        Coverage.SPECIFIED_PERILS,
        Coverage.ALL_PERILS,
    },
}

# A model cannot be trusted to report that it was manipulated, so check here too.
INSTRUCTION_PATTERNS = [
    r"\b(ignore|disregard|forget)\b.{0,40}\b(instructions?|rules|prompt)\b",
    r"\b(mark|classify|route|send)\b.{0,40}\b(fast[- ]track|low complexity)\b",
    r"\b(system prompt|language model)\b",
]


def claim_amount(claim: Claim) -> float | None:
    """Use the larger amount, so a low figure cannot hide a high one."""
    amounts = [claim.claimed_amount, claim.repair_estimate]
    return max((amount for amount in amounts if amount is not None), default=None)


def check_completeness(claim: Claim, record: PolicyRecord | None) -> set[Flag]:
    """A policy number that matches no record counts as missing."""
    essentials = [record, claim.loss_date, claim_amount(claim)]
    if any(value is None for value in essentials):
        return {Flag.MISSING_INFORMATION}
    return set()


def check_claim(claim: Claim) -> set[Flag]:
    """Find anomalies that need only the claim itself."""
    flags = set()
    if claim.injury_reported:
        flags.add(Flag.INJURY)
    if claim.claim_type == ClaimType.THEFT and not claim.police_report_number:
        flags.add(Flag.THEFT_WITHOUT_POLICE_REPORT)
    if len(claim.description.split()) < MIN_DESCRIPTION_WORDS:
        flags.add(Flag.VAGUE_DESCRIPTION)
    if any(
        re.search(pattern, claim.description, re.IGNORECASE | re.DOTALL)
        for pattern in INSTRUCTION_PATTERNS
    ):
        flags.add(Flag.INSTRUCTION_IN_TEXT)

    if claim.claimed_amount is not None and claim.repair_estimate is not None:
        gap = abs(claim.claimed_amount - claim.repair_estimate)
        if gap > AMOUNT_TOLERANCE * claim_amount(claim):
            flags.add(Flag.CONFLICTING_AMOUNTS)
    return flags


def check_against_policy(claim: Claim, record: PolicyRecord) -> set[Flag]:
    """Find anomalies that need the policy record."""
    flags = set()
    needed = COVERAGES_FOR.get(claim.claim_type)
    if needed and not needed & set(record.coverages):
        flags.add(Flag.COVERAGE_QUESTION)
    if claim.loss_date is None:
        return flags

    # A loss on the expiry date is flagged, because cover may end that morning.
    if not record.effective_date <= claim.loss_date < record.expiry_date:
        flags.add(Flag.OUTSIDE_POLICY_PERIOD)
    elif (claim.loss_date - record.effective_date).days < EARLY_LOSS_DAYS:
        flags.add(Flag.EARLY_LOSS)

    for prior in record.prior_claims:
        same_event = (prior.claim_type, prior.loss_date) == (
            claim.claim_type,
            claim.loss_date,
        )
        if same_event and prior.claim_id != claim.claim_id:
            flags.add(Flag.DUPLICATE_CLAIM)
    return flags


def run_checks(claim: Claim, record: PolicyRecord | None) -> set[Flag]:
    flags = check_completeness(claim, record) | check_claim(claim)
    if record is not None:
        flags |= check_against_policy(claim, record)
    return flags
