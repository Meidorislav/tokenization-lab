from ._shared import Token, iter_words


def tokenize_ngrams(
    source: str, min_n: int, max_n: int | None = None, *, lowercase: bool = True
) -> list[Token]:
    """Emit windows by word, length and start. Omit max_n for a fixed length."""
    if max_n is None:
        max_n = min_n
    if type(min_n) is not int or type(max_n) is not int:
        raise TypeError("Window lengths must be integers")
    if not 2 <= min_n <= max_n <= 10:
        raise ValueError("Expected 2 <= min_n <= max_n <= 10")

    tokens = []
    for word in iter_words(source, lowercase):
        length = len(word.text)
        if length < min_n:
            tokens.append(word.token(0, length))
            continue
        for n in range(min_n, min(length, max_n) + 1):
            for start in range(length - n + 1):
                tokens.append(word.token(start, start + n))
    return tokens
