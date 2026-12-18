from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from .tokenization import Token


@dataclass(frozen=True, slots=True)
class TokenStatistics:
    total: int
    unique: int
    frequencies: dict[str, int]
    mean_length: float


def token_statistics(tokens: Iterable[Token]) -> TokenStatistics:
    """Average normalized lengths over occurrences, returning 0.0 for empty input."""
    frequencies = Counter(token.value for token in tokens)
    total = frequencies.total()
    length = sum(len(value) * count for value, count in frequencies.items())
    return TokenStatistics(
        total, len(frequencies), dict(frequencies), length / total if total else 0.0
    )
