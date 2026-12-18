# Tokenization Lab — Implementation plan

[SPEC.md](SPEC.md) defines the requirements and mathematical conventions. Check off each task after verifying the result. The first milestone is local search across two policy passages with a score explanation. It can be completed independently of MIRACL setup.

## 1. Set up the project

- [ ] Create `backend/`, `frontend/`, `docs/`, and `compose.yml`. Pin dependency versions. In the example environment file, point `TOKENIZATION_LAB_DATA` to a directory outside the repository and mount it in Compose.
- [ ] Start FastAPI, React, and PostgreSQL. Add API and database readiness checks, an initial Alembic migration, and a persistent database volume.
- [ ] Add a RU / EN switch and translation dictionaries. Save the language preference in the browser. Return stable API error codes so the interface can localize messages.
- [ ] Document local startup in the README. Configure CI to run Python checks, TypeScript type checks, RU / EN translation completeness checks, tests, and the frontend build.

**Verification.** From a clean clone, `docker compose up --build` starts the application. The interface receives an API response. The readiness check reports a failure when the database is unavailable.

## 2. Implement the computation layer

- [ ] Implement normalization and the three tokenizers as separate functions. Preserve original text positions and the order of repeated tokens. Test Russian text containing Git, Linux, git_config, and the mixed-script word “Gitрепозиторий” in every mode.
- [ ] Build the vocabulary and sparse Bag of Words and TF-IDF matrices. Separate index construction from query transformation.
- [ ] Implement both similarity measures, candidate selection, sorting, and token-level score explanations. Use the same calculations for interactive search and batch experiments.
- [ ] Write unit tests for the worked examples in section 7 of the specification. Compare weights and similarity scores with scikit-learn using identical tokens, vocabulary, and normalization settings.

**Verification.** For every combination of three tokenization modes, two vectorization methods, and two similarity measures, the sum of token contributions matches the score within an absolute tolerance of 1e-9 on the test data. Cover “ё”, hyphens, underscores, single letters, repetitions, punctuation, unknown words, and tied scores separately.

## 3. Build the first end-to-end search workflow

- [ ] Implement the tokenization, vectorization, and search APIs. Document request, response, and error formats in OpenAPI. Enforce limits on temporary text size and the range of n.
- [ ] Add a Sandbox with an editable example from the paper. Connect text input to the sliding window visualization, token frequencies, matrix view, and search results.
- [ ] Show the formula for the selected cell, skipped tokens, vector norms, and score contributions for two documents. Preserve input when switching modes.
- [ ] Add a browser test that switches from words to trigrams and changes the similarity measure. Use the example in section 4.1 of SPEC.md to verify that switching RU / EN preserves input, settings, and results.

**Verification.** The query “доступ” returns no results in word mode for the two passages in SPEC.md. With trigrams and Bag of Words, both documents have a dot product of 4 with the query. The shorter message has higher cosine similarity. Users can see why the order changes and reproduce the calculation by hand.

## 4. Implement MIRACL RU Demo setup

This stage can begin once the data format in section 3 of the specification is agreed upon.

- [ ] Define the schema for documents, queries, candidates, relevance judgments, and the manifest. Implement validation and checksum verification.
- [ ] Keep source data, the manifest, caches, and import output outside Git. Verify that the working tree stays clean after import.
- [ ] Import files from the directory in section 3.1 of SPEC.md. Generate Parquet files for 100 queries, validate references, and record checksums. Add the exact import command, verification steps, and source usage terms to the README.
- [ ] Add a view for relevance judgments. If MIRACL is missing, link to the setup guide and keep Sandbox available.

**Verification.** Two imports of the same revision yield identical IDs, texts, and judgments. Missing text or a missing judgment stops the import and identifies the affected ID. A document shared by several queries counts only once toward IDF. Search works offline after setup.

## 5. Run and persist experiments

- [ ] Add migrations for dataset versions, runs, configurations, and per-query results. Record exact settings, versions, and environment details.
- [ ] Implement RR, Recall@5, coverage, aggregate metrics, and timing as specified in section 5. Verify that each query has the same candidates across configurations.
- [ ] Add a PostgreSQL queue, a worker in Compose, atomic job claiming, progress tracking, and error logging. Define how interrupted jobs recover after a restart.
- [ ] Implement API support for starting runs, browsing history, inspecting detailed results, rerunning via POST with the original run ID, and exporting results. Prevent silent dataset version changes on reruns.

**Verification.** In a two-query test, the first query has two relevant documents at ranks 2 and 6. The second has one relevant candidate and an empty result list. Mean Recall@5 and MRR both equal 0.25. Verify that two workers cannot claim the same job simultaneously and that a failure midway through a batch leaves no completed result.

## 6. Add comparison and history views

- [ ] Build a form for the seven baseline configurations. Display shared settings, differences, progress, and errors.
- [ ] Create a table and charts for quality, coverage, vocabulary size, and timing. Distinguish full-corpus search from candidate reranking.
- [ ] Let users open individual queries from aggregate results, filter by rank changes, and compare two calculations on the same data.
- [ ] Add history, reruns, run comparisons, and CSV/JSON export. Highlight differences in datasets or conditions before comparing metrics.

**Verification.** Run a batch on MIRACL RU Demo, find a rank change, open its explanation, restart Compose, and rerun the experiment. Compare ranks, metrics, and exports. Assess timing separately.

## 7. Verify Tokenization Lab and prepare materials for the paper

- [ ] Write a user guide in Russian and English. Cover manual calculation without a dataset and running a batch with MIRACL.
- [ ] Follow the README from a clean clone. Complete both workflows in RU and EN. Check keyboard navigation, the clarity of labels without color, and the readability of formulas and tables.
- [ ] Run the baseline batch on MIRACL RU Demo. Save settings, versions, exports, and screenshots. Check at least one query by hand.
- [ ] Check the conclusions against measured results. Describe the limitations of frequency-based retrieval and candidate selection.

**Completion criteria.** All five acceptance scenarios in SPEC.md pass. CI passes tests for the computation layer, API, and interface. Both languages support manual search without a dataset and a reproducible batch run after MIRACL RU Demo is installed.
