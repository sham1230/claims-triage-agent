"""Lay out a policy clause for reading. The wording itself never changes.

The text comes from a PDF, so sentences are cut at the edge of the page and
lists are plain lines. This joins the sentences and rebuilds the lists.
"""

import re

from ui.text import plain

FULL_LINE = 68  # nearly every line that wraps in the PDFs is longer than this
SHORT_LINE = 60  # shorter than this is a heading, even without a full stop
NUMBERED_ITEM = re.compile(r"\((\d+(\.\d+)?|[a-z]|[ivx]+)\) ")
INDENT = {"text": "", "item": "- ", "subitem": "    - "}


def starts_block(line: str, previous: str, kind: str) -> bool:
    """Decide if a line starts something new or continues the previous line."""
    if NUMBERED_ITEM.match(line) or previous.endswith(":"):
        return True
    if kind == "subitem" and line[0].islower() and not line.startswith("including "):
        ended = previous.endswith((",", ";", ", or", ", and"))
        return ended or len(previous) < SHORT_LINE
    if line[0].islower():
        return kind == "item" and len(previous) < FULL_LINE and previous.endswith(",")
    if len(previous) < FULL_LINE and previous.endswith((".", ",", ";")):
        return True
    ends_paragraph = kind == "text" and previous.endswith(".")
    return ends_paragraph or len(previous) < SHORT_LINE


def split_blocks(text: str) -> list[tuple[str, str]]:
    """Return (kind, text) blocks, where kind is a key of INDENT."""
    blocks: list[tuple[str, str]] = []
    kind = previous = ""
    for line in text.splitlines():
        if line.startswith("•"):
            kind, line = "item", line.removeprefix("•").strip()
            blocks.append((kind, line))
        elif not blocks or starts_block(line, previous, kind):
            in_list = kind in ("item", "subitem") and line[0].islower()
            kind = "subitem" if in_list else "text"
            blocks.append((kind, line))
        else:
            blocks[-1] = (kind, f"{blocks[-1][1]} {line}")
        previous = line
    return blocks


def format_clause(text: str) -> str:
    """Return Markdown. List items lose the comma or semicolon at their end."""
    parts = []
    for kind, block in split_blocks(text):
        shown = block if kind == "text" else block.rstrip(",;")
        parts.append(INDENT[kind] + plain(shown))
    return "\n\n".join(parts)
