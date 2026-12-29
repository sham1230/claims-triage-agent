"""Connect the steps: check, retrieve, assess, route, then wait for a human."""

import sqlite3
from pathlib import Path
from typing import Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app import steps
from app.schemas import (
    Assessment,
    Claim,
    ClaimType,
    Clause,
    Coverage,
    Decision,
    Flag,
    PolicyRecord,
    Route,
)

# Give this to the checkpointer, so saved state only loads back as these types.
SERIALIZER = JsonPlusSerializer(
    allowed_msgpack_modules=[
        Claim,
        ClaimType,
        PolicyRecord,
        Coverage,
        Clause,
        Assessment,
        Decision,
        steps.Review,
        Flag,
        Route,
    ]
)


def after_check(state: steps.State) -> Literal["retrieve", "route"]:
    """Skip the search and the model when essentials are missing."""
    return "route" if Flag.MISSING_INFORMATION in state["flags"] else "retrieve"


def after_retrieve(state: steps.State) -> Literal["assess", "route"]:
    return "assess" if state["clauses"] else "route"


def build_graph(checkpointer: BaseCheckpointSaver) -> CompiledStateGraph:
    graph = StateGraph(steps.State)
    graph.add_node("check", steps.check)
    graph.add_node("retrieve", steps.retrieve)
    graph.add_node("assess", steps.assess_claim)
    graph.add_node("route", steps.route)
    graph.add_node("human_review", steps.human_review)

    graph.add_edge(START, "check")
    graph.add_conditional_edges("check", after_check)
    graph.add_conditional_edges("retrieve", after_retrieve)
    graph.add_edge("assess", "route")
    graph.add_edge("route", "human_review")
    graph.add_edge("human_review", END)
    return graph.compile(checkpointer=checkpointer)


def open_graph(path: Path) -> CompiledStateGraph:
    """Build the workflow with its state saved in a SQLite file."""
    connection = sqlite3.connect(path, check_same_thread=False)
    return build_graph(SqliteSaver(connection, serde=SERIALIZER))
