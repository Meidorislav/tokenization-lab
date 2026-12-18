"""Word boundaries and source offsets shared by all tokenizers."""

from collections.abc import Iterator
from dataclasses import dataclass

from ..normalization import Span, normalize_text


@dataclass(frozen=True, slots=True)
class Token:
    """A normalized occurrence with zero-based source offsets [start, end)."""

    value: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class Word:
    text: str
    spans: tuple[Span, ...]

    def token(self, start: int, end: int) -> Token:
        """Map a nonempty window within this word back to the source."""
        return Token(self.text[start:end], self.spans[start][0], self.spans[end - 1][1])


def iter_words(source: str, lowercase: bool) -> Iterator[Word]:
    normalized = normalize_text(source, lowercase=lowercase)
    text = normalized.text
    start = 0
    for i, char in enumerate(text):
        if char.isalpha() or char.isdigit() or char == "_":
            continue
        if start < i:
            yield Word(text[start:i], normalized.spans[start:i])
        start = i + 1
    if start < len(text):
        yield Word(text[start:], normalized.spans[start:])
