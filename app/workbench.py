"""Local workbench metadata and a bounded, offline-only evaluation subprocess."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from contextlib import ExitStack
from typing import Any

from app.config import Settings
from app.locking import BusyError, process_lock


class Workbench:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.Lock()
        self._process: subprocess.Popen[bytes] | None = None
        self._lease: ExitStack | None = None
        self._status: dict[str, object] = {"status": "idle", "error": None}

    def evaluation(self) -> dict[str, Any]:
        """Return aggregate scores only; evaluation examples can contain private text."""
        path = self.settings.eval_report_dir / "latest.json"
        if not path.exists():
            return {"available": False, "report": None}
        if path.stat().st_size > 10_000_000:
            raise ValueError("evaluation report exceeds size limit")
        data = json.loads(path.read_text())
        report = {
            k: data.get(k)
            for k in ("run_at", "k", "n_questions", "settings", "corpus_digest", "dataset_digest")
        }
        report["settings"] = {
            key: data.get("settings", {}).get(key)
            for key in (
                "embedding_provider",
                "embedding_model",
                "embedding_dim",
                "llm_provider",
                "llm_model",
            )
        }
        report["variants"] = [
            {k: item.get(k) for k in ("variant", "description", "metrics")}
            for item in data.get("variants", [])[:20]
        ]
        return {"available": True, "report": report}

    def evaluation_status(self) -> dict[str, object]:
        with self._lock:
            self._poll()
            return dict(self._status)

    def _poll(self) -> None:
        if self._process is None:
            return
        code = self._process.poll()
        if code is None:
            return
        self._status = {
            "status": "completed" if code == 0 else "failed",
            "error": None
            if code == 0
            else "Offline evaluation failed. Run make eval for diagnostics.",
        }
        self._process = None
        if self._lease is not None:
            self._lease.close()
            self._lease = None

    def start_evaluation(self) -> dict[str, object]:
        with self._lock:
            self._poll()
            if self._process is not None:
                raise BusyError("evaluation already running")
            lease = ExitStack()
            try:
                lease.enter_context(process_lock(self.settings.eval_report_dir / ".run.lock"))
                self._process = subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "eval.run_eval",
                        "--llm",
                        "fake",
                        "--embedder",
                        "hash",
                        "--corpus",
                        str(self.settings.corpus_dir.resolve()),
                        "--workdir",
                        str(self.settings.index_dir.with_name("eval_workbench").resolve()),
                        "--out",
                        str(self.settings.eval_report_dir.resolve()),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except BaseException:
                lease.close()
                raise
            self._lease = lease
            self._status = {"status": "running", "error": None, "started_at": time.time()}
            threading.Thread(
                target=self._wait_for_evaluation, args=(self._process,), daemon=True
            ).start()
            return dict(self._status)

    def _wait_for_evaluation(self, process: subprocess.Popen[bytes]) -> None:
        process.wait()
        with self._lock:
            if self._process is process:
                self._poll()

    def record_ingestion(self, summary: dict[str, Any], force: bool) -> None:
        path = self.settings.index_dir / "ingestion_runs.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        with process_lock(path.with_suffix(".lock")):
            runs = self.ingestion_runs()
            runs.insert(
                0, {"timestamp": time.time(), "mode": "full" if force else "incremental", **summary}
            )
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(runs[:20], ensure_ascii=False))
            temporary.replace(path)

    def ingestion_runs(self) -> list[dict[str, Any]]:
        path = self.settings.index_dir / "ingestion_runs.json"
        try:
            if path.stat().st_size > 1_000_000:
                return []
            value = json.loads(path.read_text())
            return value[:20] if isinstance(value, list) else []
        except (OSError, ValueError):
            return []

    def close(self) -> None:
        with self._lock:
            if self._process is not None:
                self._process.terminate()
                try:
                    self._process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self._process.kill()
                    self._process.wait(timeout=3)
                self._process = None
            if self._lease is not None:
                self._lease.close()
                self._lease = None
