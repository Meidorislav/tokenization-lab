"""Immutable dataset snapshots and integrity checks shared by the API and worker."""

import hashlib
import json
import os
from pathlib import Path
from typing import Annotated, Literal, Self

import pyarrow.parquet as pq
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .db import Dataset

DATASET_ID = "miracl-ru"
MODE = "reranking judged candidates"
SOURCE = "https://huggingface.co/datasets/miracl/miracl"
CORPUS = "https://huggingface.co/datasets/miracl/miracl-corpus"


def root() -> Path:
    return (
        Path(
            os.getenv("TOKENIZATION_LAB_DATA", "~/.local/share/tokenization-lab")
        ).expanduser()
        / DATASET_ID
    )


def checksum(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


type ID = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[^\x00\s]+$")]


class Document(Model):
    id: ID
    text: str = Field(pattern=r"\S")
    title: str = ""


class Judgment(Model):
    document_id: ID
    relevance: Annotated[int, Field(strict=True, ge=0, le=1)]


class Query(Model):
    id: ID
    text: str = Field(pattern=r"\S")
    judgments: list[Judgment] = Field(min_length=1)

    @property
    def labels(self) -> dict[str, int]:
        return {j.document_id: j.relevance for j in self.judgments}

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len(self.labels) != len(self.judgments):
            raise ValueError(f"Duplicate or conflicting judgments for query {self.id}")
        return self


class Corpus(Model):
    documents: list[Document] = Field(min_length=1)
    queries: list[Query] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_ids(self) -> Self:
        ids = {d.id for d in self.documents}
        if len(ids) != len(self.documents) or len({q.id for q in self.queries}) != len(
            self.queries
        ):
            raise ValueError("Duplicate document or query ID")
        for q in self.queries:
            if missing := q.labels.keys() - ids:
                raise ValueError(f"Missing document {min(missing)} for query {q.id}")
        return self


class Manifest(Model):
    id: Literal["miracl-ru"] = "miracl-ru"
    mode: str = MODE
    version: str = Field(pattern="^[0-9a-f]{64}$")
    sources: dict[str, str]
    raw_sha256: dict[str, str]
    files: dict[str, str]
    query_ids: list[str]
    document_ids: list[str]
    judgments: int


def verify(dataset: Dataset, directory: Path | None = None) -> Manifest:
    manifest = Manifest.model_validate(dataset.manifest)
    directory = directory or root() / dataset.version
    if (
        manifest.version != dataset.version
        or Manifest.model_validate_json((directory / "manifest.json").read_bytes())
        != manifest
    ):
        raise ValueError("Dataset manifest mismatch")
    for name in ("documents.parquet", "queries.parquet"):
        if checksum(directory / name) != manifest.files.get(name):
            raise ValueError(f"Invalid checksum for {name}")
    return manifest


def load_corpus(dataset: Dataset, directory: Path | None = None) -> Corpus:
    directory = directory or root() / dataset.version
    verify(dataset, directory)
    return Corpus.model_validate(
        {
            name: pq.read_table(directory / f"{name}.parquet").to_pylist()
            for name in ("documents", "queries")
        }
    )


def content_hash(corpus: Corpus) -> str:
    return hashlib.sha256(
        json.dumps(
            corpus.model_dump(),
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
