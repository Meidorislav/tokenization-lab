from math import log

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from tokenization_lab.main import app

client = TestClient(app)
documents = [
    {"id": "1", "text": "Для получения доступа к сервису подайте заявку"},
    {"id": "2", "text": "Сервис недоступен"},
]
source = {"documents": documents, "query": "доступ"}


def test_openapi_contract():
    spec = client.get("/openapi.json").json()
    assert "Unicode code points" in spec["info"]["description"]
    for path in ["tokenize", "vectorize", "search", "experiments"]:
        route = spec["paths"]["/api/v1/" + path]["post"]
        assert route["requestBody"]["required"]
        assert route["responses"]["422"]["content"]["application/json"]["schema"][
            "$ref"
        ].endswith("/Error")


@pytest.mark.parametrize(
    ("config", "values"),
    [
        ({}, ["git", "ёж"]),
        ({"mode": "characters", "lowercase": False}, list("GitЁж")),
        ({"mode": "ngrams", "min_n": 2, "max_n": 3}, ["gi", "it", "git", "ёж"]),
    ],
)
def test_original_offsets(config, values):
    r = client.post(
        "/api/v1/tokenize", json={"text": "🙂Git Е\u0308ж", "tokenization": config}
    )
    assert r.status_code == 200
    data = r.json()
    assert [t["value"] for t in data["tokens"]] == values
    assert data["tokens"][0]["start"] == 1 and data["tokens"][-1]["end"] == 8
    assert data["statistics"]["total"] == len(values)


@pytest.mark.parametrize(
    "config",
    [
        {"min_n": 1},
        {"min_n": 11},
        {"min_n": True},
        {"min_n": 3.0},
        {"min_n": 5, "max_n": 4},
        {},
    ],
)
def test_invalid_windows(config):
    r = client.post(
        "/api/v1/tokenize",
        json={"text": "private-text", "tokenization": {"mode": "ngrams", **config}},
    )
    assert r.status_code == 422 and r.json()["code"] == "invalid_request"
    assert "private-text" not in r.text


def test_limits_and_duplicate_ids():
    assert (
        client.post("/api/v1/tokenize", json={"text": "a" * 10001}).status_code == 422
    )
    for docs, code in [
        ([documents[0]] * 2, "duplicate_document"),
        ([{"id": "x", "text": "!?"}], "document_without_tokens"),
        ([{"id": str(i), "text": "a" * 10000} for i in range(6)], "sandbox_too_large"),
    ]:
        r = client.post("/api/v1/search", json={"source": {"documents": docs}})
        assert r.status_code == 422 and r.json()["code"] == code


def test_vector_page_and_coordinate():
    payload = {
        "source": {
            "documents": [
                {"id": "a", "text": "Git Git Linux"},
                {"id": "b", "text": "Linux"},
            ],
            "query": "Git git unknown",
        },
        "row_offset": 1,
        "column_offset": 1,
        "column_limit": 1,
        "cell": {"document_id": "a", "token": "git"},
    }
    r = client.post("/api/v1/vectorize", json=payload).json()
    assert r["terms"] == ["linux"] and r["document_ids"] == ["b"]
    assert r["values"] == [[1.0]] and r["query"] == [0]
    assert r["cell"]["weight"] == pytest.approx(2 * (1 + log(3 / 2)))
    assert r["cell"]["df"] == 1 and r["cell"]["column"] == 0
    assert r["coverage"] == 2 / 3 and r["skipped"][0]["value"] == "unknown"
    payload.update(weighting="bow", cell={"token": "git"})
    assert client.post("/api/v1/vectorize", json=payload).json()["cell"]["weight"] == 2
    payload["cell"] = {"token": "bad"}
    assert client.post("/api/v1/vectorize", json=payload).status_code == 404


def test_spec_search():
    payload = {"source": source, "weighting": "bow"}
    assert (
        client.post("/api/v1/search", json=payload).json()["result"]["reason"]
        == "unknown_tokens"
    )
    payload.update(tokenization={"mode": "ngrams", "min_n": 3}, similarity="dot")
    result = client.post("/api/v1/search", json=payload).json()["result"]
    assert [(h["document_id"], h["score"], h["tied"]) for h in result["hits"]] == [
        ("1", 4, True),
        ("2", 4, True),
    ]
    payload.update(similarity="cosine", explain_ids=["2"])
    a, b = client.post("/api/v1/search", json=payload).json()["result"]["hits"]
    assert a["document_id"] == "2" and a["score"] > b["score"]
    assert sum(t["contribution"] for t in a["explanation"]["terms"]) == pytest.approx(
        a["score"]
    )
    assert b["explanation"] is None


def test_labels_never_change_scores():
    body = {
        "source": {
            **source,
            "query": "сервис",
            "judgments": [{"document_id": "2", "relevance": 0}],
        }
    }
    before = client.post("/api/v1/search", json=body).json()
    body["source"]["judgments"][0]["relevance"] = 1
    after = client.post("/api/v1/search", json=body).json()
    assert (
        before["result"] == after["result"]
        and before["judgments"] != after["judgments"]
    )


def test_sandbox_cannot_be_queued():
    assert client.post("/api/v1/experiments", json=source).status_code == 422


@pytest.mark.parametrize(
    ("path", "model"),
    [
        ("tokenize", "TokenRequest"),
        ("vectorize", "MatrixRequest"),
        ("search", "SearchRequest"),
    ],
)
def test_openapi_examples(path, model):
    example = client.get("/openapi.json").json()["components"]["schemas"][model][
        "examples"
    ][0]
    assert client.post("/api/v1/" + path, json=example).status_code == 200


@pytest.mark.parametrize(
    "params", [{"offset": 2**63}, {"dataset_id": "a\x00"}, {"version": "bad\x00"}]
)
def test_bad_filters_are_not_database_failures(params):
    response = client.get("/api/v1/experiments", params=params)
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


def test_invalid_body_encoding_has_stable_code():
    response = client.post(
        "/api/v1/tokenize",
        content=b"\xff",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert response.json() == {"code": "invalid_request", "fields": []}


@pytest.mark.parametrize("selected", [[], ["2"], ["1", "2"]])
@pytest.mark.parametrize("similarity", ["dot", "cosine"])
def test_only_selected_explanations_are_built(selected, similarity):
    from unittest.mock import patch

    from tokenization_lab.core.search import Contribution

    payload = {
        "source": source,
        "tokenization": {"mode": "ngrams", "min_n": 3},
        "similarity": similarity,
    }
    path = "/api/v1/search"
    expected = client.post(path, json=payload).json()["result"]
    terms = 0
    for hit in expected["hits"]:
        if hit["document_id"] in selected:
            terms += len(hit["explanation"]["terms"])
        else:
            hit["explanation"] = None
    with patch(
        "tokenization_lab.core.search.Contribution", wraps=Contribution
    ) as create:
        actual = client.post(path, json={**payload, "explain_ids": selected}).json()[
            "result"
        ]
    assert actual == expected
    assert create.call_count == terms


@pytest.mark.parametrize(
    ("exception", "status", "code"),
    [
        (OperationalError, 503, "database_unavailable"),
        (ProgrammingError, 500, "internal_error"),
    ],
)
def test_database_errors_have_distinct_codes(monkeypatch, exception, status, code):
    def fail(*args, **kwargs):
        raise exception(None, None, Exception("private database details"))

    monkeypatch.setattr(Session, "scalars", fail)
    response = client.get("/api/v1/experiments")
    assert response.status_code == status
    assert response.json() == {"code": code, "fields": []}
