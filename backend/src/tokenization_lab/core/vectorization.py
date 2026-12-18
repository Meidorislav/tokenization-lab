"""Sparse document and query vectors in a shared, corpus-defined vocabulary."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np
from numpy.typing import NDArray
from scipy.sparse import csr_matrix

from .tokenization import Token, tokenize_words

type Tokenizer = Callable[[str], list[Token]]


@dataclass(frozen=True, slots=True)
class QueryVectors:
    """One row per weighting scheme, with skipped occurrences in source order."""

    bow: csr_matrix[np.int64]
    tfidf: csr_matrix[np.float64]
    coverage: float | None
    skipped: tuple[Token, ...]


@dataclass(frozen=True, slots=True)
class DocumentIndex:
    """Rows follow document_ids. Vocabulary values are zero-based column indices."""

    document_ids: tuple[str, ...]
    vocabulary: Mapping[str, int]
    terms: tuple[str, ...]
    df: NDArray[np.int64]
    idf: NDArray[np.float64]
    bow: csr_matrix[np.int64]
    tfidf: csr_matrix[np.float64]
    tokenizer: Tokenizer

    def transform_query(self, text: str) -> QueryVectors:
        """Reuse the document tokenizer, columns and IDF without fitting on the query."""
        tokens = self.tokenizer(text)
        skipped = tuple(t for t in tokens if t.value not in self.vocabulary)
        counts = Counter(t.value for t in tokens if t.value in self.vocabulary)
        bow = _counts_matrix([counts], self.vocabulary)
        coverage = counts.total() / len(tokens) if tokens else None
        return QueryVectors(bow, _weight(bow, self.idf), coverage, skipped)


def _counts_matrix(
    rows: Sequence[Counter[str]], vocabulary: Mapping[str, int]
) -> csr_matrix[np.int64]:
    """Store one entry per distinct token in each row, including empty query rows."""
    data: list[int] = []
    indices: list[int] = []
    indptr = [0]
    for counts in rows:
        for term, count in counts.items():
            indices.append(vocabulary[term])
            data.append(count)
        indptr.append(len(data))
    matrix = csr_matrix(
        (data, indices, indptr), shape=(len(rows), len(vocabulary)), dtype=np.int64
    )
    matrix.sort_indices()
    return matrix


def _weight(
    bow: csr_matrix[np.int64], idf: NDArray[np.float64]
) -> csr_matrix[np.float64]:
    """Scale stored counts by column without normalizing the rows."""
    weighted = bow.astype(np.float64)
    weighted.data *= idf[weighted.indices]
    return weighted


def build_index(
    documents: Mapping[str, str], tokenizer: Tokenizer = tokenize_words
) -> DocumentIndex:
    """Fit on document texts keyed by ID, preserving input order and raw counts."""
    if not documents:
        raise ValueError("At least one document is required")

    rows = []
    terms: set[str] = set()
    for document_id, text in documents.items():
        counts = Counter(token.value for token in tokenizer(text))
        if not counts:
            raise ValueError(f"Document {document_id!r} has no tokens")
        rows.append(counts)
        terms.update(counts)

    vocabulary = {term: i for i, term in enumerate(sorted(terms))}
    bow = _counts_matrix(rows, vocabulary)
    # Each column occurs at most once per row, regardless of its raw count.
    df = np.bincount(bow.indices, minlength=len(vocabulary)).astype(
        np.int64, copy=False
    )
    idf = 1.0 + np.log((1 + len(rows)) / (1 + df))
    return DocumentIndex(
        document_ids=tuple(documents),
        vocabulary=MappingProxyType(vocabulary),
        terms=tuple(vocabulary),
        df=df,
        idf=idf,
        bow=bow,
        tfidf=_weight(bow, idf),
        tokenizer=tokenizer,
    )
