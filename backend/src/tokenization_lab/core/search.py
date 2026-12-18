"""Rank candidates in a fitted document index and explain matching terms."""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from math import fsum, sqrt
from typing import Literal

import numpy as np

from .tokenization import Token
from .vectorization import DocumentIndex, QueryVectors

type Weighting = Literal["bow", "tfidf"]
type Similarity = Literal["dot", "cosine"]
type EmptyReason = Literal["no_tokens", "unknown_tokens", "no_matches", "no_candidates"]


@dataclass(frozen=True, slots=True)
class Contribution:
    token: str
    query_weight: float
    document_weight: float
    product: float
    contribution: float


@dataclass(frozen=True, slots=True)
class Explanation:
    dot_product: float
    query_norm: float
    document_norm: float
    terms: tuple[Contribution, ...]


@dataclass(frozen=True, slots=True)
class Hit:
    document_id: str
    rank: int
    score: float
    tied: bool
    explanation: Explanation | None


@dataclass(frozen=True, slots=True)
class SearchResult:
    hits: tuple[Hit, ...]
    coverage: float | None
    skipped: tuple[Token, ...]
    reason: EmptyReason | None = None


def _candidate_rows(
    index: DocumentIndex, candidate_ids: Iterable[str] | None
) -> list[int]:
    if candidate_ids is None:
        return list(range(len(index.document_ids)))
    if isinstance(candidate_ids, str):
        raise TypeError("Pass a collection of document IDs, not a single string")
    selected = set(candidate_ids)
    unknown = selected.difference(index.document_ids)
    if unknown:
        raise ValueError(f"Unknown candidate IDs: {sorted(unknown)}")
    return [i for i, doc_id in enumerate(index.document_ids) if doc_id in selected]


type _ScoredDocument = tuple[str, float, Explanation | None]


def _score_documents(
    index: DocumentIndex,
    query: QueryVectors,
    rows: Iterable[int],
    weighting: Weighting,
    similarity: Similarity,
    explain_ids: Collection[str] | None,
) -> list[_ScoredDocument]:
    """Score only matching rows, sharing the query norm across candidates."""
    docs, vector = (
        (index.bow, query.bow) if weighting == "bow" else (index.tfidf, query.tfidf)
    )
    q = vector.data.astype(np.float64, copy=False)
    # Sum accurately so permuting equal-weight terms preserves ties.
    need_norm = similarity == "cosine" or explain_ids is None or bool(explain_ids)
    q_squared = fsum(np.square(q)) if need_norm else 0.0
    scored: list[_ScoredDocument] = []
    for row in rows:
        # CSR rows have unique, sorted columns. Only shared columns contribute,
        # but the cosine denominator includes every weight in each vector.
        section = slice(docs.indptr[row], docs.indptr[row + 1])
        columns, qi, di = np.intersect1d(
            vector.indices,
            docs.indices[section],
            assume_unique=True,
            return_indices=True,
        )
        if not columns.size:
            continue
        d = docs.data[section].astype(np.float64, copy=False)
        products = q[qi] * d[di]
        dot = fsum(products)
        doc_id = index.document_ids[row]
        include = explain_ids is None or doc_id in explain_ids
        d_squared = fsum(np.square(d)) if similarity == "cosine" or include else 0.0
        divisor = sqrt(q_squared * d_squared) if similarity == "cosine" else 1.0
        explanation = None
        if include:
            terms = tuple(
                Contribution(
                    index.terms[col],
                    float(q[i]),
                    float(d[j]),
                    float(product),
                    float(product) / divisor,
                )
                for col, i, j, product in zip(columns, qi, di, products, strict=True)
            )
            explanation = Explanation(dot, sqrt(q_squared), sqrt(d_squared), terms)
        # Floating-point error can put cosine just above its mathematical bound.
        score = min(1.0, dot / divisor) if similarity == "cosine" else dot
        scored.append((doc_id, score, explanation))

    return scored


def _rank_hits(scored: list[_ScoredDocument]) -> tuple[Hit, ...]:
    """Order full-precision scores and mark ties within the candidate set."""
    scored.sort(key=lambda item: (-item[1], item[0]))
    frequencies = Counter(score for _, score, _ in scored)
    return tuple(
        Hit(doc_id, rank, score, frequencies[score] > 1, detail)
        for rank, (doc_id, score, detail) in enumerate(scored, start=1)
    )


def search(
    index: DocumentIndex,
    text: str,
    *,
    weighting: Weighting = "tfidf",
    similarity: Similarity = "cosine",
    candidate_ids: Iterable[str] | None = None,
    explain: bool = True,
    explain_ids: Collection[str] | None = None,
) -> SearchResult:
    """Rank unique candidates using corpus-wide IDF and one-based result positions.

    Omit candidate_ids to search every document. Disable explanations in batch
    runs or restrict them to explain_ids without changing scores or ranks.
    """
    if weighting not in ("bow", "tfidf"):
        raise ValueError(f"Unknown weighting: {weighting}")
    if similarity not in ("dot", "cosine"):
        raise ValueError(f"Unknown similarity: {similarity}")

    rows = _candidate_rows(index, candidate_ids)
    query = index.transform_query(text)
    if query.coverage is None:
        return SearchResult((), None, query.skipped, "no_tokens")
    if query.coverage == 0:
        return SearchResult((), 0.0, query.skipped, "unknown_tokens")
    if not rows:
        return SearchResult((), query.coverage, query.skipped, "no_candidates")

    scored = _score_documents(
        index, query, rows, weighting, similarity, explain_ids if explain else ()
    )
    hits = _rank_hits(scored)
    return SearchResult(
        hits, query.coverage, query.skipped, None if hits else "no_matches"
    )
