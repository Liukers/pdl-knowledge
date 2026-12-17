import re
from collections.abc import Sequence

from app.retrieval import Candidate

REFERENCE = re.compile(r"\[(\d+)\]")
TRAILING_REFERENCE = re.compile(r"\[\d*$")


class CitationStreamFilter:
    def __init__(self, candidate_count: int) -> None:
        self.candidate_count = candidate_count
        self.buffer = ""

    def remove_invalid(self, content: str) -> str:
        return REFERENCE.sub(
            lambda match: ""
            if int(match.group(1)) < 1 or int(match.group(1)) > self.candidate_count
            else match.group(0),
            content,
        )

    def push(self, token: str) -> str:
        self.buffer = self.remove_invalid(self.buffer + token)
        trailing = TRAILING_REFERENCE.search(self.buffer)
        if not trailing:
            output, self.buffer = self.buffer, ""
            return output
        output = self.buffer[: trailing.start()]
        self.buffer = self.buffer[trailing.start() :]
        return output

    def flush(self) -> str:
        output, self.buffer = self.remove_invalid(self.buffer), ""
        return output


def validate_citations(content: str, candidates: Sequence[Candidate]):
    valid = []
    invalid = []
    seen = set()
    for match in REFERENCE.finditer(content):
        ordinal = int(match.group(1))
        if ordinal < 1 or ordinal > len(candidates):
            invalid.append(ordinal)
            continue
        if ordinal not in seen:
            candidate = candidates[ordinal - 1]
            valid.append(
                {
                    "ordinal": ordinal,
                    "chunk_id": str(candidate.chunk.id),
                    "snippet": candidate.chunk.content[:500],
                }
            )
            seen.add(ordinal)
    corrected = content
    if invalid:
        corrected = REFERENCE.sub(
            lambda match: "" if int(match.group(1)) in invalid else match.group(0), content
        )
    return corrected, valid, invalid
