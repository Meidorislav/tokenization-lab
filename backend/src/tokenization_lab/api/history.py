"""Submit version-pinned experiments and inspect durable results."""

import csv
import io
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import Field
from sqlalchemy import select

from ..datasets import ID, MODE, Model, verify
from ..db import QueryResult, Run
from ..experiments import Metrics, Outcome, Settings, baseline
from ..worker import ALGORITHM_VERSION, revision
from .data import DB, DatasetRef, Limit, Offset, Version, lookup

router = APIRouter(prefix="/experiments", tags=["Experiments"])
type Status = Literal["queued", "running", "completed", "failed"]


class Batch(DatasetRef):
    configurations: list[Settings] = Field(
        default_factory=baseline,
        min_length=1,
        max_length=32,
        description="Omit for the seven baseline configurations.",
    )


class Rerun(Model):
    rerun_of: UUID


class RunInfo(Model):
    id: UUID
    parent_id: UUID | None
    status: Status
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    progress: int = Field(
        description="Number of configurations calculated. Results become visible only after completion."
    )
    error: str | None
    dataset_id: str
    version: str
    dataset_hash: str
    mode: str = MODE
    settings: list[Settings]
    metrics: list[Metrics]
    algorithm_version: str
    code_revision: str
    environment: dict[str, Any]


class QueryItem(Model):
    configuration: int
    result: Outcome


class Export(Model):
    run: RunInfo
    queries: list[QueryItem]


def get_run(db: DB, id: UUID) -> Run:
    run = db.get(Run, id)
    if run is None:
        raise HTTPException(404, "run_not_found")
    return run


@router.post("", status_code=202)
def submit(body: Batch | Rerun, db: DB) -> RunInfo:
    """Queue an immutable batch. Send only rerun_of to reuse a previous dataset version and settings."""
    parent = None
    if isinstance(body, Rerun):
        original = get_run(db, body.rerun_of)
        parent = original.id
        ref = DatasetRef(dataset_id=original.dataset_id, version=original.version)
        settings = original.settings
    else:
        ref = body
        settings = [c.model_dump() for c in body.configurations]
    dataset = lookup(db, ref)
    try:
        verify(dataset)
    except (ValueError, OSError) as exc:
        raise HTTPException(409, "dataset_files_unavailable") from exc
    job = Run(
        parent_id=parent,
        dataset_id=dataset.id,
        version=dataset.version,
        dataset_hash=dataset.version,
        settings=settings,
        algorithm_version=ALGORITHM_VERSION,
        code_revision=revision(),
        environment={},
    )
    db.add(job)
    db.commit()
    return RunInfo.model_validate(job, from_attributes=True)


@router.get("")
def history(
    db: DB,
    status: Status | None = None,
    dataset_id: ID | None = None,
    version: Version | None = None,
    offset: Offset = 0,
    limit: Limit = 20,
) -> list[RunInfo]:
    """List recent runs first, optionally filtering by state, dataset or version."""
    stmt = select(Run)
    if status is not None:
        stmt = stmt.where(Run.status == status)
    if dataset_id is not None:
        stmt = stmt.where(Run.dataset_id == dataset_id)
    if version is not None:
        stmt = stmt.where(Run.version == version)
    return [
        RunInfo.model_validate(run, from_attributes=True)
        for run in db.scalars(
            stmt.order_by(Run.created_at.desc(), Run.id).offset(offset).limit(limit)
        )
    ]


@router.get("/{id}")
def inspect_run(id: UUID, db: DB) -> RunInfo:
    return RunInfo.model_validate(get_run(db, id), from_attributes=True)


def _results(
    db: DB,
    run: Run,
    offset: int = 0,
    limit: int | None = None,
    configuration: int | None = None,
    query_id: str | None = None,
) -> list[QueryItem]:
    if run.status != "completed":
        raise HTTPException(409, "run_not_completed")
    stmt = select(QueryResult).where(QueryResult.run_id == run.id)
    if configuration is not None:
        stmt = stmt.where(QueryResult.configuration == configuration)
    if query_id is not None:
        stmt = stmt.where(QueryResult.query_id == query_id)
    stmt = (
        stmt.order_by(QueryResult.configuration, QueryResult.query_id)
        .offset(offset)
        .limit(limit)
    )
    return [
        QueryItem(
            configuration=r.configuration, result=Outcome.model_validate(r.result)
        )
        for r in db.scalars(stmt)
    ]


@router.get("/{id}/queries")
def queries(
    id: UUID,
    db: DB,
    offset: Offset = 0,
    limit: Limit = 100,
    configuration: Offset | None = None,
    query_id: ID | None = None,
) -> list[QueryItem]:
    """Page through query metrics and ranks. Configuration numbers start at zero."""
    return _results(db, get_run(db, id), offset, limit, configuration, query_id)


def _csv(export: Export, table: str) -> str:
    stream = io.StringIO()
    writer = csv.writer(stream)
    run = export.run
    prefix = [str(run.id), run.dataset_id, run.dataset_hash, run.mode]
    header = [
        "run_id",
        "dataset_id",
        "dataset_hash",
        "evaluation_mode",
        "configuration",
    ]
    if table == "metrics":
        writer.writerow([*header, *Settings.model_fields, *Metrics.model_fields])
        for i, metrics in enumerate(run.metrics):
            writer.writerow(
                [
                    *prefix,
                    i,
                    *run.settings[i].model_dump().values(),
                    *metrics.model_dump().values(),
                ]
            )
    else:
        writer.writerow(
            [
                *header,
                "query_id",
                "coverage",
                "token_count",
                "recall_at_5",
                "rr",
                "document_id",
                "relevance",
                "rank",
                "score",
                "tied",
            ]
        )
        for item in export.queries:
            q = item.result
            ranked = {r.document_id: r for r in q.ranks}
            for doc, label in q.judgments.items():
                hit = ranked.get(doc)
                writer.writerow(
                    [
                        *prefix,
                        item.configuration,
                        q.query_id,
                        q.coverage,
                        q.token_count,
                        q.recall_at_5,
                        q.rr,
                        doc,
                        label,
                        hit.rank if hit else None,
                        hit.score if hit else 0,
                        hit.tied if hit else False,
                    ]
                )
    return stream.getvalue()


@router.get(
    "/{id}/export",
    response_model=Export,
    responses={200: {"content": {"text/csv": {"schema": {"type": "string"}}}}},
)
def export_run(
    id: UUID,
    db: DB,
    format: Literal["json", "csv"] = "json",
    table: Literal["metrics", "queries"] = "metrics",
) -> Export | Response:
    """Return full JSON or CSV summaries / candidate ranks, including unranked candidates."""
    run = get_run(db, id)
    data = Export(
        run=RunInfo.model_validate(run, from_attributes=True), queries=_results(db, run)
    )
    if format == "json":
        return data
    return Response(
        content=_csv(data, table),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{id}-{table}.csv"'},
    )
