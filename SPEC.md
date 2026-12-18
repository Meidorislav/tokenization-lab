# Tokenization Lab — Specification

**Status** — Draft requirements. The [implementation plan](PLAN.md) covers the order of work and verification steps.

## 1. Purpose

Tokenization Lab shows how the choice of tokens affects the order of search results. Users can check the calculations by hand on their own texts and repeat the comparison on labeled data.

Does increasing the share of known query tokens always help retrieve the right document? Users can follow each token from the source text to its contribution to the document score, then test their hypothesis across a set of queries.

A saved experiment must let users reconstruct the inputs, explain a change in rank, and reproduce the calculation.

## 2. User workflows

| Section | User actions | What the application shows |
| --- | --- | --- |
| Datasets | Select a dataset and inspect a query and its documents | Source, version, size, relevance judgments, and candidate set |
| Tokenization | Enter text, switch modes, and advance the window by one character | Token boundaries, repeated tokens, total and distinct token counts, mean token length, and a frequency histogram |
| Vectorization | Select a document and a matrix cell | Vocabulary, frequencies, weight, and the formula with actual values |
| Search | Enter a query and select two documents to compare | Skipped tokens, coverage, ranks, scores, relevance judgments, and contributions from matching tokens |
| Experiments | Select a dataset and multiple configurations | Summary table, charts, and links to queries where ranks changed |
| History | Open, compare, rerun, or export an experiment | Original settings, dataset and algorithm versions, metrics, and per-query results |

### Interface language

Every screen offers a RU / EN switch. Translate navigation, settings, tooltips, formula explanations, chart labels, status messages, and errors. Store the language preference in the browser. Switching languages preserves user input, settings, and results. Documents and queries remain in their original language. The interface language has no effect on tokenization, vocabulary, scores, or ranking.

Pair highlighting with text labels. Support token lookup and pagination for large matrices. The server performs all calculations. The interface formats the numbers and visualizes each step.

## 3. Data and scope of comparison

| Mode | Data source | Purpose |
| --- | --- | --- |
| Sandbox | Documents and a query that users can edit during the current session | Manual calculations with optional relevance judgments |
| MIRACL RU Demo | Reproducible subset of the Russian development split | Comparison using independently labeled queries |

Each document has a unique string ID and a text field. Search uses only the text. Store the title separately for display. Each labeled query requires an ID, text, a candidate set, and a binary relevance judgment for each candidate. Use judgments only to evaluate rankings. Reject imports with duplicate IDs within a collection, broken references, conflicting judgments, or empty texts.

For MIRACL RU Demo, select queries with at least one positive and one negative judgment. Sort by numeric query ID in ascending order and take the first 100. Record the revisions of the [relevance judgments](https://huggingface.co/datasets/miracl/miracl) and [corpus](https://huggingface.co/datasets/miracl/miracl-corpus), the selected IDs, and checksums in a manifest. Build the vocabulary and compute IDF over all distinct documents in the subset. For each query, rank only documents explicitly judged for that query. Label this mode **reranking judged candidates** in the interface and exports. Results cannot be compared directly with retrieval over the full MIRACL corpus. Recall@5 provides little information when a query has five or fewer candidates.

Keep datasets outside the repository. Track the downloader, selection parameters, source links, revisions, and instructions in Git. Keep raw files, the local manifest, Parquet files, indexes, and caches in the user's data directory. Sandbox works without MIRACL. Prompt users to install MIRACL RU Demo when they try to run a batch on labeled data without it.

### 3.1. Installing MIRACL RU Demo

Follow the [download and verification guide](README.md#miracl-ru-source-files) to install the Russian corpus and development queries and judgments outside the repository. The [download script](scripts/download-miracl-ru.sh) pins the following revisions for reproducibility.

- Queries and judgments — `miracl/miracl@5be20db9509754dadad47689368639fcec739c00`
- Corpus — `miracl/miracl-corpus@d921ec7e349ce0d28daf30b2da9da5ee698bef0d`

The importer is scheduled for stage 4 of the [plan](PLAN.md). Once it is available, pass the `TOKENIZATION_LAB_DATA` directory to Compose, run the import, and check the Datasets screen for 100 queries, the dataset version, and a ready status. If a download fails, download the affected part again. Keep the existing dataset in place until the new import passes validation.

## 4. Calculation rules

### 4.1. Tokens

Tokenization Lab targets Russian texts that may contain English words, software names, and identifiers. Apply the same rules to Cyrillic and Latin characters in every mode without transliteration. A change of script within a word does not create a token boundary.

For both queries and documents, remove the combining acute accent (U+0301 and its canonical equivalent U+0341) attached to a Russian letter before applying NFC. Preserve other marks, including the diaeresis in “ё” and the breve in “й”, and retain Latin accents such as “é”. Apply Unicode NFC, then optionally lowercase the text (enabled by default). Extract runs of letters, digits, and underscores. Whitespace and other punctuation delimit runs. Treat “е” and “ё” as distinct letters. Preserve the mapping to positions in the original text.

Token positions are zero-based Unicode code point offsets into the original input before stress removal, NFC and lowercasing. The interval `[start, end)` includes the start and excludes the end. The source slice can differ from the normalized token in both spelling and length. For example, the input `"Е\u0308ж"` yields the word `"ёж"` with span `[0, 3)`.

A removed stress mark belongs to the source span of its letter, including at the end of a word or window. All three modes use the same normalized text. For `"Кари\u0301бский"`, word mode yields `"карибский"` at `[0, 10)`, character mode maps the first `"и"` to `[3, 5)`, and trigram mode includes `"ари"` at `[1, 5)` and `"риб"` at `[2, 6)`. Stress marks do not count toward token length or distinguish frequency keys.

In either interface language, the input “Как настроить Git и git_config в Linux?” in word mode with lowercasing enabled yields `["как", "настроить", "git", "и", "git_config", "в", "linux"]`. In trigram mode, `Linux` yields `lin`, `inu`, and `nux`.

| Mode | Rule | Example for “доступа” |
| --- | --- | --- |
| Words | Keep each run intact | `доступа` |
| Characters | Emit each character in a run | `д о с т у п а` |
| Character n-grams | Slide a window one character at a time within each word | For n = 3, emit `дос ост сту туп упа` |

Use integer bounds 2 ≤ min_n ≤ max_n ≤ 10. For each word, process lengths in ascending order and positions from left to right within each length. Emit a word shorter than min_n once, in full. For lengths 3–6, “доступа” yields 5 + 4 + 3 + 2 = 14 token occurrences. Keep duplicates.

### 4.2. Vocabulary and weights

Build a vocabulary for each configuration from the documents in the selected dataset. Order vector coordinates lexicographically by Unicode code point. Queries leave the vocabulary and corpus statistics unchanged.

- Coverage is the number of in-vocabulary query token occurrences divided by the total number of query token occurrences before vocabulary filtering.
- Bag of Words uses the raw count of each token in the text.
- TF-IDF multiplies the raw count by the smoothed IDF. Use the same IDF weights for queries and documents.

$$
\mathrm{idf}(t)=1+\ln\frac{1+N}{1+\mathrm{df}(t)},\qquad
w(t,x)=\mathrm{count}(t,x)\,\mathrm{idf}(t).
$$

N is the number of documents, and df counts documents containing the token at least once. Store vectors without normalization so users can observe the difference between the two similarity measures.

### 4.3. Ranking

$$
s_{\mathrm{dot}}(q,d)=\sum_t q_t d_t,\qquad
s_{\mathrm{cos}}(q,d)=\frac{s_{\mathrm{dot}}(q,d)}{\lVert q\rVert_2\lVert d\rVert_2}.
$$

For each matching token, show its query and document weights, their product, and its contribution to the selected score. For cosine similarity, show both vector norms. Sort by unrounded score in descending order, breaking ties by string ID in ascending order. Mark tied scores in the interface.

- Coverage is undefined for a query with no tokens and 0% for a query containing only unknown tokens. Return an empty result list with an explanation in both cases.
- A document with no tokens after preprocessing must be corrected before indexing. Nonempty vectors with no matching tokens score zero. Exclude zero-score documents from the results.
- The example in the paper divides by the token counts of both texts and therefore uses relative frequencies. Its scores do not apply to raw counts. Recompute the values for publication in Tokenization Lab.

## 5. Experiment protocol

The baseline batch fixes the dataset, queries, candidates, case settings, TF-IDF weighting, and cosine similarity. Only tokenization varies. Compare words, characters, fixed windows of 2, 3, 4, and 5 characters, and the 3–6 range. Users can try other combinations separately.

Compute the following metrics for each labeled query with at least one relevant candidate.

- **Recall@5** is the number of relevant documents in the first five results divided by the total number of relevant candidates for the query.
- **RR** is the reciprocal of the rank of the first relevant document in the full result list. If no relevant document appears, RR is zero.
- Empty result lists score zero on both metrics. Keep these queries in the sample. Quality metrics are unavailable for unlabeled data.

Report the arithmetic means of per-query Recall@5 and RR as overall Recall@5 and MRR, respectively. Average coverage only over queries with defined coverage. Report the sample size, number of missing values, fraction of queries without a vector, vocabulary size, and mean query token count.

Measure indexing time separately. For search timing, run one warm-up batch followed by five measured batches on the same prepared index. Report median time per query from tokenization through ranking, excluding network traffic, database writes, and visualization preparation. Record the execution environment. Timing may vary across runs.

Chart quality metrics, coverage, vocabulary size, and timing. Use a numeric n-axis only for fixed lengths. Use categorical labels when comparing all modes. Let users open a query from the comparison and inspect the ranks of relevant documents under both configurations.

## 6. Architecture and storage

- **Backend** — Python and FastAPI. The computation layer uses NumPy and SciPy sparse matrices independently of HTTP and database access. Tests use scikit-learn as a reference.
- **Frontend** — React, TypeScript, Vite, Tailwind CSS, shadcn/ui, and Apache ECharts.
- **Storage** — PostgreSQL, SQLAlchemy, and Alembic. Store versioned datasets in files, using Parquet for MIRACL. Store manifests, run settings, statuses, metrics, and per-query results in the database.
- **Deployment** — Docker Compose runs the interface, API, experiment worker, and database locally. The worker uses a PostgreSQL job queue. The application requires no external services, GPU, or neural models.

### API contract

| Method and path | Purpose |
| --- | --- |
| `GET /api/v1/datasets` | List datasets with versions, availability, and sources |
| `GET /api/v1/datasets/{id}` | Return statistics and paginated documents or queries with relevance judgments |
| `POST /api/v1/tokenize` | Return tokens, positions, and frequencies |
| `POST /api/v1/vectorize` | Return a page of the matrix and explain the selected coordinate |
| `POST /api/v1/search` | Return ranked results, coverage, and explanations for selected documents |
| `POST /api/v1/experiments` | Accept a batch and return HTTP 202 with a run ID |
| `GET /api/v1/experiments` | Return filtered, paginated run history |
| `GET /api/v1/experiments/{id}` | Return status, progress, settings, and aggregate metrics |
| `GET /api/v1/experiments/{id}/queries` | Return per-query results and details for a selected query |
| `GET /api/v1/experiments/{id}/export` | Export tables as CSV and complete results as JSON |

Every API token occurrence carries a normalized string `value` and integer `start` and `end` offsets as defined in [section 4.1](#41-tokens). Document the offset unit and half-open interval in OpenAPI. For `🙂Git` with lowercasing enabled, word mode returns `{"value":"git","start":1,"end":4}`. Highlighting must select `Git` in the original input.

React and TypeScript must account for JavaScript string indexing in UTF-16 code units. Build a code point array once per original input and slice it for each highlight, or convert the offsets to UTF-16 before using string or DOM APIs.

```ts
interface Token {
  value: string
  start: number
  end: number
}

function sourceSlices(originalText: string, tokens: readonly Token[]): string[] {
  const codePoints = Array.from(originalText)
  return tokens.map(({ start, end }) => codePoints.slice(start, end).join(""))
}
```

Interactive requests accept either a dataset version reference or temporary Sandbox texts. History stores only batches run on versioned datasets. Run states are queued, running, completed, and failed. Record the cause of each failure. A rerun creates a new run linked to the original. If the required dataset version is unavailable, block the rerun and explain why.

Each result includes the dataset ID and hash, settings, algorithm version, code revision, environment, metrics, and ranks. History is shared across the local installation. Exclude Sandbox input from request logs. Public multi-user access with isolated data is outside the scope of Tokenization Lab.

## 7. Acceptance criteria

1. For the documents “Получение доступа”, “Оформление заявки”, and “Получение заявки” and the query “Получение доступа”, word tokenization with Bag of Words yields cosine scores of 1, 0, and 0.5 in input order. Only the first and third documents appear in the results. The dot products are 2, 0, and 1.
2. Given “Для получения доступа к сервису подайте заявку” and “Сервис недоступен”, the query “доступ” has no vector in word mode. In trigram mode, all four tokens are known. Users can check how vector length affects the ranking of these two documents when they switch similarity measures.
3. Switching RU → EN → RU on the example in section 4.1 changes labels and explanations while preserving input, tokens, weights, and results. The selected language persists after a page reload.
4. Manual search works on a clean installation. After installing MIRACL RU Demo, users can run the baseline batch and inspect a change in a document's rank.
5. Saved results remain accessible after an application restart. Rerunning with the same data and algorithm version reproduces ranks and quality metrics. Exported values match the underlying values in the interface before rounding.
