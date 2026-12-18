# tokenization-lab
An interactive educational platform for exploring tokenization, vector representations and information retrieval.

## Run the application with Docker Compose

Start Docker, then run these commands from the repository root. Compose migrates PostgreSQL before starting FastAPI and the worker. Nginx serves the React application and proxies the API on the same origin. The first build needs internet access to install dependencies.

```bash
docker compose up -d --build --wait
curl -fsS http://127.0.0.1:8080/readyz
```

Open [Tokenization Lab](http://127.0.0.1:8080/). The app opens document search. Type a query and press Enter or select Find documents. Switch between Tokenization, Vectorization and Search without retyping. Open Datasets for the annotated collection. Datasets also offers a Custom query tab with live token previews. Select Vectorization to inspect nonzero query weights and jump to their matrix columns. Search ranks all documents in the selected version for a typed query. Open a title to read the document. Select Compare to inspect the scores of two results. For a stored MIRACL query, it ranks only judged candidates. Reloading clears the selection and preserves the interface language.

With an existing installation, keep the same external data path and Compose project. Open Datasets to check the version, then select a query and open its candidates. If no version is available, follow [MIRACL RU source files](#miracl-ru-source-files) and [import the prepared subset](#import-and-run-miracl-ru-demo). Reload after importing. The app can run offline once the images and data are present.

Use Experiments to submit the baseline or a custom batch. The run URL survives reloads. In History, select two configurations, filter by rank changes and click a query. Select a document ID to compare fresh explanations against saved ranks. Use the export links to obtain the original numeric values. To compare runs, select one completed row and click Compare on a second row.

### Local frontend development

Use Node.js 24 and npm. Start the API and worker from the repository root, then run Vite.

```bash
docker compose up -d --build --wait api worker
cd frontend
npm ci
npm run dev
```

Open the URL printed by Vite (normally http://localhost:5173). Both Vite and Nginx proxy `/api` and `/readyz`. No browser-side API URL is required.

| Variable | Default | Purpose |
| --- | --- | --- |
| FRONTEND_PORT | 8080 | Compose UI port on loopback |
| API_PORT | 8000 | Compose API port on loopback |
| API_TARGET | http://127.0.0.1:8000 | Vite proxy target, set in the shell when changing the API port |
| TOKENIZATION_LAB_DATA | ~/.local/share/tokenization-lab | External files shared by the API, worker and importer |
| CODE_REVISION | source digest | Optional revision recorded for reproducibility |

### Frontend checks

Run these commands in `frontend/`. The E2E suite expects a running application. Use `LAB_URL` to change the default http://127.0.0.1:8080 or set `LAB_BROWSER=chrome` to use an installed Google Chrome instead of downloading Chromium. Set `LAB_SHOTS` to an output directory for screenshots.

```bash
npm ci
npm run typecheck
npm run lint
npm run check
npm test
npm run build
npx playwright install chromium
npm run e2e
```

Vitest includes dictionary parity. Playwright selects the empty-installation or MIRACL scenario according to dataset availability. The two batch tests are opt-in because they create durable history entries. Run the first command with MIRACL installed and note the printed RUN_ID. Stop and start the application from the project root, then use that ID for the second test.

```bash
LAB_BATCH=1 npm run e2e -- -g 'baseline and saved'
(cd .. && docker compose stop && docker compose up -d --wait)
LAB_RERUN='<RUN_ID>' npm run e2e -- -g 'persisted run'
```

Replace `<RUN_ID>` with the UUID before executing the command. See [frontend implementation notes](docs/frontend.md) for API generation, caching and comparison behavior.

## API and storage

Open [Swagger UI](http://127.0.0.1:8000/docs) or [OpenAPI JSON](http://127.0.0.1:8000/openapi.json). The readiness endpoint returns HTTP 503 when the migrated database is unavailable. The API binds to loopback. PostgreSQL has no published host port. Use the supplied credentials only for this local setup.

Optional overrides are in [.env.example](.env.example). Set them in your shell or a local `.env` file before startup. By default the API and worker read the external data directory through a read-only mount. Only the import service needs write access. PostgreSQL stores history and manifests in the named `pgdata` volume. Use `docker compose down` to stop without deleting it. Keep the volume and the dataset directory together when backing up.

```bash
docker compose run --rm --build tests
docker compose logs -f worker
```

The test service uses temporary schemas in PostgreSQL. To run locally with uv, set `DATABASE_URL` to a SQLAlchemy `postgresql+psycopg://` URL and run `uv run alembic upgrade head` in `backend/`. Start `uv run uvicorn tokenization_lab.main:app --no-access-log` and `uv run python -m tokenization_lab.worker` in separate terminals. Set `TEST_DATABASE_URL` to a test database where the user can create schemas for integration tests.

### Query an imported dataset

For both `/api/v1/vectorize` and `/api/v1/search`, pass `source` with `dataset_id`, `version` and either `query` (temporary text) or `query_id` (stored query). Both modes use the full document vocabulary and IDF. Temporary queries have no judgments and create no history. The matrix response includes all nonzero query coordinates in `query_weights`, independent of the visible column page.

### Test temporary inputs through the API only

```bash
api=http://127.0.0.1:8000/api/v1
curl -fsS "$api/tokenize" -H 'Content-Type: application/json' \
  -d '{"text":"🙂Git и Кари́бский кризис"}'

curl -fsS "$api/vectorize" -H 'Content-Type: application/json' -d '{
  "source":{"documents":[{"id":"a","text":"Git Git Linux"},{"id":"b","text":"Linux"}],"query":"Git"},
  "cell":{"document_id":"a","token":"git"},"row_limit":2,"column_limit":10
}'

curl -fsS "$api/search" -H 'Content-Type: application/json' -d '{
  "source":{"documents":[
    {"id":"1","text":"Для получения доступа к сервису подайте заявку"},
    {"id":"2","text":"Сервис недоступен"}],"query":"доступ"},
  "tokenization":{"mode":"ngrams","min_n":3},
  "weighting":"bow","similarity":"cosine","explain_ids":["1","2"]
}'
```

Token spans use Unicode code points in the original text, with an exclusive end. Matrix offsets are zero-based. Omit `document_id` in a cell to inspect the query. A token lookup works even outside the requested page. Optional Sandbox `judgments` are an array of objects with `document_id` and binary `relevance`. Supplying this list limits ranking to its candidates. Scores never use the labels.

Temporary inputs allow 100 documents, 10,000 code points per text and 50,000 total including the query. Matrix pages allow 100 rows and 100 columns. Use `explain: false` for ranks alone. The server stores no Sandbox history and disables Uvicorn access logs in Compose. Errors expose a stable `code` and an array of `fields` for translation. A successfully processed empty search returns HTTP 200 with a reason.

## Run the backend core locally

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these commands from the repository root. uv sets up Python 3.13 and the locked development dependencies. The computation layer runs without a dataset, web server or database. PostgreSQL integration tests skip unless TEST_DATABASE_URL is set. Use the Compose test command above to run the full suite.

```bash
cd backend
uv sync --locked
uv run pytest
```

From `backend/`, run this example in a terminal. Edit `text` to try your own input.

```bash
uv run python - <<'PY'
from tokenization_lab.core.statistics import token_statistics
from tokenization_lab.core.tokenization import (
    tokenize_characters, tokenize_ngrams, tokenize_words,
)

text = "🙂Git и Linux, Git!"
for mode, tokens in [
    ("Words", tokenize_words(text)),
    ("Characters", tokenize_characters(text)),
    ("Trigrams", tokenize_ngrams(text, 3)),
]:
    print(mode)
    for t in tokens:
        print(f"  {t.value!r} [{t.start}, {t.end}) -> {text[t.start:t.end]!r}")
    print(token_statistics(tokens))
PY
```

The first word is `git` at `[1, 4)`, and its original spelling is `Git`. Use `tokenize_ngrams(text, 3, 6)` for a range or pass `lowercase=False` to any tokenizer to preserve case.

## Inspect document and query vectors

From `backend/`, build one index per tokenizer configuration. Rows follow the input document IDs. Columns follow Unicode code point order. The example converts small sparse matrices to dense arrays only for display.

```bash
uv run python - <<'PY'
from tokenization_lab.core.vectorization import build_index

index = build_index({"d1": "Git Git Linux", "d2": "Linux"})
query = index.transform_query("Git Git Python")

print("Columns:", list(index.vocabulary))
print("Rows:", index.document_ids)
print("BoW:", index.bow.toarray())
print("DF:", index.df)
print("IDF:", index.idf)
print("TF-IDF:", index.tfidf.toarray())
print("Query:", query.tfidf.toarray())
print("Coverage:", query.coverage, "Skipped:", query.skipped)
PY
```

The token `git` occurs twice in one of two documents. Its weight in both `d1` and the query is `2 × (1 + ln(3/2)) ≈ 2.81093`. The two known occurrences give coverage of 2/3. The query leaves the vocabulary unchanged. Coverage is `None` for a query with no tokens and `0.0` when all tokens are unknown.

The default tokenizer is `tokenize_words`. Pass `tokenizer=tokenize_characters` or `tokenizer=partial(tokenize_ngrams, min_n=3, max_n=6)` to `build_index` to change the configuration. Import tokenizers from `tokenization_lab.core.tokenization` and `partial` from `functools`. The index applies the same tokenizer and IDF to every query.

## Search and explain a ranking

Run this example from `backend/` to compare both similarity measures on the same trigram index.

```bash
uv run python - <<'PY'
from functools import partial
from tokenization_lab.core.search import search
from tokenization_lab.core.tokenization import tokenize_ngrams
from tokenization_lab.core.vectorization import build_index

docs = {
    "1": "Для получения доступа к сервису подайте заявку",
    "2": "Сервис недоступен",
}
index = build_index(docs, partial(tokenize_ngrams, min_n=3))
for measure in ("dot", "cosine"):
    result = search(index, "доступ", weighting="bow", similarity=measure)
    print(measure, result.coverage, result.skipped, result.reason)
    for hit in result.hits:
        detail = hit.explanation
        print(hit.rank, hit.document_id, hit.score, hit.tied)
        print("Norms", detail.query_norm, detail.document_norm)
        for term in detail.terms:
            print(term.token, term.query_weight, term.document_weight,
                  term.product, term.contribution)
PY
```

Both documents match all four trigrams. With raw counts, both dot products equal 4 and string ID breaks the tie. Cosine ranks document 2 first because its norm is smaller. Each distinct matching token contributes once using its full weight, including repeats.

The defaults are `weighting="tfidf"` and `similarity="cosine"`. Omit `candidate_ids` to search all documents. For MIRACL, pass the judged document IDs for that query as `candidate_ids` while keeping the same corpus index. An empty collection selects no documents. Relevance labels never enter scoring.

Results exclude zero scores. The `reason` field distinguishes `no_tokens`, `unknown_tokens`, `no_candidates` and `no_matches`. Use `explain=False` in batch runs to skip creating explanations without changing ranks or scores.

## MIRACL RU source files

The downloader fetches the Russian development queries, relevance judgments and all 20 compressed Russian corpus shards. It uses the [revisions pinned in the specification](SPEC.md#31-installing-miracl-ru-demo). The importer selects the first 100 queries in numeric ID order with at least one positive and one negative judgment.

On macOS or Linux, install Bash, curl, awk and either sha256sum or shasum. Allow about 2 GB for the downloads and additional space for future processing. From the repository root, run the following commands.

```bash
export TOKENIZATION_LAB_DATA="$HOME/.local/share/tokenization-lab"
bash scripts/download-miracl-ru.sh
```

The default directory is shown above. To choose another location, set `TOKENIZATION_LAB_DATA` to an absolute path outside the repository. Export it again in new shells if using a custom path.

The script compares every downloaded or cached file against the [pinned SHA-256 checksums](backend/src/tokenization_lab/miracl.sha256). If interrupted, rerun the same command. It skips valid files and downloads incomplete parts again. A successful run ends with `Verified MIRACL RU source files`.

To check the installation, run the following in the same shell.

```bash
raw="$TOKENIZATION_LAB_DATA/miracl-ru/raw"
wc -l "$raw"/*.tsv
ls "$raw"/docs-*.jsonl.gz | wc -l
du -sh "$raw"
```

Expect 1,252 query rows, 13,100 judgment rows and 20 archives. Keep the archives compressed.

### Import and run MIRACL RU Demo

Start Compose and download the files above. Run these commands from the repository root. The shell examples below use jq to read IDs.

```bash
docker compose run --rm --build import
api=http://127.0.0.1:8000/api/v1
curl -fsS "$api/datasets"
version=$(curl -fsS "$api/datasets" | jq -er '[.[] | select(.dataset_id=="miracl-ru" and .available)][0].version')
curl -fsS "$api/datasets/miracl-ru?version=$version&collection=queries&limit=1"
curl -fsS "$api/search" -H 'Content-Type: application/json' \
  -d "{\"source\":{\"dataset_id\":\"miracl-ru\",\"version\":\"$version\",\"query_id\":\"0\"}}"
```

The importer verifies raw checksums, validates references and writes `manifest.json`, `documents.parquet` and `queries.parquet` under `$TOKENIZATION_LAB_DATA/miracl-ru/<version>/`. The version is the SHA-256 of the canonical JSON representation of the selected data. The manifest includes upstream revisions, checksums and IDs. Expect 100 queries, 1,039 documents and 1,041 judgments. The API requires the exact version for stored inputs. Use the same `source` object for vectorization. To tokenize a stored text, pass `text` as an object containing `dataset_id`, `version`, `collection` and `id`.

The [MIRACL topics and judgments](https://huggingface.co/datasets/miracl/miracl) and [corpus](https://huggingface.co/datasets/miracl/miracl-corpus) dataset cards identify Apache-2.0 and describe the Wikipedia-derived passages. Review the upstream terms and attribution requirements before redistribution. Cite the source and pinned revisions when reporting results.

### Run, inspect and reproduce a batch

```bash
run=$(curl -fsS "$api/experiments" -H 'Content-Type: application/json' \
  -d "{\"dataset_id\":\"miracl-ru\",\"version\":\"$version\"}" | jq -er .id)
curl -fsS "$api/experiments/$run"
```

POST returns HTTP 202. Omit `configurations` for all seven baseline settings, or supply 1–32 configurations such as `[{"mode":"ngrams","min_n":3,"weighting":"bow","similarity":"dot"}]`. Poll until `completed` or `failed`. Progress counts calculated configurations. Each worker claims a queued row with `FOR UPDATE SKIP LOCKED` and holds a PostgreSQL session lock until publication. If the connection dies, the next worker marks the orphaned run failed with `worker_interrupted`. Partial query results are never published. A retry creates a new run.

```bash
curl -fsS "$api/experiments?status=completed&limit=10"
curl -fsS "$api/experiments/$run/queries?query_id=0"
curl -fsS "$api/experiments/$run/export" -o "$TOKENIZATION_LAB_DATA/$run.json"
curl -fsS "$api/experiments/$run/export?format=csv&table=metrics" -o "$TOKENIZATION_LAB_DATA/$run-metrics.csv"
curl -fsS "$api/experiments/$run/export?format=csv&table=queries" -o "$TOKENIZATION_LAB_DATA/$run-queries.csv"
curl -fsS "$api/experiments" -H 'Content-Type: application/json' -d "{\"rerun_of\":\"$run\"}"
```

Query pages accept `offset`, `limit`, `query_id` and a zero-based `configuration`. CSV includes unranked candidates with blank rank and score zero. JSON contains settings, execution metadata, metrics, judgments and per-query ranks. Reruns reuse the original version and settings with the currently installed code. Missing or damaged files block reruns. Execution records include the source tree digest unless `CODE_REVISION` is set. Timings can vary between runs.

Results measure **reranking judged candidates**. The index covers all distinct documents in the subset. Each query ranks only its judged candidates. Do not compare these scores to full-corpus retrieval. Recall@5 has limited value for queries with five or fewer candidates.

### Try a real query

From the repository root, run the following in the same shell. This reads one query directly from the TSV file.

```bash
uv run --project backend python - <<'PY'
import os
from pathlib import Path
from tokenization_lab.core.tokenization import tokenize_words

path = Path(os.environ["TOKENIZATION_LAB_DATA"]) / "miracl-ru/raw/topics.miracl-v1.0-ru-dev.tsv"
with path.open(encoding="utf-8") as queries:
    query_id, text = next(queries).rstrip("\n").split("\t", 1)
print(query_id, text)
print(tokenize_words(text))
PY
```

The first query contains `Кари́бский` with a separate combining acute accent (U+0301). Under [section 4.1](SPEC.md#41-tokens), normalization removes the stress mark and produces one token `карибский` at `[14, 24)`. The original slice still includes the stress mark.
