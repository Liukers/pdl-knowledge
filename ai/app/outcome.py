from collections.abc import Sequence
from dataclasses import dataclass

from app.retrieval import Candidate


@dataclass(frozen=True)
class Threshold:
    model: str
    dimensions: int
    generation: str
    value: float


def outcome_for(
    candidates: Sequence[Candidate], threshold: Threshold, context_sufficient: bool = True
) -> str:
    if not candidates or not context_sufficient:
        return "no_evidence"
    return "answered" if candidates[0].similarity >= threshold.value else "no_evidence"
