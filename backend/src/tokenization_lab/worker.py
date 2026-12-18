"""Consume PostgreSQL jobs using a dedicated connection for each run."""

import hashlib
import logging
import os
import platform
import time
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from .datasets import load_corpus
from .db import Dataset, QueryResult, Run, engine
from .experiments import Settings, evaluate

logger = logging.getLogger(__name__)
ALGORITHM_VERSION = "1"


def revision() -> str:
    if sha := os.getenv("CODE_REVISION"):
        return sha
    root = Path(__file__).parent
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*.py")):
        digest.update(str(path.relative_to(root)).encode())
        digest.update(path.read_bytes())
    return "sha256:" + digest.hexdigest()


def environment() -> dict[str, Any]:
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "packages": {
            name: version(name)
            for name in ("numpy", "scipy", "pyarrow", "tokenization-lab")
        },
        "warmups": 1,
        "measured_passes": 5,
    }


def _claim(db: Session) -> Run | None:
    # A running job keeps a session lock across progress commits. PostgreSQL
    # releases it automatically when the worker connection dies.
    active = (
        select(Run).where(Run.status == "running").with_for_update(skip_locked=True)
    )
    for old in db.scalars(active):
        if db.scalar(
            select(
                func.pg_try_advisory_xact_lock(func.hashtextextended(str(old.id), 0))
            )
        ):
            old.status = "failed"
            old.error = "worker_interrupted"
            old.finished_at = datetime.now(UTC)
    job = db.scalar(
        select(Run)
        .where(Run.status == "queued")
        .order_by(Run.created_at, Run.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is not None:
        db.execute(select(func.pg_advisory_lock(func.hashtextextended(str(job.id), 0))))
        job.status = "running"
        job.started_at = datetime.now(UTC)
        job.environment = environment()
        job.code_revision = revision()
        job.algorithm_version = ALGORITHM_VERSION
    db.commit()
    return job


def _execute(db: Session, job: Run) -> None:
    dataset = db.get(Dataset, (job.dataset_id, job.version))
    if dataset is None or dataset.version != job.dataset_hash:
        raise ValueError("dataset_unavailable")
    corpus = load_corpus(dataset)
    db.commit()
    results: list[QueryResult] = []
    summaries = []
    for number, settings in enumerate(job.settings):
        metrics, outcomes = evaluate(corpus, Settings.model_validate(settings))
        summaries.append(metrics.model_dump())
        results.extend(
            QueryResult(
                run_id=job.id,
                configuration=number,
                query_id=q.query_id,
                result=q.model_dump(),
            )
            for q in outcomes
        )
        job.progress = number + 1
        db.commit()
    # Publish metrics, query rows and final state in a single transaction.
    db.add_all(results)
    job.metrics = summaries
    job.status = "completed"
    job.finished_at = datetime.now(UTC)
    db.commit()


def run_one(bind: Engine) -> bool:
    # NullPool physically closes the connection, releasing all session locks.
    with (
        bind.connect() as connection,
        Session(connection, expire_on_commit=False) as db,
    ):
        job = _claim(db)
        if job is None:
            return False
        job_id = job.id
        try:
            _execute(db, job)
        except Exception as exc:
            db.rollback()
            logger.exception("Worker error for run %s", job_id)
            reason = (
                str(exc)[:500]
                if isinstance(exc, ValueError | OSError)
                else type(exc).__name__
            )
            # The final COMMIT may have succeeded before its acknowledgement was lost.
            db.execute(
                update(Run)
                .where(Run.id == job_id, Run.status == "running")
                .values(status="failed", error=reason, finished_at=datetime.now(UTC))
            )
            db.commit()
        return True


def main() -> None:
    worker_engine = create_engine(engine.url, poolclass=NullPool, hide_parameters=True)
    while True:
        try:
            if not run_one(worker_engine):
                time.sleep(1)
        except SQLAlchemyError:
            logger.exception("Queue connection failed")
            time.sleep(5)


if __name__ == "__main__":
    main()
