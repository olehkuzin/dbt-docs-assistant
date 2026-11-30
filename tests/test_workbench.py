"""Workbench jobs use deterministic providers and keep the active index isolated."""

from unittest.mock import Mock, patch

import pytest
from app.locking import BusyError
from app.workbench import Workbench


def test_evaluation_job_is_offline_and_releases_its_lease(settings):
    workbench = Workbench(settings)
    process = Mock()
    process.poll.return_value = None
    with patch("app.workbench.subprocess.Popen", return_value=process) as start:
        assert workbench.start_evaluation()["status"] == "running"
        with pytest.raises(BusyError):
            workbench.start_evaluation()
    command = start.call_args.args[0]
    assert command[command.index("--llm") + 1] == "fake"
    assert command[command.index("--embedder") + 1] == "hash"
    assert str(settings.index_dir) != command[command.index("--workdir") + 1]
    process.poll.return_value = 0
    assert workbench.evaluation_status()["status"] == "completed"
    assert workbench._lease is None


def test_job_start_failure_does_not_leave_lock_held(settings):
    workbench = Workbench(settings)
    with patch("app.workbench.subprocess.Popen", side_effect=OSError), pytest.raises(OSError):
        workbench.start_evaluation()
    process = Mock()
    process.poll.return_value = None
    with patch("app.workbench.subprocess.Popen", return_value=process):
        assert workbench.start_evaluation()["status"] == "running"
    workbench.close()
    process.terminate.assert_called_once()


def test_ingestion_history_is_durable_and_bounded(settings):
    workbench = Workbench(settings)
    for i in range(25):
        workbench.record_ingestion({"docs_changed": i}, force=False)
    runs = Workbench(settings).ingestion_runs()
    assert len(runs) == 20 and runs[0]["docs_changed"] == 24
