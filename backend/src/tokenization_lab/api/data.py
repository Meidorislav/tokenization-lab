"""Version resolution and paginated dataset inspection."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Query as Param
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..datasets import (
    DATASET_ID,
    ID,
    MODE,
    SOURCE,
    Corpus,
    Document,
    Model,
    Query,
    load_corpus,
    verify,
)
from ..db import Dataset, session

router = APIRouter(tags=["Datasets"])
type Version = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
DB = Annotated[Session, Depends(session)]
Offset = Annotated[int, Param(ge=0, le=2**63 - 1)]
Limit = Annotated[int, Param(ge=1, le=100)]


class DatasetRef(Model):
    dataset_id: ID
    version: Version


def lookup(db: Session, ref: DatasetRef) -> Dataset:
    dataset = db.get(Dataset, (ref.dataset_id, ref.version))
    if dataset is None:
        raise HTTPException(404, "dataset_version_unavailable")
    return dataset


def resolve(db: Session, ref: DatasetRef) -> Corpus:
    try:
        return load_corpus(lookup(db, ref))
    except (OSError, ValueError) as exc:
        raise HTTPException(409, "dataset_files_unavailable") from exc


class DatasetInfo(Model):
    dataset_id: str
    version: str | None
    available: bool
    setup_guide: str = "README.md#miracl-ru-source-files"
    source: str = SOURCE
    mode: str = MODE
    documents: int = 0
    queries: int = 0
    judgments: int = 0
    revisions: dict[str, str] = Field(default_factory=dict)


def describe(dataset: Dataset) -> DatasetInfo:
    try:
        verify(dataset)
        available = True
    except (ValueError, OSError):
        available = False
    data = dataset.manifest
    return DatasetInfo(
        dataset_id=dataset.id,
        version=dataset.version,
        available=available,
        documents=len(data["document_ids"]),
        queries=len(data["query_ids"]),
        judgments=data["judgments"],
        revisions=data["sources"],
    )


@router.get("/datasets")
def datasets(db: DB) -> list[DatasetInfo]:
    """List installed versions. An unavailable MIRACL entry points to the setup guide in README."""
    rows = db.scalars(select(Dataset).order_by(Dataset.imported_at.desc()))
    return [describe(row) for row in rows] or [
        DatasetInfo(dataset_id=DATASET_ID, version=None, available=False)
    ]


class DatasetPage(Model):
    dataset: DatasetInfo
    collection: Literal["documents", "queries"]
    offset: int
    total: int
    items: list[Document] | list[Query]


@router.get("/datasets/{id}")
def inspect_dataset(
    id: ID,
    db: DB,
    version: Version,
    collection: Literal["documents", "queries"] = "queries",
    offset: Offset = 0,
    limit: Limit = 20,
) -> DatasetPage:
    """Page through texts or queries with their full judged candidate lists."""
    ref = DatasetRef(dataset_id=id, version=version)
    corpus = resolve(db, ref)
    items = corpus.documents if collection == "documents" else corpus.queries
    return DatasetPage(
        dataset=describe(lookup(db, ref)),
        collection=collection,
        offset=offset,
        total=len(items),
        items=items[offset : offset + limit],
    )
