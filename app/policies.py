"""Read the OAP 1 policy PDFs and split them into numbered clauses."""

import re
from datetime import date
from pathlib import Path

import pdfplumber

POLICY_DIR = Path(__file__).parent.parent / "data" / "policies"

OLD_WORDING = "before-2026-07"
NEW_WORDING = "from-2026-07"
NEW_WORDING_START = date(2026, 7, 1)

# The same in both wordings. Listed here because the titles are floating text
# boxes in the PDFs, so their position in the extracted text is unreliable.
SECTION_TITLES = {
    "1": "Introduction",
    "2": "What Automobiles Are Covered?",
    "3": "Liability Coverage",
    "4": "Accident Benefits Coverage",
    "5": "Uninsured Automobile Coverage",
    "6": "Direct Compensation - Property Damage Coverage",
    "7": "Loss or Damage Coverages",
    "8": "Statutory Conditions",
}

SECTION = re.compile(r"^Section (\d)$")
NUMBERED_CLAUSE = re.compile(r"^(\d\.\d+(?:\.\d+)?) (?=[A-Z])")
LETTERED_OPTION = re.compile(r"^([A-D])\. (?=[A-Z])")
STATUTORY_CONDITION = re.compile(r"^(\d{1,2}(?:\.\d)?)\.? (?=[A-Z(])")
PAGE_FURNITURE = re.compile(
    r"^(OAP1\S* \(\d{4}\) Page \d+|© King.s Printer for Ontario|[o•]|)$"
)
CROSS_REFERENCE_TABLE = "The Statutory Conditions in Section 8 have been included"


def wording_for(effective_date: date) -> str:
    return NEW_WORDING if effective_date >= NEW_WORDING_START else OLD_WORDING


def read_lines(pdf_path: Path) -> list[str]:
    lines = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            lines += [line.strip() for line in page.extract_text().splitlines()]
    return [line for line in lines if not PAGE_FURNITURE.match(line)]


def find_clause_id(line: str, section: str, current_id: str) -> str | None:
    """Return the ID of the clause this line starts, or None if it starts none."""
    if section == "8":
        match = STATUTORY_CONDITION.match(line)
        previous = float(current_id.removeprefix("SC ") or 0)
        # Numbered lists inside a condition restart at 1, so only count upwards.
        if match and float(match[1]) > previous:
            return f"SC {match[1]}"
        return None

    if match := NUMBERED_CLAUSE.match(line):
        return match[1]
    if match := LETTERED_OPTION.match(line):
        return f"{current_id.split()[0]} {match[1]}"
    return None


def split_clauses(lines: list[str]) -> dict[str, list[str]]:
    """Map each clause ID to its lines. The first line holds the heading."""
    clauses: dict[str, list[str]] = {}
    section = current_id = ""

    for line in lines:
        if line.startswith(CROSS_REFERENCE_TABLE):
            break
        if line in SECTION_TITLES.values():
            continue
        if match := SECTION.match(line):
            # A title can float into its own section, so only act on a change.
            if not current_id.startswith(match[1]):
                section, current_id = match[1], ""
        elif section and (new_id := find_clause_id(line, section, current_id)):
            current_id = new_id
            clauses[current_id] = [line]
        elif current_id:
            clauses[current_id].append(line)
    return clauses


def has_content(lines: list[str]) -> bool:
    """False for a lone heading such as "1.8 Who and What We Won't Cover"."""
    return len(lines) > 1 or lines[0].endswith(".")


def heading_path(clause_id: str, clauses: dict[str, list[str]]) -> str:
    """Join the parent headings, since "7.2.1 General" means little alone."""
    if clause_id.startswith("SC"):
        return SECTION_TITLES["8"]

    number, _, letter = clause_id.partition(" ")
    parts = number.split(".")
    headings = [SECTION_TITLES[parts[0]]]
    if len(parts) == 3:
        headings.append(clauses[".".join(parts[:2])][0])
    if letter:
        headings.append(clauses[number][0])
    return " > ".join(headings)
