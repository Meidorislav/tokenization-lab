"""Integration tests use a unique schema in an opt-in PostgreSQL database."""

import csv
import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from tokenization_lab import worker
from tokenization_lab.datasets import (
    Corpus,
    Document,
    Judgment,
    Query,
    load_corpus,
    root,
)
from tokenization_lab.db import Base, Dataset, session
from tokenization_lab.import_miracl import publish
from tokenization_lab.main import app

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to test PostgreSQL",
)


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("TOKENIZATION_LAB_DATA", str(tmp_path))
    url = os.environ["TEST_DATABASE_URL"]
    schema = "test_" + uuid4().hex
    bind = create_engine(
        url, poolclass=NullPool, connect_args={"options": f"-csearch_path={schema}"}
    )
    with bind.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
        Base.metadata.create_all(conn)

    def isolated():
        with Session(bind, expire_on_commit=False) as db:
            yield db

    app.dependency_overrides[session] = isolated
    try:
        with TestClient(app) as client:
            yield client, bind
    finally:
        app.dependency_overrides.pop(session)
        with bind.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        bind.dispose()


@pytest.fixture
def ref(database):
    _, bind = database
    corpus = Corpus(
        documents=[
            Document(id=k, text=v)
            for k, v in {"a": "Git Git", "b": "Linux", "c": "Git Git Git"}.items()
        ],
        queries=[
            Query(
                id="1",
                text="Git",
                judgments=[
                    Judgment(document_id="a", relevance=1),
                    Judgment(document_id="b", relevance=0),
                ],
            )
        ],
    )
    with Session(bind) as db:
        data = publish(db, corpus, {})
        assert publish(db, corpus, {}).version == data.version
        return {"dataset_id": data.id, "version": data.version}


def test_empty_installation(database):
    c, _ = database
    assert c.get("/readyz").status_code == 200
    assert not c.get("/api/v1/datasets").json()[0]["available"]
    assert c.post("/api/v1/tokenize", json={"text": "Git"}).status_code == 200
    assert (
        c.post(
            "/api/v1/experiments", json={"dataset_id": "miracl-ru", "version": "0" * 64}
        ).status_code
        == 404
    )


def test_dataset_api(database, ref):
    c, _ = database
    page = c.get(
        "/api/v1/datasets/miracl-ru",
        params={
            "version": ref["version"],
            "collection": "documents",
            "offset": 1,
            "limit": 1,
        },
    ).json()
    assert page["total"] == 3 and page["items"][0]["id"] == "b"
    assert (
        c.get("/api/v1/datasets/miracl-ru", params={"version": ref["version"]}).json()[
            "items"
        ][0]["judgments"][0]["relevance"]
        == 1
    )
    source = {**ref, "query_id": "1"}
    assert (
        c.post(
            "/api/v1/tokenize",
            json={"text": {**ref, "collection": "queries", "id": "1"}},
        ).json()["statistics"]["total"]
        == 1
    )
    r = c.post(
        "/api/v1/vectorize", json={"source": source, "cell": {"token": "git"}}
    ).json()
    assert r["cell"]["df"] == 2 and r["cell"]["document_count"] == 3
    result = c.post("/api/v1/search", json={"source": source}).json()
    assert [h["document_id"] for h in result["result"]["hits"]] == ["a"]
    assert c.get("/api/v1/experiments").json() == []


def test_custom_query_uses_entire_dataset(database, ref):
    c, _ = database
    source = {**ref, "query": "Git Git missing"}
    body = {"source": source, "weighting": "bow"}
    matrix = c.post("/api/v1/vectorize", json={**body, "column_offset": 1}).json()
    assert matrix["total_rows"] == 3 and matrix["total_columns"] == 2
    assert matrix["query_weights"] == [{"column": 0, "token": "git", "weight": 2}]
    assert matrix["skipped"][0]["value"] == "missing"
    response = c.post("/api/v1/search", json={**body, "similarity": "dot"}).json()
    assert response["mode"] == "full dataset" and response["judgments"] is None
    assert [(h["document_id"], h["score"]) for h in response["result"]["hits"]] == [
        ("c", 6),
        ("a", 4),
    ]
    for invalid in [{**source, "query_id": "1"}, {**source, "query": "a" * 10001}]:
        assert c.post("/api/v1/search", json={"source": invalid}).status_code == 422
    assert c.get("/api/v1/experiments").json() == []


def test_workers_history_exports_and_rerun(database, ref):
    c, bind = database
    path = "/api/v1/experiments"
    r = c.post(path, json=ref)
    assert r.status_code == 202 and r.json()["status"] == "queued"
    url = path + "/" + r.json()["id"]
    assert c.get(url + "/export").status_code == 409
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(worker.run_one, [bind, bind])) == [False, True]
    run = c.get(url).json()
    assert run["status"] == "completed" and run["progress"] == len(run["metrics"]) == 7
    assert c.get(path, params={"status": "completed", "limit": 1}).json() == [run]
    results = c.get(url + "/queries").json()
    assert len(results) == 7 and results[0]["result"]["ranks"][0]["rank"] == 1
    assert c.get(url + "/export").json() == {"run": run, "queries": results}
    for table, n in [("metrics", 7), ("queries", 14)]:
        response = c.get(url + "/export", params={"format": "csv", "table": table})
        records = list(csv.DictReader(response.text.splitlines()))
        assert records[0]["evaluation_mode"] == "reranking judged candidates"
        assert len(records) == n and records[0]["run_id"] == run["id"]
    rerun = c.post(path, json={"rerun_of": run["id"]}).json()
    assert rerun["parent_id"] == run["id"] and rerun["id"] != run["id"]
    assert worker.run_one(bind)
    assert c.get(path + "/" + rerun["id"] + "/queries").json() == results
    (root() / ref["version"] / "queries.parquet").write_bytes(b"invalid")
    assert c.post(path, json={"rerun_of": run["id"]}).status_code == 409
    assert c.get(url + "/export").json()["queries"] == results


def test_worker_failure_is_atomic(database, ref, monkeypatch):
    c, bind = database
    path = "/api/v1/experiments"
    job = c.post(path, json=ref).json()
    original = worker.evaluate

    def fail(corpus, config):
        if config.mode == "characters":
            raise ValueError("test_failure")
        return original(corpus, config)

    monkeypatch.setattr(worker, "evaluate", fail)
    assert worker.run_one(bind)
    row = c.get(path + "/" + job["id"]).json()
    assert row["status"] == "failed" and row["error"] == "test_failure"
    assert row["metrics"] == [] and row["progress"] == 1
    with bind.connect() as conn:
        assert conn.scalar(text("select count(*) from query_results")) == 0


def test_lost_worker_recovery(database, ref):
    c, bind = database
    path = "/api/v1/experiments"
    job = c.post(path, json=ref).json()
    with bind.connect() as conn, Session(conn, expire_on_commit=False) as db:
        assert worker._claim(db) is not None
        assert not worker.run_one(bind)
        assert c.get(path + "/" + job["id"]).json()["status"] == "running"
    assert not worker.run_one(bind)
    assert c.get(path + "/" + job["id"]).json()["error"] == "worker_interrupted"


def test_lost_commit_acknowledgement_preserves_export(database, ref, monkeypatch):
    import psycopg

    c, bind = database
    path = "/api/v1/experiments"
    job = c.post(path, json={**ref, "configurations": [{}]}).json()
    url = path + "/" + job["id"]
    commit = bind.dialect.do_commit
    simulated = False

    def lose_acknowledgement(connection):
        nonlocal simulated
        commit(connection)
        with bind.connect() as observer:
            if (
                not simulated
                and observer.scalar(text("select status from runs")) == "completed"
            ):
                simulated = True
                raise psycopg.OperationalError("Lost final commit acknowledgement")

    with monkeypatch.context() as patch:
        patch.setattr(bind.dialect, "do_commit", lose_acknowledgement)
        assert worker.run_one(bind)
    assert simulated
    run = c.get(url).json()
    assert run["status"] == "completed" and run["error"] is None
    assert len(run["metrics"]) == 1
    assert len(c.get(url + "/export").json()["queries"]) == 1


@pytest.mark.parametrize(
    "filename", ["queries.parquet", "documents.parquet", "manifest.json"]
)
def test_reimport_repairs_snapshot(database, ref, filename):
    c, bind = database
    path = root() / ref["version"] / filename
    with Session(bind) as db:
        data = db.get(Dataset, (ref["dataset_id"], ref["version"]))
        corpus = load_corpus(data)
        if filename == "queries.parquet":
            path.write_bytes(b"corrupt")
        else:
            path.unlink()
        assert not c.get("/api/v1/datasets").json()[0]["available"]
        saved = publish(db, corpus, {})
        assert saved.version == ref["version"]
        assert load_corpus(saved) == corpus
    assert c.get("/api/v1/datasets").json()[0]["available"]


def test_reimport_reuses_valid_files_and_rolls_back_replacement(
    database, ref, monkeypatch
):
    _, bind = database
    with Session(bind) as db:
        data = db.get(Dataset, (ref["dataset_id"], ref["version"]))
        corpus = load_corpus(data)
        path = root() / data.version / "manifest.json"
        inode = path.stat().st_ino
        publish(db, corpus, {})
        assert path.stat().st_ino == inode

        def fail():
            raise RuntimeError("Publication failed")

        monkeypatch.setattr(db, "commit", fail)
        with pytest.raises(RuntimeError, match="Publication failed"):
            publish(db, corpus, {"source": "changed"})
        db.rollback()
        assert path.stat().st_ino == inode
        assert load_corpus(data) == corpus
