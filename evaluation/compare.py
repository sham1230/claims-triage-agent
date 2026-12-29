"""Compare the full workflow with rules alone and a single LLM call.
"""

import sys
from concurrent.futures import ThreadPoolExecutor

from langgraph.checkpoint.memory import InMemorySaver

from app.graph import SERIALIZER, build_graph
from app.schemas import Claim, Flag, Route
from app.steps import State, load_policy_records
from evaluation.baselines import route_with_rules, route_with_single_call
from evaluation.evaluate import (
    LabelledClaim,
    load_labelled_claims,
    measure_retrieval,
)

RISKY_ROUTES = {
    Route.MANUAL_REVIEW,
    Route.FRAUD_INVESTIGATION,
    Route.SENIOR_ADJUSTER,
}


def run_workflow(claim: Claim) -> State:
    """Run the full workflow up to the human review."""
    graph = build_graph(InMemorySaver(serde=SERIALIZER))
    config = {"configurable": {"thread_id": claim.claim_id}}
    return graph.invoke({"claim": claim}, config)


def summarize(name: str, cases: list[LabelledClaim], routes: list[Route]) -> str:
    """Report accuracy, and the worst mistake: fast-tracking a risky claim."""
    pairs = list(zip(cases, routes))
    correct = sum(route == case.expected.route for case, route in pairs)
    risky = [pair for pair in pairs if pair[0].expected.route in RISKY_ROUTES]
    unsafe = sum(route == Route.FAST_TRACK for _, route in risky)

    lines = [
        f"\n{name}",
        f"correct routes            {correct}/{len(pairs)}",
        f"risky claims fast-tracked {unsafe}/{len(risky)}",
    ]
    for case, route in pairs:
        if route != case.expected.route:
            claim_id, wanted = case.claim.claim_id, case.expected.route
            lines.append(f"  {claim_id}  {route} (want {wanted})")
    return "\n".join(lines)


def summarize_citations(states: list[State]) -> str:
    """Count the assessments whose citations passed the citation check."""
    assessed = [state for state in states if "assessment" in state]
    failed = [
        state for state in assessed if Flag.NO_RELIABLE_CLAUSE in state["flags"]
    ]
    lines = [f"citations supported       {len(assessed) - len(failed)}/{len(assessed)}"]
    for state in failed:
        problem = next(line for line in state["audit"] if line.startswith("assess"))
        lines.append(f"  {state['claim'].claim_id}  {problem}")
    return "\n".join(lines)


def compare(cases: list[LabelledClaim]) -> None:
    records = load_policy_records()
    measure_retrieval(cases, records)

    claims = [case.claim for case in cases]
    claim_records = [records.get(claim.policy_number) for claim in claims]
    with ThreadPoolExecutor(max_workers=5) as pool:
        by_rules = list(pool.map(route_with_rules, claims, claim_records))
        by_model = list(pool.map(route_with_single_call, claims, claim_records))
        states = list(pool.map(run_workflow, claims))
    by_workflow = [state["decision"].recommended_route for state in states]

    print(summarize("Rules only", cases, by_rules))
    print(summarize("Single LLM call", cases, by_model))
    print(summarize("Full workflow", cases, by_workflow))
    print(summarize_citations(states))


if __name__ == "__main__":
    folder = "holdout" if "--holdout" in sys.argv else "claims"
    compare(load_labelled_claims(folder))
