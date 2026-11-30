"""Transactional numpy archive with immutable readers and optional Qdrant REST search."""

from __future__ import annotations

import copy
import json
import logging
import os
import tempfile
import threading
import uuid
import zipfile
from collections.abc import Sequence
from contextlib import nullcontext, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import numpy as np

from app.locking import process_lock
from app.models import Chunk, ScoredChunk


@runtime_checkable
class VectorStore(Protocol):
    def upsert(self, chunks: Sequence[Chunk], vectors: np.ndarray) -> int: ...

    def search(
        self, vector: np.ndarray, top_k: int, doc_ids: Sequence[str] | None = None
    ) -> list[ScoredChunk]: ...

    def delete_docs(self, doc_ids: Sequence[str]) -> int: ...

    def replace_docs(
        self, doc_ids: Sequence[str], chunks: Sequence[Chunk], vectors: np.ndarray
    ) -> int: ...

    def existing_hashes(self) -> dict[str, str]: ...

    def all_chunks(self) -> list[Chunk]: ...

    def get_chunk(self, chunk_id: str) -> Chunk | None: ...

    def count(self) -> int: ...


@dataclass(frozen=True, slots=True)
class _Snapshot:
    """Vectors and their payloads, row-aligned. Never mutated once published."""

    vectors: np.ndarray
    payloads: tuple[dict[str, Any], ...]


class LocalVectorStore:
    """Numpy-backed cosine store with JSON metadata, persisted to a directory.

    Safe for concurrent readers during a write: all state lives in one immutable
    `_Snapshot`; writers build a new one (copy-on-write) and publish it with a
    single assignment, and every read works on the snapshot it grabbed first.
    Writers themselves must be serialised by the caller (the service holds a lock).
    """

    def __init__(self, path: Path, dim: int, embedding_id: str = "") -> None:
        self.path = Path(path)
        self.dim = dim
        # e.g. "openrouter:openai/text-embedding-3-small" — lets load() detect a provider switch
        self.embedding_id = embedding_id
        self._snap = _Snapshot(np.zeros((0, dim), dtype=np.float32), ())
        # set by load() when an incompatible index was set aside
        self.quarantined_reason: str | None = None
        self.quarantined_to: Path | None = None
        self.generation = ""
        self.manifest_data: dict[str, Any] = {"docs": []}
        self.fingerprint = ""
        self._disk_stamp: tuple[int, int, int] | None = None

    # -- persistence -------------------------------------------------------
    def snapshot(self) -> LocalVectorStore:
        """A reader owns one generation, including its vector and lexical inputs."""
        return copy.copy(self)

    def load(self, writer_locked: bool = False) -> None:
        archive = self.path / "index.npz"
        if not archive.exists():
            legacy_exists = any(
                (self.path / name).exists()
                for name in ("vectors.npy", "payloads.json", "manifest.json")
            )
            if legacy_exists and not self._quarantine(
                "legacy index needs the versioned ingestion pipeline",
                legacy=True,
                writer_locked=writer_locked,
            ):
                self.load(writer_locked=writer_locked)
                return
            self._snap = _Snapshot(np.zeros((0, self.dim), np.float32), ())
            self.manifest_data = {"docs": []}
            self.fingerprint = ""
            self.generation = ""
            self._disk_stamp = None
            return
        stat = archive.stat()
        stamp = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
        if stamp == self._disk_stamp:
            return
        try:
            with np.load(archive, allow_pickle=False) as data:
                vectors = data["vectors"]
                state = json.loads(data["state"].tobytes())
            if state["format"] != 2 or vectors.shape != (len(state["payloads"]), self.dim):
                raise ValueError("index is inconsistent or has an incompatible dimension")
            if state["embedding_id"] != self.embedding_id:
                raise ValueError(
                    f"index built with {state['embedding_id']!r} "
                    f"!= configured {self.embedding_id!r}"
                )
            if not np.isfinite(vectors).all():
                raise ValueError("non-finite vectors")
            ids = set()
            for payload in state["payloads"]:
                chunk = Chunk.from_payload(payload)
                if not all(
                    isinstance(getattr(chunk, k), str) and getattr(chunk, k)
                    for k in ("chunk_id", "text", "doc_id", "doc_path", "title", "section")
                ):
                    raise ValueError("invalid chunk schema")
                if chunk.chunk_id in ids:
                    raise ValueError("duplicate chunk id")
                ids.add(chunk.chunk_id)
            from app.ingestion.manifest import DocRecord

            records = state["manifest"]["docs"]
            if not isinstance(records, list):
                raise ValueError("invalid manifest")
            for record in records:
                DocRecord.from_dict(record)
            if not isinstance(state["fingerprint"], str):
                raise ValueError("invalid ingestion fingerprint")
            if not isinstance(state["generation"], str) or not state["generation"]:
                raise ValueError("missing generation")
        except (
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            EOFError,
            OSError,
            zipfile.BadZipFile,
        ) as exc:
            if not self._quarantine(
                f"unusable index: {exc}", expected_stamp=stamp, writer_locked=writer_locked
            ):
                self._disk_stamp = None
                self.load(writer_locked=writer_locked)
                return
            self._snap = _Snapshot(np.zeros((0, self.dim), np.float32), ())
            self.manifest_data = {"docs": []}
            self.fingerprint = ""
            self.generation = ""
            self._disk_stamp = None
            return
        self._snap = _Snapshot(vectors.astype(np.float32, copy=False), tuple(state["payloads"]))
        self.manifest_data = state["manifest"]
        self.fingerprint = state["fingerprint"]
        self.generation = state["generation"]
        self._disk_stamp = stamp

    def _quarantine(
        self,
        reason: str,
        legacy: bool = False,
        expected_stamp: tuple[int, int, int] | None = None,
        writer_locked: bool = False,
    ) -> bool:
        lock = self.path.with_name(self.path.name + ".lock")
        with nullcontext() if writer_locked else process_lock(lock):
            archive = self.path / "index.npz"
            # Another writer may have repaired the archive while it was being read.
            if legacy and archive.exists():
                return False
            if expected_stamp is not None:
                if not archive.exists():
                    return False
                stat = archive.stat()
                if (stat.st_ino, stat.st_mtime_ns, stat.st_size) != expected_stamp:
                    return False
            source = self.path if legacy else archive
            dest = self.path.with_name(f"{self.path.name}.stale-{uuid.uuid4().hex}")
            source.rename(dest)  # Never delete the original if preservation fails.
            self.quarantined_reason = reason
            self.quarantined_to = dest
            return True

    def save(self, generation: str | None = None) -> None:
        """One fsynced archive atomically publishes vectors, payloads and manifest."""
        self.path.mkdir(parents=True, exist_ok=True)
        generation = generation or uuid.uuid4().hex
        state = {
            "format": 2,
            "embedding_id": self.embedding_id,
            "payloads": list(self._snap.payloads),
            "manifest": self.manifest_data,
            "fingerprint": self.fingerprint,
            "generation": generation,
        }
        encoded = np.frombuffer(
            json.dumps(state, ensure_ascii=False, allow_nan=False).encode(), dtype=np.uint8
        )
        fd, name = tempfile.mkstemp(prefix=".index-", suffix=".tmp", dir=self.path)
        tmp = Path(name)
        try:
            with os.fdopen(fd, "wb") as fh:
                np.savez(fh, vectors=self._snap.vectors, state=encoded)
                fh.flush()
                os.fsync(fh.fileno())
            tmp.replace(self.path / "index.npz")
            # Publication succeeded. A directory fsync failure cannot roll back the rename.
            self.generation = generation
            self._disk_stamp = None
            try:
                directory = os.open(self.path, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            except OSError:
                logging.getLogger(__name__).warning("index published; directory fsync unavailable")
        finally:
            tmp.unlink(missing_ok=True)

    # -- writes (copy-on-write; callers serialise writers) -----------------
    def _replace(
        self, remove_doc_ids: Sequence[str], chunks: Sequence[Chunk], vectors: np.ndarray
    ) -> int:
        """Drop `remove_doc_ids`, then upsert `chunks`, publishing one new snapshot."""
        if len(chunks) != len(vectors):
            raise ValueError("chunks and vectors length mismatch")
        snap = self._snap
        targets = set(remove_doc_ids)
        keep = [i for i, p in enumerate(snap.payloads) if p["doc_id"] not in targets]
        removed = len(snap.payloads) - len(keep)

        rows = np.asarray(vectors, dtype=np.float32)
        if rows.shape != (len(chunks), self.dim) or not np.isfinite(rows).all():
            raise ValueError("invalid vector shape or non-finite values")
        merged_vecs = snap.vectors[keep]  # fancy indexing copies
        merged_payloads = [snap.payloads[i] for i in keep]
        position = {p["chunk_id"]: i for i, p in enumerate(merged_payloads)}
        base = len(merged_payloads)  # rows < base live in merged_vecs, the rest in new_vecs
        new_vecs: list[np.ndarray] = []
        for chunk, vec in zip(chunks, rows, strict=True):
            payload = chunk.to_payload()
            if chunk.chunk_id in position:
                row = position[chunk.chunk_id]
                merged_payloads[row] = payload
                if row < base:
                    merged_vecs[row] = vec
                else:
                    new_vecs[row - base] = vec
            else:
                position[chunk.chunk_id] = len(merged_payloads)
                merged_payloads.append(payload)
                new_vecs.append(vec)
        if new_vecs:
            merged_vecs = np.vstack([merged_vecs, np.vstack(new_vecs)])

        if removed or len(chunks):
            self._snap = _Snapshot(merged_vecs, tuple(merged_payloads))
        return removed

    def upsert(self, chunks: Sequence[Chunk], vectors: np.ndarray) -> int:
        self._replace((), chunks, vectors)
        return len(chunks)

    def delete_docs(self, doc_ids: Sequence[str]) -> int:
        return self._replace(doc_ids, (), np.zeros((0, self.dim), np.float32))

    def replace_docs(
        self, doc_ids: Sequence[str], chunks: Sequence[Chunk], vectors: np.ndarray
    ) -> int:
        """Atomically drop every chunk of `doc_ids` and insert `chunks`. Returns chunks written."""
        self._replace(doc_ids, chunks, vectors)
        return len(chunks)

    # -- reads -------------------------------------------------------------
    def search(
        self, vector: np.ndarray, top_k: int, doc_ids: Sequence[str] | None = None
    ) -> list[ScoredChunk]:
        snap = self._snap  # one consistent view for the whole search
        if top_k < 1 or doc_ids == [] or len(snap.payloads) == 0:
            return []
        q = np.asarray(vector, dtype=np.float32).reshape(-1)
        scores = snap.vectors @ q  # vectors are L2-normalised at embed time

        if doc_ids is not None:
            allowed = set(doc_ids)
            mask = np.array([p["doc_id"] in allowed for p in snap.payloads])
            scores = np.where(mask, scores, -np.inf)

        top_k = min(top_k, len(scores))
        idxs = np.argpartition(-scores, top_k - 1)[:top_k]
        idxs = idxs[np.argsort(-scores[idxs])]
        results = []
        for rank, idx in enumerate(idxs):
            score = float(scores[idx])
            if not np.isfinite(score):
                continue
            results.append(
                ScoredChunk(
                    chunk=Chunk.from_payload(snap.payloads[idx]),
                    score=score,
                    vector_score=score,
                    rank=rank + 1,
                )
            )
        return results

    def existing_hashes(self) -> dict[str, str]:
        """Map doc_id -> doc-level content hash (not the per-chunk hash)."""
        out: dict[str, str] = {}
        for p in self._snap.payloads:
            out[p["doc_id"]] = p.get("doc_content_hash", "")
        return out

    def all_chunks(self) -> list[Chunk]:
        return [Chunk.from_payload(p) for p in self._snap.payloads]

    def get_chunk(self, chunk_id: str) -> Chunk | None:
        for payload in self._snap.payloads:
            if payload["chunk_id"] == chunk_id:
                return Chunk.from_payload(payload)
        return None

    def count(self) -> int:
        return len(self._snap.payloads)

    def chunks_by_doc(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for p in self._snap.payloads:
            out.setdefault(p["doc_id"], []).append(p["chunk_id"])
        return out


class QdrantVectorStore(LocalVectorStore):
    """Immutable remote generations, published by the shared local archive pointer.

    Every worker must use the same index_dir on a POSIX filesystem. A staged
    collection is never queried until all points have been acknowledged. Old
    collections are retained for in-flight readers; maintenance removes them
    explicitly after draining workers.
    """

    def __init__(
        self,
        url: str,
        collection: str,
        dim: int,
        path: Path,
        embedding_id: str,
        api_key: str | None = None,
    ) -> None:
        super().__init__(path, dim, embedding_id)
        self.url = url
        self.collection = collection
        self.api_key = api_key
        self._clients: dict[str, Any] = {}
        self._client_lock = threading.Lock()

    def _client(self) -> Any:
        import httpx

        with self._client_lock:
            if "client" not in self._clients:
                headers = {"api-key": self.api_key} if self.api_key else {}
                self._clients["client"] = httpx.Client(
                    base_url=self.url, headers=headers, timeout=10
                )
            return self._clients["client"]

    def _request(self, method: str, route: str, body: dict[str, Any] | None = None) -> Any:
        from app.locking import remaining_seconds

        with self._client().stream(
            method, route, json=body, timeout=min(10, remaining_seconds())
        ) as response:
            response.raise_for_status()
            data = bytearray()
            for part in response.iter_bytes():
                remaining_seconds()
                data.extend(part)
                if len(data) > 16 * 1024 * 1024:
                    raise ValueError("Qdrant response exceeds size limit")
            return json.loads(data)["result"]

    def remote_count(self) -> int:
        result = self._request(
            "POST",
            f"/collections/{self._collection_for(self.generation)}/points/count",
            {"exact": True},
        )
        return int(result["count"])

    def _collection_for(self, generation: str) -> str:
        import hashlib

        identity = hashlib.sha256(self.embedding_id.encode()).hexdigest()[:12]
        return f"{self.collection}_{identity}_{generation}"

    def save(self, generation: str | None = None) -> None:
        from app.locking import remaining_seconds

        generation = generation or uuid.uuid4().hex
        name = self._collection_for(generation)
        route = f"/collections/{name}"
        self._request("PUT", route, {"vectors": {"size": self.dim, "distance": "Cosine"}})
        try:
            for start in range(0, self.count(), 64):
                remaining_seconds()
                points = [
                    {"id": _stable_point_id(p["chunk_id"]), "vector": v.tolist(), "payload": p}
                    for p, v in zip(
                        self._snap.payloads[start : start + 64],
                        self._snap.vectors[start : start + 64],
                        strict=True,
                    )
                ]
                self._request("PUT", route + "/points?wait=true", {"points": points})
            result = self._request("POST", route + "/points/count", {"exact": True})
            if result["count"] != self.count():
                raise RuntimeError("Qdrant upload count mismatch")
            super().save(generation)
        except Exception:
            if self.generation != generation:
                # Preserve the original exception if remote cleanup is unavailable.
                with suppress(Exception):
                    self._request("DELETE", route)
            raise

    def search(
        self, vector: np.ndarray, top_k: int, doc_ids: Sequence[str] | None = None
    ) -> list[ScoredChunk]:
        if not self.generation or top_k < 1 or doc_ids == []:
            return []
        body: dict[str, Any] = {
            "query": np.asarray(vector).tolist(),
            "limit": top_k,
            "with_payload": True,
        }
        if doc_ids is not None:
            body["filter"] = {"must": [{"key": "doc_id", "match": {"any": list(doc_ids)}}]}
        result = self._request(
            "POST", f"/collections/{self._collection_for(self.generation)}/points/query", body
        )
        return [
            ScoredChunk(
                chunk=Chunk.from_payload(hit["payload"]),
                score=float(hit["score"]),
                vector_score=float(hit["score"]),
                rank=i + 1,
            )
            for i, hit in enumerate(result["points"])
        ]

    def close(self) -> None:
        if "client" in self._clients:
            self._clients["client"].close()


def _stable_point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))
