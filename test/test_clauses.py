"""Test clause layout. The clause text here is made up."""

from ui.clauses import format_clause, split_blocks

CLAUSE = """\
1.1 Garden Tools
We will replace a garden tool that is lost in the shed, as long as the shed was
locked. Tool includes:
• a rake that is attached to a wheelbarrow,
• a spade with a handle that is long enough to reach from the bottom of the
pond, and
• any bucket.
This does not include ladders."""


def test_wrapped_lines_are_joined_and_lists_rebuilt():
    assert split_blocks(CLAUSE) == [
        ("text", "1.1 Garden Tools"),
        (
            "text",
            "We will replace a garden tool that is lost in the shed, as long as "
            "the shed was locked. Tool includes:",
        ),
        ("item", "a rake that is attached to a wheelbarrow,"),
        (
            "item",
            "a spade with a handle that is long enough to reach from the bottom "
            "of the pond, and",
        ),
        ("item", "any bucket."),
        ("text", "This does not include ladders."),
    ]


def test_list_items_lose_only_the_trailing_comma():
    shown = format_clause(CLAUSE)
    assert "- a rake that is attached to a wheelbarrow\n" in shown
    assert r"pond\, and" in shown


def test_list_inside_a_list_is_indented():
    text = "• no paying guests, except:\nfriends,\nfamily.\nThe next rule."
    kinds = [kind for kind, _ in split_blocks(text)]
    assert kinds == ["item", "subitem", "subitem", "text"]
