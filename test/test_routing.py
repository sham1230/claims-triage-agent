"""Unit tests for the routing rules."""

import pytest

from app.routing import (
    CAUTION_FLAGS,
    FRAUD_FLAGS,
    MANUAL_FLAGS,
    SENIOR_FLAGS,
    choose_route,
    make_decision,
)
from app.schemas import Flag, Route


@pytest.mark.parametrize(
    "amount, complexity, expected",
    [
        (4999.99, "low", Route.FAST_TRACK),
        (5000, "low", Route.STANDARD_ADJUSTER),
        (25000, "low", Route.STANDARD_ADJUSTER),
        (25000.01, "low", Route.SENIOR_ADJUSTER),
        (1000, "medium", Route.STANDARD_ADJUSTER),
        (1000, "high", Route.SENIOR_ADJUSTER),
        (None, "low", Route.STANDARD_ADJUSTER),
    ],
)
def test_amount_and_complexity_limits(amount, complexity, expected):
    assert choose_route(set(), complexity, amount)[0] == expected


def test_every_flag_belongs_to_exactly_one_group():
    groups = [*MANUAL_FLAGS, *FRAUD_FLAGS, *SENIOR_FLAGS, *CAUTION_FLAGS]
    assert sorted(groups) == sorted(Flag)


@pytest.mark.parametrize("flag", Flag)
def test_any_flag_prevents_fast_track(flag):
    assert choose_route({flag}, "low", 1000)[0] != Route.FAST_TRACK


def test_first_matching_rule_wins():
    flags = {Flag.EARLY_LOSS, Flag.INJURY}
    assert choose_route(flags, "low", 1000)[0] == Route.SENIOR_ADJUSTER
    flags.add(Flag.DUPLICATE_CLAIM)
    assert choose_route(flags, "low", 1000)[0] == Route.FRAUD_INVESTIGATION
    flags.add(Flag.MISSING_INFORMATION)
    assert choose_route(flags, "low", 1000)[0] == Route.MANUAL_REVIEW


@pytest.mark.parametrize(
    "flags, amount, expected",
    [
        (set(), 1000, []),
        ({Flag.INJURY}, 1000, ["Injury: if resolved, fast track"]),
        ({Flag.INJURY}, 30000, []),  # still senior because of the amount
        (
            {Flag.EARLY_LOSS, Flag.CONFLICTING_AMOUNTS},
            1000,
            ["Conflicting amounts and Early loss: if resolved, fast track"],
        ),
    ],
)
def test_route_changers(flags, amount, expected):
    assert make_decision("CLM-TEST", flags, "low", amount).route_changers == expected
