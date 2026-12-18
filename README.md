# tokenization-lab
An interactive educational platform for exploring tokenization, vector representations and information retrieval.

## Run the tokenization core locally

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these commands from the repository root. uv sets up Python 3.13 and the locked development dependencies. The current backend is a Python library. You can try it without a dataset, web server, or database.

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

## MIRACL RU source files

The downloader fetches the Russian development queries, relevance judgments and all 20 compressed Russian corpus shards. It uses the [revisions pinned in the specification](SPEC.md#31-installing-miracl-ru-demo). The 100-query demo subset will be built by the importer planned for [stage 4](PLAN.md#4-implement-miracl-ru-demo-setup).

On macOS or Linux, install Bash, curl, awk and gzip. Allow about 2 GB for the downloads and additional space for future processing. From the repository root, run the following commands.

```bash
export TOKENIZATION_LAB_DATA="$HOME/.local/share/tokenization-lab"
bash scripts/download-miracl-ru.sh
```

The default directory is shown above. To choose another location, set `TOKENIZATION_LAB_DATA` to an absolute path outside the repository. Export it again in new shells if using a custom path.

The script checks TSV structure and runs `gzip -t` on each shard. If interrupted, rerun the same command. It skips valid files and downloads incomplete parts again. A successful run ends with `Verified MIRACL RU source files`.

To check the installation, run the following in the same shell.

```bash
raw="$TOKENIZATION_LAB_DATA/miracl-ru/raw"
wc -l "$raw"/*.tsv
ls "$raw"/docs-*.jsonl.gz | wc -l
du -sh "$raw"
```

Expect 1,252 query rows, 13,100 judgment rows and 20 archives. Keep the archives compressed.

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
