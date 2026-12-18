"""Unicode normalization with offsets into the original Python string."""

from collections import defaultdict, deque
from dataclasses import dataclass
from unicodedata import combining, normalize

type Span = tuple[int, int]


@dataclass(frozen=True, slots=True)
class NormalizedText:
    """Each code point in text has a half-open source span at the same index."""

    text: str
    spans: tuple[Span, ...]


_STRESS_MARKS = "\u0301\u0341"


def _remove_stress(source: str) -> NormalizedText:
    """Attach removed stress marks to their Russian base letter before NFC."""
    if not any(mark in source for mark in _STRESS_MARKS):
        return NormalizedText(source, tuple((i, i + 1) for i in range(len(source))))

    chars = []
    spans: list[Span] = []
    base: int | None = None
    for index, char in enumerate(source):
        if not combining(char):
            base = len(spans) if "А" <= char <= "я" or char in "Ёё" else None
        if base is not None and char in _STRESS_MARKS:
            # Intervening marks keep their own spans inside the letter's span.
            spans[base] = (spans[base][0], index + 1)
            continue
        chars.append(char)
        spans.append((index, index + 1))
    return NormalizedText("".join(chars), tuple(spans))


def _nfc_spans(source: NormalizedText, nfc: str) -> tuple[Span, ...]:
    if source.text == nfc:
        return source.spans

    # Canonical ordering can move different marks past each other, but equal
    # components keep their relative order. Match their occurrences in FIFO order.
    origins: defaultdict[str, deque[Span]] = defaultdict(deque)
    for char, span in zip(source.text, source.spans, strict=True):
        for part in normalize("NFD", char):
            origins[part].append(span)

    spans = []
    for char in nfc:
        parts = [origins[part].popleft() for part in normalize("NFD", char)]
        spans.append((min(start for start, _ in parts), max(end for _, end in parts)))
    return tuple(spans)


def normalize_text(source: str, *, lowercase: bool = True) -> NormalizedText:
    """Remove Russian stress, apply NFC, then optionally lowercase in context."""
    clean = _remove_stress(source)
    nfc = normalize("NFC", clean.text)
    spans = _nfc_spans(clean, nfc)
    text = nfc.lower() if lowercase else nfc
    if len(text) != len(nfc):
        # A lowercase expansion such as İ -> i + combining dot shares one span.
        spans = tuple(
            span for char, span in zip(nfc, spans, strict=True) for _ in char.lower()
        )
    return NormalizedText(text, spans)
