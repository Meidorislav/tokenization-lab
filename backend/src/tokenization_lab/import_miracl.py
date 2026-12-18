"""Validate the pinned Russian development split and publish a Parquet snapshot."""

import gzip
import json
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy.orm import Session

from .datasets import (
    CORPUS,
    DATASET_ID,
    SOURCE,
    Corpus,
    Document,
    Judgment,
    Manifest,
    Query,
    checksum,
    content_hash,
    load_corpus,
    root,
)
from .db import Dataset, engine

SOURCES = {
    SOURCE: "5be20db9509754dadad47689368639fcec739c00",
    CORPUS: "d921ec7e349ce0d28daf30b2da9da5ee698bef0d",
}


def read_queries(raw: Path, limit: int = 100) -> list[Query]:
    topics = {}
    for line in (raw / "topics.miracl-v1.0-ru-dev.tsv").read_text().splitlines():
        key, _, text = line.partition("\t")
        if key in topics or not text.strip():
            raise ValueError(f"Duplicate or empty query {key}")
        topics[key] = text
    labels: dict[str, list[Judgment]] = defaultdict(list)
    for line in (raw / "qrels.miracl-v1.0-ru-dev.tsv").read_text().splitlines():
        key, _, doc, rel = line.split("\t")
        if key not in topics:
            raise ValueError(f"Unknown query {key}")
        labels[key].append(Judgment(document_id=doc, relevance=int(rel)))
    if missing := topics.keys() - labels.keys():
        raise ValueError(f"Missing judgments for query {min(missing, key=int)}")
    queries = [
        Query(id=k, text=topics[k], judgments=labels[k])
        for k in sorted(topics, key=int)
    ]
    selected = [q for q in queries if set(q.labels.values()) == {0, 1}][:limit]
    if len(selected) != limit:
        raise ValueError(f"Expected {limit} eligible queries")
    return selected


def read_documents(raw: Path, queries: list[Query]) -> list[Document]:
    wanted = {key.encode() for q in queries for key in q.labels}
    docs = []
    for i in range(20):
        with gzip.open(raw / f"docs-{i}.jsonl.gz") as stream:
            for line in stream:
                # The verified revision puts docid first. Avoid decoding unrelated passages.
                prefix = b'{"docid": "'
                if (
                    line.startswith(prefix)
                    and line[len(prefix) :].split(b'"', 1)[0] not in wanted
                ):
                    continue
                item = json.loads(line)
                if item["docid"].encode() in wanted:
                    if not item.get("text", "").strip():
                        raise ValueError(f"Missing text for document {item['docid']}")
                    docs.append(
                        Document(
                            id=item["docid"], title=item["title"], text=item["text"]
                        )
                    )
    return sorted(docs, key=lambda d: d.id)


def publish(db: Session, corpus: Corpus, raw_hashes: dict[str, str]) -> Dataset:
    version = content_hash(corpus)
    directory = root() / version
    root().mkdir(parents=True, exist_ok=True)
    existing = db.get(Dataset, (DATASET_ID, version))
    if (
        existing is not None
        and existing.manifest.get("raw_sha256") == raw_hashes
        and existing.manifest.get("sources") == SOURCES
    ):
        try:
            if load_corpus(existing) == corpus:
                return existing
        except (OSError, ValueError):
            # Rebuild missing or corrupt snapshots from the verified source files.
            pass

    with TemporaryDirectory(dir=root()) as tmp:
        stage = Path(tmp) / "new"
        stage.mkdir()
        files = {}
        for name, rows in corpus.model_dump().items():
            path = stage / f"{name}.parquet"
            pq.write_table(pa.Table.from_pylist(rows), path)
            files[path.name] = checksum(path)
        manifest = Manifest(
            version=version,
            sources=SOURCES,
            raw_sha256=raw_hashes,
            files=files,
            query_ids=[q.id for q in corpus.queries],
            document_ids=[d.id for d in corpus.documents],
            judgments=sum(len(q.judgments) for q in corpus.queries),
        )
        (stage / "manifest.json").write_text(manifest.model_dump_json(indent=2))
        dataset = Dataset(
            id=DATASET_ID, version=version, manifest=manifest.model_dump()
        )
        if load_corpus(dataset, stage) != corpus:
            raise ValueError("Parquet round trip failed")

        backup = Path(tmp) / "previous"
        if directory.exists():
            directory.rename(backup)
        try:
            stage.rename(directory)
            db.merge(dataset)
            db.commit()
        except Exception:
            if not stage.exists():
                directory.rename(stage)
            if backup.exists():
                backup.rename(directory)
            raise
        return dataset


def main() -> None:
    raw = root() / "raw"
    hashes = {}
    for line in Path(__file__).with_name("miracl.sha256").read_text().splitlines():
        expected, name = line.split()
        if not (raw / name).is_file() or checksum(raw / name) != expected:
            raise ValueError(
                f"Missing or invalid {name}. Run scripts/download-miracl-ru.sh"
            )
        hashes[name] = expected
    queries = read_queries(raw)
    corpus = Corpus(documents=read_documents(raw, queries), queries=queries)
    with Session(engine) as db:
        dataset = publish(db, corpus, hashes)
    print(
        f"{dataset.id} {dataset.version}: {len(queries)} queries, {len(corpus.documents)} documents"
    )


if __name__ == "__main__":
    main()
