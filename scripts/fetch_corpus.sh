#!/usr/bin/env bash
# Usage: scripts/fetch_corpus.sh [destination] <40-character upstream commit>
set -euo pipefail
DEST="${1:-data/corpus}"
REV="${2:-${DBT_DOCS_REVISION:-}}"
if [[ ! "$REV" =~ ^[0-9a-f]{40}$ ]]; then
  echo 'Specify a full dbt docs commit as argument 2 or DBT_DOCS_REVISION.' >&2
  exit 2
fi
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
git init -q "$TMP/docs"
git -C "$TMP/docs" remote add origin https://github.com/dbt-labs/docs.getdbt.com.git
git -C "$TMP/docs" sparse-checkout init --cone
git -C "$TMP/docs" sparse-checkout set website/docs website/snippets
git -C "$TMP/docs" fetch --depth 1 --filter=blob:none origin "$REV"
git -C "$TMP/docs" checkout --detach FETCH_HEAD
python3 -m scripts.publish_corpus "$TMP/docs/website/docs" "$DEST" "$REV" "$TMP/docs/website/snippets"
