from functools import partial
from math import log

import pytest
from numpy.testing import assert_allclose, assert_array_equal
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import CountVectorizer, TfidfTransformer

from tokenization_lab.core.tokenization import (
    Token,
    tokenize_characters,
    tokenize_ngrams,
    tokenize_words,
)
from tokenization_lab.core.vectorization import Tokenizer, build_index


def test_spec_policy_passages() -> None:
    index = build_index(
        {
            "c": "Получение доступа",
            "a": "Оформление заявки",
            "b": "Получение заявки",
        }
    )
    assert index.document_ids == ("c", "a", "b")
    assert index.vocabulary == {
        "доступа": 0,
        "заявки": 1,
        "оформление": 2,
        "получение": 3,
    }
    assert_array_equal(index.bow.toarray(), [[1, 0, 0, 1], [0, 1, 1, 0], [0, 1, 0, 1]])
    assert_array_equal(index.df, [1, 2, 1, 2])
    rare, common = 1 + log(4 / 2), 1 + log(4 / 3)
    assert_allclose(index.idf, [rare, common, rare, common])
    query = index.transform_query("Получение доступа")
    assert query.coverage == 1
    assert_array_equal(query.bow.toarray(), [[1, 0, 0, 1]])
    assert_allclose(query.tfidf.toarray(), [[rare, 0, 0, common]])


def test_raw_counts_and_document_frequencies_are_distinct() -> None:
    index = build_index({"a": "Git git git Linux", "b": "linux"})
    assert_array_equal(index.df, [1, 2])
    assert_array_equal(index.bow.toarray(), [[3, 1], [0, 1]])
    assert_allclose(index.tfidf.toarray(), [[3 * (1 + log(3 / 2)), 1], [0, 1]])
    assert index.bow.nnz == index.tfidf.nnz == 3


def test_query_coverage_counts_occurrences_and_preserves_skipped_spans() -> None:
    index = build_index({"a": "git"})
    query = index.transform_query("Git Ёж git git Ёж")
    assert query.coverage == 3 / 5
    assert query.skipped == (Token("ёж", 4, 6), Token("ёж", 15, 17))
    assert_array_equal(query.bow.toarray(), [[3]])
    assert_array_equal(query.tfidf.toarray(), [[3.0]])
    assert index.transform_query("ёж").coverage == 0
    assert index.vocabulary == {"git": 0}
    assert_array_equal(index.df, [1])
    assert_array_equal(index.idf, [1.0])
    assert_array_equal(index.bow.toarray(), [[1]])
    assert_array_equal(index.tfidf.toarray(), [[1.0]])


@pytest.mark.parametrize(("text", "coverage"), [("", None), ("!?", None), ("x x", 0.0)])
def test_zero_query_vectors_keep_the_vocabulary_width(
    text: str, coverage: float | None
) -> None:
    query = build_index({"a": "Git Linux"}).transform_query(text)
    assert query.coverage == coverage
    assert query.bow.shape == query.tfidf.shape == (1, 2)
    assert query.bow.nnz == query.tfidf.nnz == 0


def test_invalid_corpus() -> None:
    with pytest.raises(ValueError, match="At least one document"):
        build_index({})
    with pytest.raises(ValueError, match="doc-2"):
        build_index({"doc-1": "text", "doc-2": " 🤔! "})


def test_unicode_order_and_case_sensitive_query() -> None:
    index = build_index(
        {"a": "ё е Git _ 2 Z я"}, partial(tokenize_words, lowercase=False)
    )
    assert list(index.vocabulary) == ["2", "Git", "Z", "_", "е", "я", "ё"]
    assert index.transform_query("git Git").coverage == 0.5


def test_spec_access_query() -> None:
    docs = {
        "1": "Для получения доступа к сервису подайте заявку",
        "2": "Сервис недоступен",
    }
    words = build_index(docs).transform_query("доступ")
    assert words.coverage == 0
    assert words.bow.nnz == 0
    index = build_index(docs, partial(tokenize_ngrams, min_n=3))
    query = index.transform_query("доступ")
    assert query.coverage == 1
    assert query.bow.nnz == 4
    assert_array_equal(index.df[query.bow.indices], [2, 2, 2, 2])


@pytest.mark.parametrize(
    "tokenizer",
    [
        tokenize_words,
        tokenize_characters,
        *(partial(tokenize_ngrams, min_n=n) for n in range(2, 6)),
        partial(tokenize_ngrams, min_n=3, max_n=6),
    ],
    ids=["words", "characters", "2", "3", "4", "5", "3-6"],
)
def test_baseline_weights_match_sklearn(tokenizer: Tokenizer) -> None:
    docs = {
        "1": "Git git_config и Git",
        "2": "И Linux — ёж",
        "3": "Ка́рибы git_config аааа",
    }
    text = "Git git Е\u0308ж аааа неизвестно"
    index = build_index(docs, tokenizer)
    query = index.transform_query(text)

    def analyze(source: str) -> list[str]:
        return [t.value for t in tokenizer(source)]

    counts = CountVectorizer(analyzer=analyze)
    expected_bow = counts.fit_transform(list(docs.values()))
    expected_query = counts.transform([text])
    weights = TfidfTransformer(norm=None, smooth_idf=True, sublinear_tf=False)
    expected_tfidf = weights.fit_transform(expected_bow)
    assert list(index.vocabulary) == counts.get_feature_names_out().tolist()
    assert_allclose(index.idf, weights.idf_, rtol=0, atol=1e-12)
    for actual, expected in [
        (index.bow, expected_bow),
        (index.tfidf, expected_tfidf),
        (query.bow, expected_query),
        (query.tfidf, weights.transform(expected_query)),
    ]:
        assert isinstance(actual, csr_matrix)
        assert actual.has_canonical_format
        assert_allclose(actual.toarray(), expected.toarray(), rtol=0, atol=1e-12)
