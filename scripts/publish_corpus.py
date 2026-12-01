"""Publish a clean corpus snapshot with rollback and the ingestion corpus lock."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

from app.locking import process_lock


def publish(source: Path, destination: Path, revision: str, snippets: Path | None = None) -> None:
    if not source.is_dir() or not any(source.rglob("*.md")):
        raise ValueError("downloaded corpus is empty")
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".corpus-", dir=destination.parent))
    backup = destination.with_name(f".{destination.name}-old-{uuid.uuid4().hex}")
    try:
        shutil.copytree(source, staging, dirs_exist_ok=True)
        if snippets is not None:
            shutil.copytree(snippets, staging / ".snippets", symlinks=True)
        (staging / ".source.json").write_text(json.dumps({"revision": revision}))
        with process_lock(destination.with_name(destination.name + ".lock")):
            if destination.exists():
                destination.rename(backup)
            try:
                staging.rename(destination)
            except OSError:
                if backup.exists():
                    backup.rename(destination)
                raise
            if backup.exists():
                shutil.rmtree(backup)
    finally:
        if staging.exists():
            shutil.rmtree(staging)


if __name__ == "__main__":
    publish(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        sys.argv[3],
        Path(sys.argv[4]) if len(sys.argv) > 4 else None,
    )
