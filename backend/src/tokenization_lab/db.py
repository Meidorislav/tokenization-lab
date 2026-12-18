"""PostgreSQL stores version metadata, durable jobs and their published results."""

import os
from collections.abc import Iterator
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, create_engine, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

engine = create_engine(
    os.getenv("DATABASE_URL", "postgresql+psycopg://lab:lab@localhost/lab"),
    pool_pre_ping=True,
    connect_args={"connect_timeout": 3},
    hide_parameters=True,
)


def session() -> Iterator[Session]:
    with Session(engine, expire_on_commit=False) as db:
        yield db


class Base(DeclarativeBase):
    pass


class Dataset(Base):
    __tablename__ = "datasets"
    id: Mapped[str] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(primary_key=True)
    manifest: Mapped[dict[str, Any]] = mapped_column(JSONB)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Run(Base):
    __tablename__ = "runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','running','completed','failed')", name="run_status"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    parent_id: Mapped[UUID | None] = mapped_column(ForeignKey("runs.id"))
    dataset_id: Mapped[str]
    version: Mapped[str]
    dataset_hash: Mapped[str]
    settings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(default="queued", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    progress: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None]
    algorithm_version: Mapped[str]
    code_revision: Mapped[str]
    environment: Mapped[dict[str, Any]] = mapped_column(JSONB)
    metrics: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)


class QueryResult(Base):
    __tablename__ = "query_results"
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    configuration: Mapped[int] = mapped_column(primary_key=True)
    query_id: Mapped[str] = mapped_column(primary_key=True)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
