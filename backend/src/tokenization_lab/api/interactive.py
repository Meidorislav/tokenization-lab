"""Stateless Sandbox and versioned interactive calculations."""

from typing import Annotated, Literal, Self

from fastapi import APIRouter, HTTPException
from pydantic import ConfigDict, Field, StrictBool, model_validator

from ..core.search import SearchResult, Similarity, Weighting, search
from ..core.statistics import TokenStatistics, token_statistics
from ..core.tokenization import Token
from ..core.vectorization import DocumentIndex, build_index
from ..datasets import ID, Document, Judgment, Model
from ..experiments import Tokenization
from .data import DB, DatasetRef, resolve

router = APIRouter(tags=["Interactive"])
type Text = Annotated[str, Field(max_length=10000)]


class StoredText(DatasetRef):
    collection: Literal["documents", "queries"]
    id: ID


class TokenRequest(Model):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"text": "🙂Git и Кари́бский кризис", "tokenization": {"mode": "words"}}
            ]
        }
    )
    text: Text | StoredText
    tokenization: Tokenization = Field(default_factory=Tokenization)


class TokenResponse(Model):
    tokens: list[Token] = Field(
        description="Normalized values and zero-based Unicode code point offsets [start, end) into the original text, before stress removal, NFC or lowercasing."
    )
    statistics: TokenStatistics


@router.post("/tokenize")
def tokenize(body: TokenRequest, db: DB) -> TokenResponse:
    """Tokenize a temporary string or one versioned document or query."""
    source = body.text
    text: str | None
    if isinstance(source, str):
        text = source
    else:
        corpus = resolve(db, source)
        rows = corpus.documents if source.collection == "documents" else corpus.queries
        text = next((row.text for row in rows if row.id == source.id), None)
        if text is None:
            raise HTTPException(404, "text_not_found")
    tokens = body.tokenization.tokenizer()(text)
    return TokenResponse(tokens=tokens, statistics=token_statistics(tokens))


class TemporaryDocument(Document):
    text: Text
    title: str = Field(default="", max_length=500)


class Sandbox(Model):
    """Up to 100 documents, 10,000 code points per text and 50,000 across all texts including the query. Judgments identify the candidate subset."""

    documents: list[TemporaryDocument] = Field(min_length=1, max_length=100)
    query: Text = ""
    judgments: list[Judgment] | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def limits(self) -> Self:
        if sum(len(d.text) for d in self.documents) + len(self.query) > 50000:
            raise HTTPException(422, "sandbox_too_large")
        ids = {d.id for d in self.documents}
        if len(ids) != len(self.documents):
            raise HTTPException(422, "duplicate_document")
        if self.judgments is not None:
            keys = {j.document_id for j in self.judgments}
            if len(keys) != len(self.judgments) or not keys <= ids:
                raise HTTPException(422, "invalid_judgments")
        return self


class StoredQuery(DatasetRef):
    query_id: ID


class DatasetQuery(DatasetRef):
    """Temporary user query against every document of a pinned dataset."""

    query: Text


class Interactive(Model):
    source: Sandbox | StoredQuery | DatasetQuery
    tokenization: Tokenization = Field(default_factory=Tokenization)
    weighting: Weighting = "tfidf"

    def prepare(self, db: DB) -> tuple[DocumentIndex, str, dict[str, int] | None]:
        source = self.source
        if isinstance(source, Sandbox):
            texts = {d.id: d.text for d in source.documents}
            query = source.query
            labels = (
                {j.document_id: j.relevance for j in source.judgments}
                if source.judgments
                else None
            )
        else:
            corpus = resolve(db, source)
            texts = {d.id: d.text for d in corpus.documents}
            if isinstance(source, DatasetQuery):
                query, labels = source.query, None
            else:
                selected = next(
                    (q for q in corpus.queries if q.id == source.query_id), None
                )
                if selected is None:
                    raise HTTPException(404, "query_not_found")
                query, labels = selected.text, selected.labels
        try:
            index = build_index(texts, self.tokenization.tokenizer())
        except ValueError as exc:
            raise HTTPException(422, "document_without_tokens") from exc
        return index, query, labels


class Coordinate(Model):
    document_id: ID | None = Field(
        default=None, description="Omit to inspect the query."
    )
    token: str = Field(min_length=1, max_length=10000)


class MatrixRequest(Interactive):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "source": {
                        "documents": [
                            {"id": "a", "text": "Git Git Linux"},
                            {"id": "b", "text": "Linux"},
                        ],
                        "query": "Git",
                    },
                    "cell": {"document_id": "a", "token": "git"},
                }
            ]
        }
    )
    row_offset: int = Field(default=0, ge=0)
    row_limit: int = Field(default=20, ge=1, le=100)
    column_offset: int = Field(default=0, ge=0)
    column_limit: int = Field(default=20, ge=1, le=100)
    cell: Coordinate | None = None


class Cell(Coordinate):
    column: int
    count: int
    document_count: int
    df: int
    idf: float
    weight: float
    formula: str


class QueryWeight(Model):
    column: int
    token: str
    weight: float


class MatrixPage(Model):
    weighting: Weighting
    total_rows: int
    total_columns: int
    row_offset: int
    column_offset: int
    document_ids: tuple[str, ...]
    terms: tuple[str, ...]
    values: list[list[float]] | list[list[int]]
    query: list[float] | list[int]
    query_weights: list[QueryWeight]
    coverage: float | None
    skipped: tuple[Token, ...]
    cell: Cell | None


@router.post("/vectorize")
def vectorize(body: MatrixRequest, db: DB) -> MatrixPage:
    """Return a zero-based matrix page and the query in those columns. Look up a token anywhere using cell."""
    index, text, _ = body.prepare(db)
    query = index.transform_query(text)
    rows = slice(body.row_offset, body.row_offset + body.row_limit)
    cols = slice(body.column_offset, body.column_offset + body.column_limit)
    bow = body.weighting == "bow"
    docs, vector = (index.bow, query.bow) if bow else (index.tfidf, query.tfidf)
    cell = None
    if pos := body.cell:
        if pos.token not in index.vocabulary:
            raise HTTPException(404, "token_not_found")
        col = index.vocabulary[pos.token]
        if pos.document_id is None:
            count, weight = query.bow[0, col], vector[0, col]
        else:
            if pos.document_id not in index.document_ids:
                raise HTTPException(404, "document_not_found")
            row = index.document_ids.index(pos.document_id)
            count, weight = index.bow[row, col], docs[row, col]
        n, df = len(index.document_ids), int(index.df[col])
        cell = Cell(
            **pos.model_dump(),
            column=col,
            count=int(count),
            document_count=n,
            df=df,
            idf=float(index.idf[col]),
            weight=float(weight),
            formula=str(count)
            if bow
            else f"{count} * (1 + ln((1 + {n}) / (1 + {df})))",
        )
    return MatrixPage(
        weighting=body.weighting,
        total_rows=len(index.document_ids),
        total_columns=len(index.terms),
        row_offset=body.row_offset,
        column_offset=body.column_offset,
        document_ids=index.document_ids[rows],
        terms=index.terms[cols],
        values=docs[rows, cols].toarray().tolist(),
        query=vector[:, cols].toarray().ravel().tolist(),
        query_weights=[
            QueryWeight(column=int(i), token=index.terms[i], weight=float(w))
            for i, w in zip(vector.indices, vector.data, strict=True)
        ],
        coverage=query.coverage,
        skipped=query.skipped,
        cell=cell,
    )


class SearchRequest(Interactive):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "source": {
                        "documents": [
                            {
                                "id": "1",
                                "text": "Для получения доступа к сервису подайте заявку",
                            },
                            {"id": "2", "text": "Сервис недоступен"},
                        ],
                        "query": "доступ",
                    },
                    "tokenization": {"mode": "ngrams", "min_n": 3},
                    "weighting": "bow",
                    "similarity": "cosine",
                }
            ]
        }
    )
    similarity: Similarity = "cosine"
    explain: StrictBool = True
    explain_ids: list[ID] | None = Field(default=None, max_length=2)


class SearchResponse(Model):
    result: SearchResult
    judgments: dict[str, int] | None
    mode: Literal["sandbox", "reranking judged candidates", "full dataset"]


@router.post("/search")
def rank(body: SearchRequest, db: DB) -> SearchResponse:
    """Rank all dataset documents for custom queries, judged candidates for stored queries, or a Sandbox. Select up to two explanations without changing ranks."""
    index, text, labels = body.prepare(db)
    if body.explain_ids is not None and (
        not body.explain
        or not set(body.explain_ids)
        <= set(labels if labels is not None else index.document_ids)
    ):
        raise HTTPException(422, "invalid_explanation_selection")
    result = search(
        index,
        text,
        weighting=body.weighting,
        similarity=body.similarity,
        candidate_ids=labels,
        explain=body.explain,
        explain_ids=body.explain_ids,
    )
    return SearchResponse(
        result=result,
        judgments=labels,
        mode="reranking judged candidates"
        if labels is not None
        else "full dataset"
        if isinstance(body.source, DatasetQuery)
        else "sandbox",
    )
