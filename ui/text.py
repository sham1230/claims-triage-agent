"""Turn API values into text for the page."""

import re

ROUTE_COLORS = {
    "manual_review": "gray",
    "fraud_investigation": "red",
    "senior_adjuster": "orange",
    "fast_track": "green",
    "standard_adjuster": "blue",
}


def label(value: str) -> str:
    return value.replace("_", " ").capitalize()


def spell_out(entry: str, flags: list[str]) -> str:
    """Write route and flag names in an audit entry as normal words."""
    for name in [*ROUTE_COLORS, *flags]:
        entry = entry.replace(name, name.replace("_", " "))
    return entry


def money(amount: float | None) -> str:
    return "Not given" if amount is None else f"${amount:,.0f}"


def plain(text: str) -> str:
    """Show text exactly as written, so claim text cannot format the page."""
    escaped = re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", text)
    return escaped.replace("\n", "  \n")
