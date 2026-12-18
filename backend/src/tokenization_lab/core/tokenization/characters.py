from ._shared import Token, iter_words


def tokenize_characters(source: str, *, lowercase: bool = True) -> list[Token]:
    """Emit one token per normalized code point within a word."""
    return [
        word.token(i, i + 1)
        for word in iter_words(source, lowercase)
        for i in range(len(word.text))
    ]
