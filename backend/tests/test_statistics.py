from tokenization_lab.core.statistics import TokenStatistics, token_statistics
from tokenization_lab.core.tokenization import (
    tokenize_characters,
    tokenize_ngrams,
    tokenize_words,
)


def test_empty() -> None:
    assert token_statistics([]) == TokenStatistics(0, 0, {}, 0.0)


def test_mean_counts_normalized_occurrences() -> None:
    tokens = tokenize_words("Е\u0308 ё Git")
    assert token_statistics(tokens) == TokenStatistics(3, 2, {"ё": 2, "git": 1}, 5 / 3)


def test_character_frequencies() -> None:
    assert token_statistics(tokenize_characters("А-а_")) == TokenStatistics(
        3, 2, {"а": 2, "_": 1}, 1.0
    )


def test_overlapping_windows() -> None:
    assert token_statistics(tokenize_ngrams("ааа", 2, 3)) == TokenStatistics(
        3, 2, {"аа": 2, "ааа": 1}, 7 / 3
    )


def test_stressed_and_unstressed_forms_share_a_frequency() -> None:
    tokens = tokenize_words("за\u0301мок замо\u0301к замок")
    assert token_statistics(tokens) == TokenStatistics(3, 1, {"замок": 3}, 5.0)
