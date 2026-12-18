from ._shared import Token, iter_words


def tokenize_words(source: str, *, lowercase: bool = True) -> list[Token]:
    """Keep each run of letters, digits and underscores intact."""
    return [word.token(0, len(word.text)) for word in iter_words(source, lowercase)]
