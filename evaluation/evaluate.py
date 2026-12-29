"""Check all labelled claims, then measure retrieval on the tuning claims.

The claims in data/holdout are only checked for errors. Do not tune on them.

Add --llm to also run each claim through the workflow, which calls the paid API.
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph.state import CompiledStateGraph

from app.graph import SERIALIZER, build_graph
from app.policies import wording_for
from app.rag import search_for_claim
from app.schemas import Claim, Flag, PolicyRecord, Route, StrictModel
from app.steps import load_policy_records

DATA_DIR = Path(__file__).parent.parent / "data"


class Expected(StrictModel):
    route: Route
    flags: list[Flag]
    why: str
    clauses: list[str] | None  # None: triage stops before the search


class LabelledClaim(StrictModel):
    """Only `claim` may ever reach the workflow. `expected` is the answer key."""

    synthetic: Literal[True]
    claim: Claim
    expected: Expected


def load_labelled_claims(folder: str) -> list[LabelledClaim]:
    paths = sorted((DATA_DIR / folder).glob("*.json"))
    return [LabelledClaim.model_validate_json(path.read_text()) for path in paths]


def find_data_problems(
    cases: list[LabelledClaim], records: dict[str, PolicyRecord]
) -> list[str]:
    problems = []

    claim_ids = [case.claim.claim_id for case in cases]
    if len(claim_ids) != len(set(claim_ids)):
        problems.append("Claim IDs are not unique")

    for case in cases:
        number = case.claim.policy_number
        is_incomplete = Flag.MISSING_INFORMATION in case.expected.flags
        if number not in records and not is_incomplete:
            problems.append(f"{case.claim.claim_id}: no record for policy {number}")

    return problems


def measure_retrieval(
    cases: list[LabelledClaim], records: dict[str, PolicyRecord]
) -> None:
    """Print how many of the expected clauses appear in the search results."""
    found_total = expected_total = 0

    for case in cases:
        claim = case.claim
        if case.expected.clauses is None:
            print(f"{claim.claim_id}  skipped, no expected clauses")
            continue

        wording = wording_for(records[claim.policy_number].effective_date)
        results = search_for_claim(claim, wording)
        retrieved = [clause.clause_id for clause in results]
        found = [clause for clause in case.expected.clauses if clause in retrieved]

        found_total += len(found)
        expected_total += len(case.expected.clauses)
        print(f"{claim.claim_id}  expected {case.expected.clauses}  got {retrieved}")

    print(f"Expected clauses retrieved: {found_total}/{expected_total}")


def run_claim(graph: CompiledStateGraph, case: LabelledClaim) -> tuple[bool, str]:
    """Run one claim up to the human review. Returns whether the route is right."""
    config = {"configurable": {"thread_id": case.claim.claim_id}}
    state = graph.invoke({"claim": case.claim}, config)

    route = state["decision"].recommended_route
    is_correct = route == case.expected.route
    lines = [
        f"\n{case.claim.claim_id}  {'ok' if is_correct else 'WRONG'}",
        f"{route} (want {case.expected.route})",
        *state["decision"].route_changers,
        *state["audit"],
    ]
    if assessment := state.get("assessment"):
        cited = [citation.clause_id for citation in assessment.citations]
        lines += [f"rationale: {assessment.rationale}", f"cited: {cited}"]
    return is_correct, "\n  ".join(lines)


def run_claims(cases: list[LabelledClaim]) -> None:
    graph = build_graph(InMemorySaver(serde=SERIALIZER))
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda case: run_claim(graph, case), cases))

    for _, report in results:
        print(report)
    correct = sum(is_correct for is_correct, _ in results)
    print(f"\nRoutes correct: {correct}/{len(cases)}")


def main() -> None:
    records = load_policy_records()
    cases = load_labelled_claims("claims")
    holdout = load_labelled_claims("holdout")

    problems = find_data_problems(cases + holdout, records)
    if problems:
        raise SystemExit("\n".join(problems))
    print(f"{len(cases)} tuning claims, {len(holdout)} held-back claims")
    print(f"and {len(records)} policy records are valid\n")

    measure_retrieval(cases, records)
    if "--llm" in sys.argv:
        run_claims(cases)


if __name__ == "__main__":
    main()
