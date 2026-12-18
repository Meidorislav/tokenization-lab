#!/usr/bin/env bash
set -euo pipefail

raw="${TOKENIZATION_LAB_DATA:-$HOME/.local/share/tokenization-lab}/miracl-ru/raw"
mkdir -p "$raw"
base=https://huggingface.co/datasets/miracl
labels=5be20db9509754dadad47689368639fcec739c00
corpus=d921ec7e349ce0d28daf30b2da9da5ee698bef0d

checksums="$(dirname "$0")/../backend/src/tokenization_lab/miracl.sha256"
if command -v sha256sum >/dev/null; then
    digest=(sha256sum)
else
    digest=(shasum -a 256)
fi

validate() {
    local expected actual
    expected=$(awk -v name="$1" '$2 == name {print $1}' "$checksums")
    actual=$("${digest[@]}" "$2") || return 1
    [[ -n "$expected" && "${actual%% *}" == "$expected" ]]
}

download() {
    local file="$1" url="$2" target="$raw/$1"
    if [[ -s "$target" ]] && validate "$file" "$target"; then
        echo "Verified $file"
        return
    fi
    echo "Downloading $file"
    curl -fsSL --retry 3 "$url/$file" -o "$target.part"
    validate "$file" "$target.part" || {
        echo "Checksum mismatch for $file" >&2
        exit 1
    }
    mv "$target.part" "$target"
}

for part in topics qrels; do
    download "$part.miracl-v1.0-ru-dev.tsv" "$base/miracl/resolve/$labels/miracl-v1.0-ru/$part"
done
for i in {0..19}; do
    download "docs-$i.jsonl.gz" "$base/miracl-corpus/resolve/$corpus/miracl-corpus-v1.0-ru"
done
echo "Verified MIRACL RU source files in $raw"
