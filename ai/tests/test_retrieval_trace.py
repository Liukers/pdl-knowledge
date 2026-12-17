import uuid
from types import SimpleNamespace

from app.retrieval import Candidate, select_candidates


def candidate(similarity: float, document: uuid.UUID, heading: str) -> Candidate:
    chunk = SimpleNamespace(id=uuid.uuid4(), heading_path=["手册", heading])
    return Candidate(chunk=chunk, document_id=document, distance=1.0 - similarity)


def test_trace_preserves_candidates_and_matches_top_k_selection() -> None:
    document = uuid.uuid4()
    first = candidate(0.9, document, "休假")
    duplicate = candidate(0.8, document, "休假")
    below_threshold = candidate(0.4, document, "报销")
    other = candidate(0.7, uuid.uuid4(), "差旅")

    trace = select_candidates([first, duplicate, other, below_threshold], 0.5, 1)

    assert trace.candidates == [first, duplicate, other, below_threshold]
    assert trace.selected == [first]
    assert trace.duplicate_chunk_ids == frozenset({duplicate.chunk.id})
    assert below_threshold.chunk.id not in trace.duplicate_chunk_ids


def test_trace_deduplicates_before_filling_available_context_slots() -> None:
    document = uuid.uuid4()
    candidates = [
        candidate(0.9, document, "休假"),
        candidate(0.8, document, "休假"),
        candidate(0.7, document, "报销"),
    ]

    trace = select_candidates(candidates, 0.5, 2)

    assert trace.selected == [candidates[0], candidates[2]]
