from functools import partial
from math import sqrt

import pytest
from sklearn.metrics.pairwise import cosine_similarity, linear_kernel

from tokenization_lab.core.search import Similarity, Weighting, search
from tokenization_lab.core.tokenization import (
    Token,
    tokenize_characters,
    tokenize_ngrams,
    tokenize_words,
)
from tokenization_lab.core.vectorization import Tokenizer, build_index


def test_spec_policy_passages() -> None:
    docs = {"1": "Получение доступа", "2": "Оформление заявки", "3": "Получение заявки"}
    index = build_index(docs)
    for similarity, expected in [("dot", [2, 0, 1]), ("cosine", [1, 0, 0.5])]:
        result = search(
            index, "Получение доступа", weighting="bow", similarity=similarity
        )
        assert [(h.rank, h.document_id) for h in result.hits] == [(1, "1"), (2, "3")]
        scores = {h.document_id: h.score for h in result.hits}
        assert [scores.get(doc_id, 0) for doc_id in docs] == expected


def test_spec_access_tie_and_cosine_ranking() -> None:
    docs = {
        "2": "Сервис недоступен",
        "1": "Для получения доступа к сервису подайте заявку",
    }
    words = search(build_index(docs), "доступ")
    assert words.reason == "unknown_tokens"
    assert words.hits == ()
    index = build_index(docs, partial(tokenize_ngrams, min_n=3))
    dot = search(index, "доступ", weighting="bow", similarity="dot")
    assert dot.coverage == 1
    assert [(h.document_id, h.score, h.tied) for h in dot.hits] == [
        ("1", 4, True),
        ("2", 4, True),
    ]
    cosine = search(index, "доступ", weighting="bow", similarity="cosine")
    assert [h.document_id for h in cosine.hits] == ["2", "1"]
    assert [h.score for h in cosine.hits] == pytest.approx([2 / sqrt(12), 2 / sqrt(28)])
    assert not any(h.tied for h in cosine.hits)
    detail = cosine.hits[0].explanation
    assert detail is not None
    assert detail.query_norm == 2
    assert detail.document_norm == pytest.approx(sqrt(12))
    assert [t.token for t in detail.terms] == ["дос", "ост", "сту", "туп"]


def test_ties_use_string_ids_and_mark_all_members() -> None:
    index = build_index({"2": "a", "z": "a a", "10": "a", "1": "a", "b": "b"})
    result = search(index, "a", weighting="bow", similarity="dot")
    assert [(h.document_id, h.tied) for h in result.hits] == [
        ("z", False),
        ("1", True),
        ("10", True),
        ("2", True),
    ]


def test_candidates_keep_global_idf_and_query_coverage() -> None:
    index = build_index({"a": "Git Git Linux", "b": "Git", "c": "Linux"})
    text = "Git Linux X Git"
    full = search(index, text)
    subset = search(index, text, candidate_ids=["b", "b"])
    assert subset.coverage == 0.75
    assert subset.skipped == (Token("x", 10, 11),)
    (hit,) = subset.hits
    assert hit.rank == 1 and hit.document_id == "b"
    original = next(h for h in full.hits if h.document_id == "b")
    assert hit.score == original.score
    assert hit.explanation == original.explanation
    assert hit.explanation is not None
    (term,) = hit.explanation.terms
    assert term.token == "git"
    assert term.query_weight == 2 * index.idf[0]
    assert term.document_weight == index.idf[0]


@pytest.mark.parametrize(
    ("text", "ids", "coverage", "reason"),
    [
        ("?!", None, None, "no_tokens"),
        ("x x", None, 0.0, "unknown_tokens"),
        ("git", [], 1.0, "no_candidates"),
        ("git", ["b"], 1.0, "no_matches"),
    ],
)
def test_empty_results(
    text: str, ids: list[str] | None, coverage: float | None, reason: str
) -> None:
    result = search(build_index({"a": "git", "b": "linux"}), text, candidate_ids=ids)
    assert result.hits == ()
    assert result.coverage == coverage
    assert result.reason == reason
    if reason == "unknown_tokens":
        assert result.skipped == (Token("x", 0, 1), Token("x", 2, 3))


def test_invalid_settings_and_candidates() -> None:
    index = build_index({"a": "git"})
    with pytest.raises(ValueError, match="absent"):
        search(index, "git", candidate_ids=["a", "absent"])
    with pytest.raises(TypeError):
        search(index, "git", candidate_ids="a")
    with pytest.raises(ValueError, match="weighting"):
        search(index, "git", weighting="binary")
    with pytest.raises(ValueError, match="similarity"):
        search(index, "git", similarity="distance")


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
@pytest.mark.parametrize("weighting", ["bow", "tfidf"])
@pytest.mark.parametrize("similarity", ["dot", "cosine"])
def test_scores_and_contributions(
    tokenizer: Tokenizer, weighting: Weighting, similarity: Similarity
) -> None:
    index = build_index(
        {
            "a": "Git git_config и Git",
            "b": "И Linux — ёж",
            "c": "Ка́рибы git_config аааа",
            "d": "123",
        },
        tokenizer,
    )
    text = "Git git Е\u0308ж аааа неизвестно"
    result = search(index, text, weighting=weighting, similarity=similarity)
    batch = search(
        index, text, weighting=weighting, similarity=similarity, explain=False
    )
    assert result.reason is None
    assert [(h.document_id, h.score, h.tied) for h in result.hits] == [
        (h.document_id, h.score, h.tied) for h in batch.hits
    ]
    assert all(h.explanation is None for h in batch.hits)
    query = index.transform_query(text)
    docs, vector = (
        (index.bow, query.bow) if weighting == "bow" else (index.tfidf, query.tfidf)
    )
    reference = linear_kernel if similarity == "dot" else cosine_similarity
    expected = dict(zip(index.document_ids, reference(vector, docs)[0], strict=True))
    assert {h.document_id for h in result.hits} == {
        k for k, v in expected.items() if v > 0
    }
    assert [h.score for h in result.hits] == pytest.approx(
        sorted((v for v in expected.values() if v > 0), reverse=True), rel=0, abs=1e-9
    )
    for hit in result.hits:
        assert hit.score == pytest.approx(expected[hit.document_id], rel=0, abs=1e-9)
        detail = hit.explanation
        assert detail is not None
        row = index.document_ids.index(hit.document_id)
        for t in detail.terms:
            col = index.vocabulary[t.token]
            assert t.query_weight == vector[0, col]
            assert t.document_weight == docs[row, col]
            assert t.product == t.query_weight * t.document_weight
            divisor = (
                detail.query_norm * detail.document_norm
                if similarity == "cosine"
                else 1
            )
            assert t.contribution == pytest.approx(t.product / divisor, rel=0, abs=1e-9)
        assert sum(t.product for t in detail.terms) == pytest.approx(
            detail.dot_product, rel=0, abs=1e-9
        )
        assert sum(t.contribution for t in detail.terms) == pytest.approx(
            hit.score, rel=0, abs=1e-9
        )


def test_identical_tfidf_vectors_have_unit_cosine() -> None:
    text = "0 1 2 3 4 5"
    index = build_index({"a": text, "b": "1"})
    assert search(index, text).hits[0].score == 1.0


def test_close_scores_are_not_rounded_into_a_tie() -> None:
    index = build_index({"a": "x " * 1000 + "y", "z": "x"})
    first, second = search(index, "x", weighting="bow").hits
    assert first.document_id == "z"
    assert first.score > second.score
    assert round(first.score, 6) == round(second.score, 6)
    assert not first.tied and not second.tied


@pytest.mark.parametrize(("similarity", "copies"), [("dot", 3), ("cosine", 2)])
def test_permuted_tfidf_counts_preserve_ties(
    similarity: Similarity, copies: int
) -> None:
    # Each query term has the same IDF. Only the order of the summands changes.
    index = build_index(
        {
            "2": "a " * copies + "b c",
            "0": "a b " + "c " * copies,
            "1": "a " + "b " * copies + "c",
            "other": "z",
        }
    )
    for explain in (True, False):
        result = search(
            index, "a b c", weighting="tfidf", similarity=similarity, explain=explain
        )
        assert len({hit.score for hit in result.hits}) == 1
        assert [(hit.document_id, hit.rank, hit.tied) for hit in result.hits] == [
            ("0", 1, True),
            ("1", 2, True),
            ("2", 3, True),
        ]


def test_ties_only_count_selected_candidates() -> None:
    index = build_index({"a": "x", "b": "x", "c": "x x"})
    full = search(index, "x", similarity="dot")
    assert [hit.tied for hit in full.hits] == [False, True, True]
    subset = search(index, "x", similarity="dot", candidate_ids=["c", "b"])
    assert [(hit.document_id, hit.tied) for hit in subset.hits] == [
        ("c", False),
        ("b", False),
    ]
