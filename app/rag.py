"""Index the policy clauses and search them.
"""

from functools import cache
from pathlib import Path
from threading import Lock

import chromadb
from chromadb.config import Settings

from app.policies import (
    POLICY_DIR,
    has_content,
    heading_path,
    read_lines,
    split_clauses,
)
from app.schemas import Claim, Clause

INDEX_DIR = Path(__file__).parent.parent / ".chroma"
COLLECTION = "oap1"
POLICY_FILES = ["oap1-before-2026-07.pdf", "oap1-from-2026-07.pdf"]

# The embedding model ignores text past 256 tokens, so long clauses are
# embedded in pieces. Search still returns the whole clause.
MAX_PIECE_CHARS = 800

client_lock = Lock()

# A claimant's story rarely sounds like a policy, so we also ask the questions
# the routing rules depend on. The LLM then judges whether each clause applies.
POLICY_QUESTIONS = [
    "Which coverage option pays for losses caused by {claim_type}?",
    "What benefits are available to a person injured in an accident?",
    "What change in how the automobile is used must be reported?",
    "What does direct compensation cover when another driver damages my automobile?",
    "When must I give written notice of loss or damage to my automobile?",
]


def split_pieces(lines: list[str]) -> list[str]:
    """Group lines into pieces that fit the embedding model."""
    pieces = [""]
    for line in lines:
        if len(pieces[-1]) + len(line) > MAX_PIECE_CHARS:
            pieces.append(lines[0])
        pieces[-1] += "\n" + line
    return [piece.strip() for piece in pieces]


@cache
def create_client() -> chromadb.ClientAPI:
    settings = Settings(anonymized_telemetry=False)
    return chromadb.PersistentClient(path=str(INDEX_DIR), settings=settings)


def open_client() -> chromadb.ClientAPI:
    """Share one client. Chroma fails if two threads open the index at once."""
    with client_lock:
        return create_client()


def index_policy(collection: chromadb.Collection, pdf_path: Path) -> int:
    """Add one policy PDF to the index and return its number of clauses."""
    wording = pdf_path.stem.removeprefix("oap1-")
    clauses = split_clauses(read_lines(pdf_path))
    ids, documents, metadatas = [], [], []

    for clause_id, lines in clauses.items():
        if not has_content(lines):
            continue
        context = heading_path(clause_id, clauses)
        text = "\n".join(lines)
        for number, piece in enumerate(split_pieces(lines)):
            ids.append(f"{wording}/{clause_id}/{number}")
            documents.append(f"{context}\n{piece}")
            metadatas.append(
                {
                    "wording": wording,
                    "clause_id": clause_id,
                    "section": context,
                    "text": text,
                }
            )

    collection.add(ids=ids, documents=documents, metadatas=metadatas)
    return len({metadata["clause_id"] for metadata in metadatas})


def build_index() -> dict[str, int]:
    """Rebuild the index from the PDFs. Returns the clause count per wording."""
    missing = [name for name in POLICY_FILES if not (POLICY_DIR / name).exists()]
    if missing:
        raise SystemExit(f"Save these files in {POLICY_DIR} first: {missing}")

    client = open_client()
    if COLLECTION in [collection.name for collection in client.list_collections()]:
        client.delete_collection(COLLECTION)
    collection = client.create_collection(
        COLLECTION, configuration={"hnsw": {"space": "cosine"}}
    )
    return {
        Path(name).stem: index_policy(collection, POLICY_DIR / name)
        for name in POLICY_FILES
    }


def search(queries: list[str], wording: str, per_query: int = 3) -> list[Clause]:
    """Return the best clauses for each query, without repeats.

    The list is empty if that policy wording has not been indexed.
    """
    results = open_client().get_collection(COLLECTION).query(
        query_texts=queries,
        where={"wording": wording},
        n_results=per_query * 5,  # several pieces can come from one clause
    )
    found: dict[str, Clause] = {}
    for metadatas, distances in zip(results["metadatas"], results["distances"]):
        best: dict[str, Clause] = {}
        for metadata, distance in zip(metadatas, distances):
            clause = Clause(**metadata, distance=distance)
            best.setdefault(clause.clause_id, clause)
        for clause in list(best.values())[:per_query]:
            found.setdefault(clause.clause_id, clause)
    return list(found.values())


def search_for_claim(claim: Claim, wording: str) -> list[Clause]:
    questions = [
        question.format(claim_type=claim.claim_type) for question in POLICY_QUESTIONS
    ]
    return search([claim.description, *questions], wording)


if __name__ == "__main__":
    print(build_index())
