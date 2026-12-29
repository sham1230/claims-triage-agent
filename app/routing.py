"""Turn flags, complexity and amount into a recommended route."""

from app.schemas import Complexity, Decision, Flag, Route

FAST_TRACK_LIMIT = 5_000  # fast track must be under this
SENIOR_LIMIT = 25_000  # senior adjuster is over this

MANUAL_FLAGS = {
    Flag.MISSING_INFORMATION,
    Flag.NO_RELIABLE_CLAUSE,
    Flag.ASSESSMENT_FAILED,
    Flag.VAGUE_DESCRIPTION,
    Flag.INSTRUCTION_IN_TEXT,
}
FRAUD_FLAGS = {Flag.DUPLICATE_CLAIM, Flag.THEFT_WITHOUT_POLICE_REPORT}
SENIOR_FLAGS = {
    Flag.INJURY,
    Flag.COVERAGE_QUESTION,
    Flag.OUTSIDE_POLICY_PERIOD,
    Flag.DELIVERY_USE,
}
# Too weak to escalate alone, but enough to rule out fast track.
CAUTION_FLAGS = {Flag.EARLY_LOSS, Flag.CONFLICTING_AMOUNTS}


def describe(flags: set[Flag]) -> list[str]:
    return sorted(flag.replace("_", " ").capitalize() for flag in flags)


def choose_route(
    flags: set[Flag], complexity: Complexity, amount: float | None
) -> tuple[Route, list[str]]:
    """Return the first matching route and the reasons for it."""
    if manual := flags & MANUAL_FLAGS:
        return Route.MANUAL_REVIEW, describe(manual)

    if fraud := flags & FRAUD_FLAGS:
        return Route.FRAUD_INVESTIGATION, describe(fraud)

    senior_reasons = describe(flags & SENIOR_FLAGS)
    if complexity == "high":
        senior_reasons.append("High complexity")
    if amount is not None and amount > SENIOR_LIMIT:
        senior_reasons.append(f"Amount is over ${SENIOR_LIMIT:,}")
    if senior_reasons:
        return Route.SENIOR_ADJUSTER, senior_reasons

    blockers = describe(flags)
    if complexity == "medium":
        blockers.append("Medium complexity")
    if amount is None:
        blockers.append("Amount is unknown")
    elif amount >= FAST_TRACK_LIMIT:
        blockers.append(f"Amount is not under ${FAST_TRACK_LIMIT:,}")
    if blockers:
        return Route.STANDARD_ADJUSTER, blockers

    return Route.FAST_TRACK, ["Small, simple claim with no flags"]


def find_route_changers(
    flags: set[Flag], complexity: Complexity, amount: float | None
) -> list[str]:
    """Name each flag that would change the route if it were resolved.

    If no single flag would, check whether resolving all of them together does.
    """
    current, _ = choose_route(flags, complexity, amount)
    options = [{flag} for flag in sorted(flags)]
    if len(flags) > 1:
        options.append(flags)

    changers = []
    for resolved in options:
        if len(resolved) > 1 and changers:
            break
        new_route, _ = choose_route(flags - resolved, complexity, amount)
        if new_route != current:
            names = " and ".join(describe(resolved))
            changers.append(f"{names}: if resolved, {new_route.replace('_', ' ')}")
    return changers


def make_decision(
    claim_id: str, flags: set[Flag], complexity: Complexity, amount: float | None
) -> Decision:
    route, reasons = choose_route(flags, complexity, amount)
    return Decision(
        claim_id=claim_id,
        recommended_route=route,
        reasons=reasons,
        flags=sorted(flags),
        route_changers=find_route_changers(flags, complexity, amount),
    )
