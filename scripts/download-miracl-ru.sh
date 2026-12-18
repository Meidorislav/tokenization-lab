#!/usr/bin/env bash
set -euo pipefail

raw="${TOKENIZATION_LAB_DATA:-$HOME/.local/share/tokenization-lab}/miracl-ru/raw"
mkdir -p "$raw"
base=https://huggingface.co/datasets/miracl
labels=5be20db9509754dadad47689368639fcec739c00
corpus=d921ec7e349ce0d28daf30b2da9da5ee698bef0d

validate() {
    case "$1" in
        topics.*) awk -F '\t' 'NF < 2 {exit 1} END {if (!NR) exit 1}' "$2" ;;
        qrels.*) awk -F '\t' 'NF != 4 {exit 1} END {if (!NR) exit 1}' "$2" ;;
        docs-*) gzip -t "$2" ;;
    esac
}

download() {
    local file="$1" url="$2" target="$raw/$1"
    if [[ -s "$target" ]] && validate "$file" "$target"; then
        echo "Verified $file"
        return
    fi
    echo "Downloading $file"
    curl -fsSL --retry 3 "$url/$file" -o "$target.part"
    validate "$file" "$target.part"
    mv "$target.part" "$target"
}

for part in topics qrels; do
    download "$part.miracl-v1.0-ru-dev.tsv" "$base/miracl/resolve/$labels/miracl-v1.0-ru/$part"
done
for i in {0..19}; do
    download "docs-$i.jsonl.gz" "$base/miracl-corpus/resolve/$corpus/miracl-corpus-v1.0-ru"
done
echo "Verified MIRACL RU source files in $raw"
