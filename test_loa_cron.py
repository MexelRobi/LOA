import sqlite3
import threading
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from loa_cron import (
    CronScheduler,
    _connect,
    _managed_connection,
    create_cron_job,
    get_cron_job_history,
    list_cron_jobs,
    toggle_cron_job,
    update_cron_job,
)


class CronOneTimeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "cronjobs.sqlite3"
        self.path_patcher = patch(
            "loa_cron.cron_database_path",
            return_value=self.database_path,
        )
        self.path_patcher.start()

    def tearDown(self):
        self.path_patcher.stop()
        self.temp_dir.cleanup()

    def _wait_for_completion(self, job_id):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            history = get_cron_job_history(job_id)
            if history and history[0]["status"] != "running":
                return history[0]
            time.sleep(0.01)
        self.fail(f"Cronjob {job_id} did not finish in time.")

    def test_database_open_error_includes_runtime_diagnostics(self):
        with (
            patch(
                "loa_cron.sqlite3.connect",
                side_effect=sqlite3.OperationalError("unable to open database file"),
            ),
            patch(
                "loa_cron._runtime_executable_path",
                return_value=Path("/usr/local/bin/loa"),
            ),
        ):
            with self.assertRaisesRegex(
                RuntimeError, "Could not open the local cron database"
            ) as raised:
                _connect()

        message = str(raised.exception)
        self.assertIn(f"path={self.database_path}", message)
        self.assertIn("parent_details=[uid=", message)
        self.assertIn("database_details=[unavailable (", message)
        self.assertIn("euid=", message)
        self.assertIn("executable=/usr/local/bin/loa", message)

    def test_scheduler_logs_resolved_executable_path(self):
        scheduler = CronScheduler()
        with (
            patch.object(scheduler, "_run"),
            patch(
                "loa_cron._runtime_executable_path",
                return_value=Path("/usr/local/bin/loa"),
            ),
            self.assertLogs("loa_cron", level="WARNING") as logs,
        ):
            scheduler.start(lambda _job: "done")
            scheduler.stop()

        self.assertIn("executable=/usr/local/bin/loa", logs.output[0])

    def test_managed_connection_closes_after_context_exit(self):
        with _managed_connection() as connection:
            connection.execute("SELECT 1")

        with self.assertRaisesRegex(sqlite3.ProgrammingError, "closed database"):
            connection.execute("SELECT 1")

    def test_existing_database_migrates_with_recurring_defaults(self):
        with sqlite3.connect(self.database_path) as connection:
            connection.execute(
                """CREATE TABLE cron_jobs (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    schedule TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    enabled INTEGER NOT NULL,
                    created_at REAL NOT NULL,
                    next_run REAL NOT NULL
                )"""
            )
            connection.execute(
                "INSERT INTO cron_jobs VALUES (?, ?, ?, ?, 1, ?, ?)",
                ("a" * 32, "legacy", "@every 5s", "legacy action", time.time(), time.time() + 5),
            )

        job = list_cron_jobs()[0]

        self.assertFalse(job["one_time"])
        self.assertFalse(job["run_once"])
        self.assertFalse(job["completed"])
        self.assertEqual(job["action_type"], "prompt")
        self.assertTrue(job["auto_approve"])
        self.assertEqual(job["trigger_type"], "schedule")
        self.assertEqual(job["trigger_config"], {})
        self.assertEqual(job["cooldown_seconds"], 60)
        self.assertEqual(job["last_event_state"], "")

    def test_event_job_configuration_is_saved_and_updated(self):
        job = create_cron_job(
            "new downloads",
            "",
            "Review new files",
            trigger_type="folder_new_file",
            trigger_config={"path": "~/Downloads", "pattern": "*.pdf"},
            cooldown_seconds=120,
        )
        self.assertEqual(job["trigger_type"], "folder_new_file")
        self.assertEqual(job["trigger_config"], {
            "path": "~/Downloads",
            "pattern": "*.pdf",
            "operations": ["create"],
        })
        self.assertEqual(job["cooldown_seconds"], 120)

        updated = update_cron_job(
            job["id"],
            trigger_type="webhook",
            trigger_config={"event_name": "invoice_ready"},
            cooldown_seconds=10,
        )
        self.assertEqual(updated["trigger_type"], "webhook")
        self.assertEqual(updated["trigger_config"], {"event_name": "invoice_ready"})
        self.assertEqual(updated["cooldown_seconds"], 10)

    def test_folder_event_runs_for_new_matching_files_once(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "existing.txt").write_text("old")
            job = create_cron_job(
                "folder watcher",
                "",
                "Review files",
                trigger_type="folder_new_file",
                trigger_config={"path": directory, "pattern": "*.txt"},
                cooldown_seconds=0,
            )
            scheduler = CronScheduler()
            started = threading.Event()
            received = []

            def execute(event_job):
                received.append(event_job["event_data"])
                started.set()
                return "done"

            scheduler.set_executor(execute)
            scheduler._check_event_jobs(time.time())
            (folder / "new.txt").write_text("new")
            scheduler._check_event_jobs(time.time() + 1)

            self.assertTrue(started.wait(2))
            self.assertEqual(self._wait_for_completion(job["id"])["status"], "completed")
            scheduler._check_event_jobs(time.time() + 2)
            self.assertEqual(received[0]["new_files"], [str((folder / "new.txt").resolve())])
            self.assertEqual(len(received), 1)

    def test_folder_change_trigger_detects_create_modify_rename_and_delete(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            job = create_cron_job(
                "folder change watcher",
                "",
                "Review folder changes",
                trigger_type="folder_change",
                trigger_config={
                    "path": directory,
                    "pattern": "*.txt",
                    "operations": ["create", "modify", "delete", "rename"],
                },
                cooldown_seconds=0,
            )
            scheduler = CronScheduler()
            received = []
            scheduler.set_executor(lambda event_job: (received.append(event_job["event_data"]), "done")[1])
            scheduler._check_event_jobs(time.time())

            def wait_for_event_count(count):
                deadline = time.monotonic() + 2
                while len(received) < count and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertGreaterEqual(len(received), count)
                self.assertEqual(self._wait_for_completion(job["id"])["status"], "completed")

            changed_path = folder / "first.txt"
            changed_path.write_text("first")
            scheduler._check_event_jobs(time.time() + 1)
            wait_for_event_count(1)
            self.assertEqual(received[-1]["operations"], ["create"])

            changed_path.write_text("modified content")
            scheduler._check_event_jobs(time.time() + 2)
            wait_for_event_count(2)
            self.assertEqual(received[-1]["operations"], ["modify"])

            renamed_path = folder / "renamed.txt"
            changed_path.rename(renamed_path)
            scheduler._check_event_jobs(time.time() + 3)
            wait_for_event_count(3)
            self.assertEqual(received[-1]["operations"], ["rename"])
            self.assertEqual(received[-1]["renamed_files"], [{
                "from": str(changed_path.resolve()),
                "to": str(renamed_path.resolve()),
            }])

            renamed_path.unlink()
            scheduler._check_event_jobs(time.time() + 4)
            wait_for_event_count(4)
            self.assertEqual(received[-1]["operations"], ["delete"])

    def test_webhook_trigger_matches_event_name_and_deduplicates_event_id(self):
        job = create_cron_job(
            "custom webhook",
            "",
            "Handle webhook",
            trigger_type="webhook",
            trigger_config={"event_name": "custom_event"},
            cooldown_seconds=0,
        )
        scheduler = CronScheduler()
        started = threading.Event()
        scheduler.set_executor(lambda _job: (started.set(), "done")[1])

        self.assertEqual(
            scheduler.trigger_external_event(
                "custom_event",
                {"payload": "event data", "id": "event-1"},
            ),
            [job["id"]],
        )
        self.assertTrue(started.wait(2))
        self.assertEqual(self._wait_for_completion(job["id"])["status"], "completed")
        self.assertEqual(
            scheduler.trigger_external_event(
                "custom_event",
                {"payload": "event data", "id": "event-1"},
            ),
            [],
        )

    def test_create_and_update_persist_action_settings(self):
        job = create_cron_job(
            "shell task",
            "@every 5s",
            "echo ready",
            action_type="shell",
            auto_approve=False,
        )
        self.assertEqual(job["action_type"], "shell")
        self.assertFalse(job["auto_approve"])

        updated = update_cron_job(
            job["id"],
            action_type="prompt",
            auto_approve=True,
        )
        self.assertEqual(updated["action_type"], "prompt")
        self.assertTrue(updated["auto_approve"])

    def test_create_rejects_invalid_action_settings(self):
        with self.assertRaisesRegex(ValueError, "action_type"):
            create_cron_job(
                "invalid",
                "@every 5s",
                "echo ready",
                action_type="diffusion",
            )
        with self.assertRaisesRegex(ValueError, "auto_approve"):
            create_cron_job(
                "invalid",
                "@every 5s",
                "echo ready",
                auto_approve="yes",
            )

    def test_run_once_alias_is_disabled_and_retains_history_after_success(self):
        job = create_cron_job("single", "@every 5s", "do something", run_once=True)
        scheduler = CronScheduler()
        scheduler.set_executor(lambda _job: "done")

        self.assertEqual(scheduler.run_now(job["id"]), "done")

        saved_job = list_cron_jobs()[0]
        self.assertTrue(saved_job["one_time"])
        self.assertTrue(saved_job["run_once"])
        self.assertTrue(saved_job["completed"])
        self.assertFalse(saved_job["enabled"])
        self.assertEqual(get_cron_job_history(job["id"])[0]["status"], "completed")
        with self.assertRaises(ValueError):
            scheduler.run_now(job["id"])
        with self.assertRaises(ValueError):
            toggle_cron_job(job["id"], True)

    def test_one_time_job_is_consumed_after_failed_execution(self):
        job = create_cron_job("single failure", "@every 5s", "do something", one_time=True)
        scheduler = CronScheduler()

        def fail(_job):
            raise KeyError("unexpected failure")

        scheduler.set_executor(fail)
        with self.assertRaisesRegex(RuntimeError, "unexpected failure"):
            scheduler.run_now(job["id"])

        saved_job = list_cron_jobs()[0]
        self.assertTrue(saved_job["completed"])
        self.assertFalse(saved_job["enabled"])
        self.assertEqual(get_cron_job_history(job["id"])[0]["status"], "failed")


if __name__ == "__main__":
    unittest.main()
