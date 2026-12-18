"""Reproducible configurations and evaluation of judged candidate sets."""

from functools import partial
from statistics import mean, median
from time import perf_counter
from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, model_validator

from .core.search import Similarity, Weighting, search
from .core.tokenization import tokenize_characters, tokenize_ngrams, tokenize_words
from .core.vectorization import Tokenizer, build_index
from .datasets import Corpus, Model

type Window = Annotated[int, Field(strict=True, ge=2, le=10)]


class Tokenization(Model):
    """For ngrams, specify min_n (2–10) and optionally max_n (min_n–10). Omit both for other modes."""

    mode: Literal["words", "characters", "ngrams"] = "words"
    lowercase: StrictBool = True
    min_n: Window | None = None
    max_n: Window | None = None

    @model_validator(mode="after")
    def bounds(self) -> Self:
        if self.mode == "ngrams":
            if self.min_n is None or (
                self.max_n is not None and self.max_n < self.min_n
            ):
                raise ValueError("Expected 2 <= min_n <= max_n <= 10")
        elif self.min_n is not None or self.max_n is not None:
            raise ValueError("Only ngrams accept window lengths")
        return self

    def tokenizer(self) -> Tokenizer:
        if self.mode == "ngrams":
            assert self.min_n is not None
            return partial(
                tokenize_ngrams,
                min_n=self.min_n,
                max_n=self.max_n,
                lowercase=self.lowercase,
            )
        return partial(
            tokenize_words if self.mode == "words" else tokenize_characters,
            lowercase=self.lowercase,
        )


class Settings(Tokenization):
    weighting: Weighting = "tfidf"
    similarity: Similarity = "cosine"


def baseline() -> list[Settings]:
    return [
        Settings(),
        Settings(mode="characters"),
        *(Settings(mode="ngrams", min_n=n) for n in range(2, 6)),
        Settings(mode="ngrams", min_n=3, max_n=6),
    ]


class Ranked(Model):
    document_id: str
    rank: int
    score: float
    tied: bool
    relevance: int


class Outcome(Model):
    query_id: str
    text: str
    judgments: dict[str, int]
    coverage: float | None
    token_count: int
    recall_at_5: float
    rr: float
    ranks: list[Ranked]


class Metrics(Model):
    sample_size: int
    missing_coverage: int
    mean_coverage: float | None
    no_vector_fraction: float
    mean_query_tokens: float
    vocabulary_size: int
    recall_at_5: float
    mrr: float
    indexing_ms: float
    median_search_ms: float


def quality(ids: list[str], labels: dict[str, int]) -> tuple[float, float]:
    """Return Recall@5 and reciprocal rank for a query with positives."""
    positives = sum(labels.values())
    if not positives:
        raise ValueError("A labeled evaluation query needs at least one positive")
    ranks = [i for i, d in enumerate(ids, 1) if labels[d]]
    return sum(i <= 5 for i in ranks) / positives, 1 / ranks[0] if ranks else 0.0


def evaluate(corpus: Corpus, config: Settings) -> tuple[Metrics, list[Outcome]]:
    docs = {d.id: d.text for d in corpus.documents}
    tokenize = config.tokenizer()
    start = perf_counter()
    index = build_index(docs, tokenize)
    indexing_ms = (perf_counter() - start) * 1000
    inputs = [(q, q.labels) for q in corpus.queries]
    times = []
    outcomes = []
    # One full warm-up, then five full passes over the same prepared index.
    for iteration in range(6):
        for query, labels in inputs:
            start = perf_counter()
            result = search(
                index,
                query.text,
                candidate_ids=labels,
                weighting=config.weighting,
                similarity=config.similarity,
                explain=False,
            )
            elapsed = perf_counter() - start
            if iteration:
                times.append(elapsed * 1000)
            if iteration != 5:
                continue
            recall, rr = quality([h.document_id for h in result.hits], labels)
            outcomes.append(
                Outcome(
                    query_id=query.id,
                    text=query.text,
                    judgments=labels,
                    token_count=len(tokenize(query.text)),
                    coverage=result.coverage,
                    recall_at_5=recall,
                    rr=rr,
                    ranks=[
                        Ranked(
                            document_id=h.document_id,
                            rank=h.rank,
                            score=h.score,
                            tied=h.tied,
                            relevance=labels[h.document_id],
                        )
                        for h in result.hits
                    ],
                )
            )
    coverage = [q.coverage for q in outcomes if q.coverage is not None]
    size = len(outcomes)
    return Metrics(
        sample_size=size,
        missing_coverage=size - len(coverage),
        mean_coverage=mean(coverage) if coverage else None,
        no_vector_fraction=sum(not q.coverage for q in outcomes) / size,
        mean_query_tokens=mean(q.token_count for q in outcomes),
        vocabulary_size=len(index.vocabulary),
        recall_at_5=mean(q.recall_at_5 for q in outcomes),
        mrr=mean(q.rr for q in outcomes),
        indexing_ms=indexing_ms,
        median_search_ms=median(times),
    ), outcomes
