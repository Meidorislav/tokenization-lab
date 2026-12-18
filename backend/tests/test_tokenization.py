import pytest

from tokenization_lab.core.tokenization import (
    Token,
    tokenize_characters,
    tokenize_ngrams,
    tokenize_words,
)


def values(tokens: list[Token]) -> list[str]:
    return [token.value for token in tokens]


def test_spec_examples() -> None:
    assert values(tokenize_words("Как настроить Git и git_config в Linux?")) == [
        "как",
        "настроить",
        "git",
        "и",
        "git_config",
        "в",
        "linux",
    ]
    assert values(tokenize_ngrams("Linux", 3)) == ["lin", "inu", "nux"]
    assert values(tokenize_words("доступа")) == ["доступа"]
    assert values(tokenize_characters("доступа")) == list("доступа")
    assert values(tokenize_ngrams("доступа", 3, 6)) == [
        "дос",
        "ост",
        "сту",
        "туп",
        "упа",
        "дост",
        "осту",
        "ступ",
        "тупа",
        "досту",
        "оступ",
        "ступа",
        "доступ",
        "оступа",
    ]


@pytest.mark.parametrize("lowercase", [False, True])
def test_mixed_scripts_and_positions(lowercase: bool) -> None:
    source = "Я: Git, Linux — git_config Gitрепозиторий!"
    runs = [
        (0, "Я"),
        (3, "Git"),
        (8, "Linux"),
        (16, "git_config"),
        (27, "Gitрепозиторий"),
    ]
    if lowercase:
        runs = [(start, word.lower()) for start, word in runs]
    assert tokenize_words(source, lowercase=lowercase) == [
        Token(word, start, start + len(word)) for start, word in runs
    ]
    assert tokenize_characters(source, lowercase=lowercase) == [
        Token(char, start + i, start + i + 1)
        for start, word in runs
        for i, char in enumerate(word)
    ]
    assert tokenize_ngrams(source, 3, lowercase=lowercase) == [
        Token("я" if lowercase else "Я", 0, 1),
        *[
            Token(word[i : i + 3], start + i, start + i + 3)
            for start, word in runs[1:]
            for i in range(len(word) - 2)
        ],
    ]


@pytest.mark.parametrize("source", ["", " \t\n", "!?.,—-…«»🙂"])
def test_no_words(source: str) -> None:
    assert tokenize_words(source) == []
    assert tokenize_characters(source) == []
    assert tokenize_ngrams(source, 2, 10) == []


def test_digits_underscores_and_delimiters() -> None:
    assert values(tokenize_words("Е-Ё_2\n42.0 + _")) == ["е", "ё_2", "42", "0", "_"]
    assert values(tokenize_ngrams("v2_3-42", 2)) == ["v2", "2_", "_3", "42"]


def test_original_offsets_after_normalization() -> None:
    source = "🙂Е\u0308ЖИ İ!Я"
    assert tokenize_words(source) == [
        Token("ёжи", 1, 5),
        Token("i", 6, 7),
        Token("я", 8, 9),
    ]
    assert tokenize_characters(source) == [
        Token("ё", 1, 3),
        Token("ж", 3, 4),
        Token("и", 4, 5),
        Token("i", 6, 7),
        Token("я", 8, 9),
    ]
    tokens = tokenize_ngrams(source, 2)
    assert tokens == [
        Token("ёж", 1, 4),
        Token("жи", 3, 5),
        Token("i", 6, 7),
        Token("я", 8, 9),
    ]
    assert [source[t.start : t.end] for t in tokens] == ["Е\u0308Ж", "ЖИ", "İ", "Я"]


def test_order_duplicates_and_short_words() -> None:
    assert tokenize_ngrams("ааа и и Git", 2, 4) == [
        Token("аа", 0, 2),
        Token("аа", 1, 3),
        Token("ааа", 0, 3),
        Token("и", 4, 5),
        Token("и", 6, 7),
        Token("gi", 8, 10),
        Token("it", 9, 11),
        Token("git", 8, 11),
    ]


def test_inclusive_bounds() -> None:
    source = "0123456789A"
    assert (
        tokenize_ngrams(source, 10)
        == tokenize_ngrams(source, 10, 10)
        == [Token("0123456789", 0, 10), Token("123456789a", 1, 11)]
    )
    assert len(tokenize_ngrams(source, 2, 10)) == 54
    assert values(tokenize_ngrams("Git Linux", 10)) == ["git", "linux"]


@pytest.mark.parametrize(("low", "high"), [(1, 2), (2, 11), (4, 3), (-1, 0), (11, 11)])
def test_invalid_range_even_on_empty_text(low: int, high: int) -> None:
    with pytest.raises(ValueError):
        tokenize_ngrams("", low, high)


@pytest.mark.parametrize(
    ("low", "high"), [(2.0, 3), (2, 3.0), ("2", 4), (True, 3), (2, False)]
)
def test_non_integer_bounds(low: int, high: int) -> None:
    with pytest.raises(TypeError):
        tokenize_ngrams("abc", low, high)


def test_spec_access_query_tokens() -> None:
    query = "доступ"
    assert values(tokenize_ngrams(query, 3)) == ["дос", "ост", "сту", "туп"]
    for document in (
        "Для получения доступа к сервису подайте заявку",
        "Сервис недоступен",
    ):
        assert query not in values(tokenize_words(document))
        assert set(values(tokenize_ngrams(query, 3))) <= set(
            values(tokenize_ngrams(document, 3))
        )


def test_spec_policy_passages() -> None:
    assert values(tokenize_words("Получение доступа")) == ["получение", "доступа"]
    assert values(tokenize_words("Оформление заявки")) == ["оформление", "заявки"]
    assert values(tokenize_words("Получение заявки")) == ["получение", "заявки"]


def test_miracl_stress_in_all_modes() -> None:
    source = "Когда начался Кари\u0301бский кризис?"
    assert tokenize_words(source) == [
        Token("когда", 0, 5),
        Token("начался", 6, 13),
        Token("карибский", 14, 24),
        Token("кризис", 25, 31),
    ]
    assert Token("и", 17, 19) in tokenize_characters(source)
    trigrams = tokenize_ngrams(source, 3)
    assert Token("ари", 15, 19) in trigrams
    assert Token("риб", 16, 20) in trigrams
    assert Token("ибс", 17, 21) in trigrams
    assert values(trigrams) == values(tokenize_ngrams(source.replace("\u0301", ""), 3))


def test_final_stress_is_included_in_source_slice() -> None:
    source = "🙂Е\u0308ж, я\u0301! Git"
    expected = [Token("Ёж", 1, 4), Token("я", 6, 8), Token("Git", 10, 13)]
    assert tokenize_words(source, lowercase=False) == expected
    assert tokenize_ngrams(source, 3, lowercase=False) == expected
    assert [source[t.start : t.end] for t in expected] == ["Е\u0308ж", "я\u0301", "Git"]


def test_stress_after_an_intervening_mark_in_all_modes() -> None:
    source = "ма\u0323\u0301!"
    assert tokenize_words(source) == [Token("ма", 0, 4)]
    assert tokenize_characters(source) == [Token("м", 0, 1), Token("а", 1, 4)]
    assert tokenize_ngrams(source, 2) == [Token("ма", 0, 4)]


def test_stressed_word_preserves_case() -> None:
    assert tokenize_words("Кари\u0301бский", lowercase=False) == [
        Token("Карибский", 0, 10)
    ]


def test_code_point_offsets_after_emoji() -> None:
    source = "🙂Git"
    (token,) = tokenize_words(source)
    assert token == Token("git", 1, 4)
    assert source[token.start : token.end] == "Git"
