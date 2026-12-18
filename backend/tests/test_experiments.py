from statistics import mean

import pytest
from pydantic import ValidationError

from tokenization_lab.datasets import Corpus, Document, Judgment, Query
from tokenization_lab.experiments import Settings, baseline, evaluate, quality
from tokenization_lab.import_miracl import read_queries


def test_plan_metrics():
    labels = {str(i): int(i in {2, 6}) for i in range(1, 7)}
    first = quality(list(labels), labels)
    second = quality([], {"x": 1})
    assert first == (0.5, 0.5)
    assert second == (0, 0)
    assert [mean(values) for values in zip(first, second, strict=True)] == [0.25, 0.25]


def test_no_vector_queries_stay_in_sample():
    doc = Document(id="d", text="Git")
    corpus = Corpus(
        documents=[doc],
        queries=[
            Query(
                id=str(i), text=text, judgments=[Judgment(document_id="d", relevance=1)]
            )
            for i, text in enumerate(["Git", "?!", "unknown"])
        ],
    )
    metrics, rows = evaluate(corpus, Settings())
    assert [r.coverage for r in rows] == [1, None, 0]
    assert metrics.mean_coverage == 0.5 and metrics.missing_coverage == 1
    assert (
        metrics.mrr == metrics.recall_at_5 == 1 / 3
        and metrics.no_vector_fraction == 2 / 3
    )
    assert len(baseline()) == 7


@pytest.mark.parametrize(
    "kind", ["missing", "duplicate_doc", "duplicate_query", "conflict", "empty"]
)
def test_invalid_corpus(kind):
    docs = [{"id": "d", "text": " " if kind == "empty" else "x"}]
    labels = [{"document_id": "z" if kind == "missing" else "d", "relevance": 1}]
    if kind == "conflict":
        labels.append({"document_id": "d", "relevance": 0})
    queries = [{"id": "q", "text": "x", "judgments": labels}]
    with pytest.raises(ValidationError):
        Corpus.model_validate(
            {
                "documents": docs * (2 if kind == "duplicate_doc" else 1),
                "queries": queries * (2 if kind == "duplicate_query" else 1),
            }
        )


def test_select_queries_in_numeric_order(tmp_path):
    (tmp_path / "topics.miracl-v1.0-ru-dev.tsv").write_text("10\ta\n2\tb\n1\tc\n")
    (tmp_path / "qrels.miracl-v1.0-ru-dev.tsv").write_text(
        "10\tQ0\td\t1\n10\tQ0\te\t0\n2\tQ0\td\t0\n2\tQ0\te\t1\n1\tQ0\td\t1\n"
    )
    assert [q.id for q in read_queries(tmp_path, 1)] == ["2"]


def test_missing_judgments_identify_query(tmp_path):
    (tmp_path / "topics.miracl-v1.0-ru-dev.tsv").write_text("121\tGit\n")
    (tmp_path / "qrels.miracl-v1.0-ru-dev.tsv").write_text("")
    with pytest.raises(ValueError, match="query 121"):
        read_queries(tmp_path, 1)
