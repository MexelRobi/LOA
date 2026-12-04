"""Local persisted cron/interval jobs, scheduled within the LOA web process."""

from __future__ import annotations

import sqlite3
import logging
import fnmatch
import json
import os
import re
import stat
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterator

import httpx
import ollama
from ddgs.exceptions import DDGSException

from loa_runtime import resolve_executable_path


_INTERVAL_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}
_TRIGGER_TYPES = {
    "schedule",
    "folder_new_file",
    "folder_change",
    "device_connected",
    "webhook",
}
_FOLDER_OPERATIONS = {"create", "modify", "delete", "rename"}
_SCHEDULED_ACTION = Callable[[dict[str, Any]], str]


def _runtime_executable_path() -> Path:
    return resolve_executable_path(
        compiled=getattr(sys, "frozen", False) or "__compiled__" in globals()
    )


def cron_database_path() -> Path:
    from loa_storage import config_file_path

    return config_file_path().parent / "cronjobs.sqlite3"


def _filesystem_details(path: Path) -> str:
    try:
        details = path.stat()
    except OSError as error:
        return f"unavailable ({error})"
    return (
        f"uid={details.st_uid} gid={details.st_gid} "
        f"mode={stat.S_IMODE(details.st_mode):04o}"
    )


def _connect() -> sqlite3.Connection:
    path = cron_database_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.parent.chmod(0o700)
        connection = sqlite3.connect(path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute(
            """CREATE TABLE IF NOT EXISTS cron_jobs (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                schedule TEXT NOT NULL,
                payload TEXT NOT NULL,
                enabled INTEGER NOT NULL,
                created_at REAL NOT NULL,
                next_run REAL NOT NULL,
                one_time INTEGER NOT NULL DEFAULT 0,
                completed INTEGER NOT NULL DEFAULT 0,
                action_type TEXT NOT NULL DEFAULT 'prompt',
                auto_approve INTEGER NOT NULL DEFAULT 1
            )"""
        )
        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(cron_jobs)")
        }
        if "one_time" not in columns:
            connection.execute(
                "ALTER TABLE cron_jobs ADD COLUMN one_time INTEGER NOT NULL DEFAULT 0"
            )
        if "completed" not in columns:
            connection.execute(
                "ALTER TABLE cron_jobs ADD COLUMN completed INTEGER NOT NULL DEFAULT 0"
            )
        if "action_type" not in columns:
            connection.execute(
                "ALTER TABLE cron_jobs ADD COLUMN action_type TEXT NOT NULL DEFAULT 'prompt'"
            )
        if "auto_approve" not in columns:
            connection.execute(
                "ALTER TABLE cron_jobs ADD COLUMN auto_approve INTEGER NOT NULL DEFAULT 1"
            )
        for column, declaration in (
            ("trigger_type", "TEXT NOT NULL DEFAULT 'schedule'"),
            ("trigger_config", "TEXT NOT NULL DEFAULT '{}'"),
            ("cooldown_seconds", "INTEGER NOT NULL DEFAULT 60"),
            ("last_event_state", "TEXT NOT NULL DEFAULT ''"),
        ):
            if column not in columns:
                connection.execute(
                    f"ALTER TABLE cron_jobs ADD COLUMN {column} {declaration}"
                )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS cron_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                started_at REAL NOT NULL,
                finished_at REAL,
                status TEXT NOT NULL,
                output TEXT NOT NULL DEFAULT ''
            )"""
        )
        path.chmod(0o600)
        return connection
    except sqlite3.Error as error:
        details = (
            f"path={path} parent_details=[{_filesystem_details(path.parent)}] "
            f"database_details=[{_filesystem_details(path)}] "
            f"pid={os.getpid()} uid={os.getuid()} euid={os.geteuid()} "
            f"HOME={os.environ.get('HOME')!r} executable={_runtime_executable_path()}"
        )
        raise RuntimeError(
            f"Could not open the local cron database ({details}): {error}"
        ) from error


@contextmanager
def _managed_connection() -> Iterator[sqlite3.Connection]:
    connection = _connect()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def validate_schedule(schedule: str) -> str:
    if not isinstance(schedule, str):
        raise ValueError("Cron schedule must be text.")
    schedule = schedule.strip()
    if schedule.startswith("@every "):
        value = schedule[7:].strip().lower()
        if len(value) < 2 or not value[:-1].isdigit() or value[-1] not in _INTERVAL_UNITS:
            raise ValueError("Intervals use @every followed by a number and s, m, h, or d.")
        duration = int(value[:-1]) * _INTERVAL_UNITS[value[-1]]
        if not 5 <= duration <= 31_536_000:
            raise ValueError("Intervals must be between 5 seconds and 365 days.")
        return f"@every {value}"
    fields = schedule.split()
    if len(fields) != 5:
        raise ValueError("Use a five-field cron expression or an interval such as @every 15m.")
    ranges = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))
    for field, bounds in zip(fields, ranges):
        _parse_cron_field(field, *bounds)
    return " ".join(fields)


def _parse_cron_field(field: str, minimum: int, maximum: int) -> set[int]:
    values: set[int] = set()
    for component in field.split(","):
        base, separator, step_text = component.partition("/")
        if separator:
            if not step_text.isdigit() or int(step_text) < 1:
                raise ValueError("Cron step values must be positive integers.")
            step = int(step_text)
        else:
            step = 1
        if base == "*":
            start, end = minimum, maximum
        elif "-" in base:
            pieces = base.split("-", 1)
            if not all(piece.isdigit() for piece in pieces):
                raise ValueError("Cron fields must use numeric values and ranges.")
            start, end = map(int, pieces)
            if start > end:
                raise ValueError("Cron ranges must be ascending.")
        elif base.isdigit():
            start = int(base)
            end = maximum if separator else start
        else:
            raise ValueError("Cron fields must use *, numbers, ranges, lists, and steps.")
        if start < minimum or end > maximum:
            raise ValueError(f"Cron value must be between {minimum} and {maximum}.")
        values.update(range(start, end + 1, step))
    if not values:
        raise ValueError("Cron field must match at least one value.")
    return values


def _cron_matches(schedule: str, moment: datetime) -> bool:
    fields = schedule.split()
    values = [
        _parse_cron_field(field, *bounds)
        for field, bounds in zip(fields, ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7)))
    ]
    weekday = (moment.weekday() + 1) % 7
    day_match = moment.day in values[2]
    weekday_match = weekday in values[4] or (weekday == 0 and 7 in values[4])
    if fields[2] == "*" or fields[4] == "*":
        calendar_match = day_match and weekday_match
    else:
        calendar_match = day_match or weekday_match
    return (
        moment.minute in values[0]
        and moment.hour in values[1]
        and moment.month in values[3]
        and calendar_match
    )


def _next_run(schedule: str, now: float | None = None) -> float:
    now = time.time() if now is None else now
    if schedule.startswith("@every "):
        value = schedule[7:]
        return now + int(value[:-1]) * _INTERVAL_UNITS[value[-1]]
    moment = datetime.fromtimestamp(now).replace(second=0, microsecond=0)
    for _ in range(527_040):
        moment = moment.replace(second=0, microsecond=0)
        moment = datetime.fromtimestamp(moment.timestamp() + 60)
        if _cron_matches(schedule, moment):
            return moment.timestamp()
    raise ValueError("Cron expression has no scheduled time within the next year.")


def _job(row: sqlite3.Row) -> dict[str, Any]:
    one_time = bool(row["one_time"])
    try:
        trigger_config = json.loads(row["trigger_config"])
    except (TypeError, json.JSONDecodeError):
        trigger_config = {}
    return {
        "id": row["id"],
        "name": row["name"],
        "schedule": row["schedule"],
        "payload": row["payload"],
        "enabled": bool(row["enabled"]),
        "created_at": datetime.fromtimestamp(row["created_at"]).astimezone().isoformat(timespec="seconds"),
        "next_run_at": datetime.fromtimestamp(row["next_run"]).astimezone().isoformat(timespec="seconds")
        if row["enabled"] else None,
        "one_time": one_time,
        "run_once": one_time,
        "completed": bool(row["completed"]),
        "action_type": row["action_type"],
        "auto_approve": bool(row["auto_approve"]),
        "trigger_type": row["trigger_type"],
        "trigger_config": trigger_config,
        "cooldown_seconds": row["cooldown_seconds"],
        "last_event_state": row["last_event_state"],
    }


def list_cron_jobs() -> list[dict[str, Any]]:
    try:
        with _managed_connection() as connection:
            rows = connection.execute(
                "SELECT * FROM cron_jobs ORDER BY enabled DESC, next_run ASC, name COLLATE NOCASE"
            ).fetchall()
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not list scheduled jobs: {error}") from error
    return [_job(row) for row in rows]


def _normalize_one_time(
    one_time: bool | None,
    run_once: bool | None,
) -> bool | None:
    if one_time is not None and not isinstance(one_time, bool):
        raise ValueError("Cronjob one_time must be a boolean.")
    if run_once is not None and not isinstance(run_once, bool):
        raise ValueError("Cronjob run_once must be a boolean.")
    if one_time is not None and run_once is not None and one_time != run_once:
        raise ValueError("Cronjob one_time and run_once values must agree.")
    return one_time if one_time is not None else run_once


def _validate_action_settings(action_type: str, auto_approve: bool) -> None:
    if not isinstance(action_type, str) or action_type not in {"prompt", "shell"}:
        raise ValueError("Cronjob action_type must be prompt or shell.")
    if not isinstance(auto_approve, bool):
        raise ValueError("Cronjob auto_approve must be a boolean.")


def _normalize_trigger(
    trigger_type: str,
    trigger_config: dict[str, Any] | str | None,
    cooldown_seconds: int,
) -> tuple[str, dict[str, Any], int]:
    if not isinstance(trigger_type, str) or trigger_type not in _TRIGGER_TYPES:
        raise ValueError("Cronjob trigger_type is not supported.")
    if isinstance(trigger_config, str):
        try:
            trigger_config = json.loads(trigger_config)
        except json.JSONDecodeError as error:
            raise ValueError("Cronjob trigger_config must be valid JSON.") from error
    if trigger_config is None:
        trigger_config = {}
    if not isinstance(trigger_config, dict):
        raise ValueError("Cronjob trigger_config must be an object.")
    if (
        not isinstance(cooldown_seconds, int)
        or isinstance(cooldown_seconds, bool)
        or not 0 <= cooldown_seconds <= 31_536_000
    ):
        raise ValueError("Cronjob cooldown_seconds must be an integer from 0 to 31536000.")
    defaults: dict[str, dict[str, Any]] = {
        "schedule": {},
        "folder_new_file": {"path": "~/Downloads", "pattern": "*"},
        "folder_change": {
            "path": "~/Downloads",
            "pattern": "*",
            "operations": ["create", "modify", "delete", "rename"],
        },
        "device_connected": {"match": "iPhone"},
        "webhook": {"event_name": "custom_event"},
    }
    config = defaults[trigger_type] | trigger_config
    required_keys = {
        "schedule": (),
        "folder_new_file": ("path", "pattern"),
        "folder_change": ("path", "pattern"),
        "device_connected": ("match",),
        "webhook": ("event_name",),
    }[trigger_type]
    normalized: dict[str, Any] = {}
    for key in required_keys:
        value = config.get(key)
        if not isinstance(value, str):
            raise ValueError(f"Cronjob trigger_config.{key} must be text.")
        if key in {"path", "pattern", "match", "event_name"} and not value.strip():
            raise ValueError(f"Cronjob trigger_config.{key} must not be empty.")
        if key == "event_name" and not re.fullmatch(
            r"[A-Za-z0-9_.-]{1,80}", value.strip()
        ):
            raise ValueError(
                "Cronjob webhook event_name must use 1 to 80 letters, numbers, "
                "dots, underscores, or hyphens."
            )
        normalized[key] = value.strip() if key != "contains" else value
    if trigger_type in {"folder_new_file", "folder_change"}:
        operations = config.get("operations")
        if operations is None:
            operations = ["create"] if trigger_type == "folder_new_file" else [
                "create", "modify", "delete", "rename"
            ]
        if (
            not isinstance(operations, list)
            or not operations
            or any(
                not isinstance(operation, str)
                or operation not in _FOLDER_OPERATIONS
                for operation in operations
            )
        ):
            raise ValueError(
                "Folder trigger operations must be a non-empty list of create, "
                "modify, delete, or rename."
            )
        normalized["operations"] = sorted(set(operations))
    return trigger_type, normalized, cooldown_seconds


def _last_event_time(state: dict[str, Any]) -> float:
    try:
        value = float(state.get("last_fired", 0))
    except (TypeError, ValueError):
        return 0
    return value if value >= 0 else 0


def create_cron_job(
    name: str,
    schedule: str | None,
    payload: str,
    one_time: bool | None = None,
    run_once: bool | None = None,
    action_type: str = "prompt",
    auto_approve: bool = True,
    trigger_type: str = "schedule",
    trigger_config: dict[str, Any] | str | None = None,
    cooldown_seconds: int = 60,
) -> dict[str, Any]:
    if not isinstance(name, str) or not isinstance(payload, str):
        raise ValueError("Cronjob name and action must be text.")
    name = name.strip()
    payload = payload.strip()
    if trigger_type == "schedule":
        schedule = validate_schedule(schedule if isinstance(schedule, str) else "")
    else:
        schedule = validate_schedule(schedule) if isinstance(schedule, str) and schedule.strip() else "@every 1h"
    one_time = _normalize_one_time(one_time, run_once) or False
    _validate_action_settings(action_type, auto_approve)
    trigger_type, trigger_config, cooldown_seconds = _normalize_trigger(
        trigger_type, trigger_config, cooldown_seconds
    )
    if not name or len(name) > 80:
        raise ValueError("Cronjob name must contain 1 to 80 characters.")
    if not payload or len(payload) > 4000:
        raise ValueError("Cronjob action must contain 1 to 4,000 characters.")
    now = time.time()
    job_id = uuid.uuid4().hex
    try:
        with _managed_connection() as connection:
            connection.execute(
                """INSERT INTO cron_jobs
                (id, name, schedule, payload, enabled, created_at, next_run, one_time,
                 completed, action_type, auto_approve, trigger_type, trigger_config,
                 cooldown_seconds, last_event_state)
                VALUES (?, ?, ?, ?, 1, ?, ?, ?, 0, ?, ?, ?, ?, ?, '')""",
                (
                    job_id,
                    name,
                    schedule,
                    payload,
                    now,
                    _next_run(schedule, now),
                    int(one_time),
                    action_type,
                    int(auto_approve),
                    trigger_type,
                    json.dumps(trigger_config, ensure_ascii=False),
                    cooldown_seconds,
                ),
            )
            row = connection.execute("SELECT * FROM cron_jobs WHERE id = ?", (job_id,)).fetchone()
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not create scheduled job: {error}") from error
    return _job(row)


def update_cron_job(
    job_id: str,
    name: str | None = None,
    schedule: str | None = None,
    payload: str | None = None,
    one_time: bool | None = None,
    run_once: bool | None = None,
    action_type: str | None = None,
    auto_approve: bool | None = None,
    trigger_type: str | None = None,
    trigger_config: dict[str, Any] | str | None = None,
    cooldown_seconds: int | None = None,
) -> dict[str, Any]:
    if any(value is not None and not isinstance(value, str) for value in (name, schedule, payload)):
        raise ValueError("Cronjob name, schedule, and action must be text.")
    job = _get_job_row(job_id)
    new_name = (name if name is not None else job["name"]).strip()
    new_trigger_type = trigger_type if trigger_type is not None else job["trigger_type"]
    new_schedule = (
        validate_schedule(schedule if schedule is not None else job["schedule"])
        if new_trigger_type == "schedule"
        else (
            validate_schedule(schedule)
            if isinstance(schedule, str) and schedule.strip()
            else job["schedule"]
        )
    )
    new_payload = (payload if payload is not None else job["payload"]).strip()
    new_action_type = action_type if action_type is not None else job["action_type"]
    new_auto_approve = (
        auto_approve if auto_approve is not None else bool(job["auto_approve"])
    )
    _validate_action_settings(new_action_type, new_auto_approve)
    saved_config = job["trigger_config"]
    try:
        saved_config = json.loads(saved_config)
    except (TypeError, json.JSONDecodeError):
        saved_config = {}
    new_trigger_type, new_trigger_config, new_cooldown_seconds = _normalize_trigger(
        new_trigger_type,
        trigger_config if trigger_config is not None else saved_config,
        cooldown_seconds if cooldown_seconds is not None else job["cooldown_seconds"],
    )
    requested_one_time = _normalize_one_time(one_time, run_once)
    new_one_time = (
        bool(job["one_time"])
        if requested_one_time is None
        else requested_one_time
    )
    new_completed = bool(job["completed"]) if new_one_time else False
    if not new_name or len(new_name) > 80:
        raise ValueError("Cronjob name must contain 1 to 80 characters.")
    if not new_payload or len(new_payload) > 4000:
        raise ValueError("Cronjob action must contain 1 to 4,000 characters.")
    now = time.time()
    next_run = _next_run(new_schedule, now) if job["enabled"] else job["next_run"]
    try:
        with _managed_connection() as connection:
            connection.execute(
                """UPDATE cron_jobs
                SET name=?, schedule=?, payload=?, next_run=?, one_time=?, completed=?,
                    action_type=?, auto_approve=?, trigger_type=?, trigger_config=?,
                    cooldown_seconds=?,
                    last_event_state=CASE
                        WHEN trigger_type != ? OR trigger_config != ? THEN ''
                        ELSE last_event_state
                    END
                WHERE id=?""",
                (
                    new_name,
                    new_schedule,
                    new_payload,
                    next_run,
                    int(new_one_time),
                    int(new_completed),
                    new_action_type,
                    int(new_auto_approve),
                    new_trigger_type,
                    json.dumps(new_trigger_config, ensure_ascii=False),
                    new_cooldown_seconds,
                    new_trigger_type,
                    json.dumps(new_trigger_config, ensure_ascii=False),
                    job_id,
                ),
            )
            row = connection.execute("SELECT * FROM cron_jobs WHERE id=?", (job_id,)).fetchone()
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not update scheduled job {job_id}: {error}") from error
    return _job(row)


def toggle_cron_job(job_id: str, enabled: bool) -> dict[str, Any]:
    if not isinstance(enabled, bool):
        raise ValueError("Cronjob enabled state must be a boolean.")
    job = _get_job_row(job_id)
    if enabled and bool(job["one_time"]) and bool(job["completed"]):
        raise ValueError("A completed one-time cronjob cannot be enabled again.")
    next_run = _next_run(job["schedule"]) if enabled else job["next_run"]
    try:
        with _managed_connection() as connection:
            connection.execute(
                "UPDATE cron_jobs SET enabled=?, next_run=? WHERE id=?",
                (int(enabled), next_run, job_id),
            )
            row = connection.execute("SELECT * FROM cron_jobs WHERE id=?", (job_id,)).fetchone()
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not toggle scheduled job {job_id}: {error}") from error
    return _job(row)


def delete_cron_job(job_id: str) -> None:
    _get_job_row(job_id)
    try:
        with _managed_connection() as connection:
            connection.execute("DELETE FROM cron_jobs WHERE id=?", (job_id,))
            connection.execute("DELETE FROM cron_history WHERE job_id=?", (job_id,))
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not delete scheduled job {job_id}: {error}") from error


def get_cron_job_history(job_id: str, limit: int = 20) -> list[dict[str, Any]]:
    _get_job_row(job_id)
    try:
        with _managed_connection() as connection:
            rows = connection.execute(
                """SELECT * FROM cron_history WHERE job_id=?
                ORDER BY started_at DESC LIMIT ?""",
                (job_id, min(max(limit, 1), 100)),
            ).fetchall()
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not read cronjob history: {error}") from error
    return [
        {
            "started_at": datetime.fromtimestamp(row["started_at"]).astimezone().isoformat(timespec="seconds"),
            "finished_at": datetime.fromtimestamp(row["finished_at"]).astimezone().isoformat(timespec="seconds")
            if row["finished_at"] else None,
            "status": row["status"],
            "output": row["output"],
        }
        for row in rows
    ]


def _get_job_row(job_id: str) -> sqlite3.Row:
    if not isinstance(job_id, str) or not re.fullmatch(r"[a-f0-9]{32}", job_id):
        raise ValueError("Invalid cronjob id.")
    try:
        with _managed_connection() as connection:
            row = connection.execute("SELECT * FROM cron_jobs WHERE id=?", (job_id,)).fetchone()
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not load cronjob {job_id}: {error}") from error
    if row is None:
        raise ValueError(f"Cronjob not found: {job_id}")
    return row


def _connected_device_names() -> list[str]:
    if sys.platform != "darwin":
        return []
    names: list[str] = []
    for command in (["ioreg", "-p", "IOUSB", "-l", "-w", "0"], ["arp", "-a"]):
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            logging.getLogger(__name__).exception(
                "Could not read connected device names using %s.", command[0]
            )
            continue
        if result.returncode == 0:
            names.extend(line.strip() for line in result.stdout.splitlines() if line.strip())
    return names


class CronScheduler:
    """Run persisted jobs in a daemon thread owned by one LOA server process."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._event_lock = threading.Lock()
        self._active: set[str] = set()
        self._executor: _SCHEDULED_ACTION | None = None

    def start(self, executor: _SCHEDULED_ACTION) -> None:
        with self._lock:
            self._executor = executor
            if self._thread and self._thread.is_alive():
                return
            logging.getLogger(__name__).warning(
                "Starting cron scheduler: database=%s pid=%s uid=%s euid=%s "
                "HOME=%r executable=%s",
                cron_database_path(),
                os.getpid(),
                os.getuid(),
                os.geteuid(),
                os.environ.get("HOME"),
                _runtime_executable_path(),
            )
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="loa-cron", daemon=True)
            self._thread.start()

    def set_executor(self, executor: _SCHEDULED_ACTION) -> None:
        with self._lock:
            self._executor = executor

    def stop(self, timeout: float = 3) -> None:
        self._stop.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=timeout)

    def run_now(self, job_id: str) -> str:
        row = _get_job_row(job_id)
        job = _job(row)
        if job["one_time"] and job["completed"]:
            raise ValueError("This one-time cronjob has already completed.")
        with self._lock:
            if job_id in self._active:
                raise ValueError("This cronjob is already running.")
            self._active.add(job_id)
        try:
            return self._execute(job)
        finally:
            with self._lock:
                self._active.discard(job_id)

    def _run(self) -> None:
        next_event_check = time.monotonic()
        while not self._stop.wait(1):
            now = time.time()
            try:
                with _managed_connection() as connection:
                    due = connection.execute(
                        """SELECT * FROM cron_jobs
                        WHERE enabled=1 AND trigger_type='schedule' AND next_run<=?""",
                        (now,),
                    ).fetchall()
                    for row in due:
                        with self._lock:
                            if row["id"] in self._active:
                                continue
                            self._active.add(row["id"])
                        try:
                            connection.execute(
                                "UPDATE cron_jobs SET next_run=? WHERE id=?",
                                (_next_run(row["schedule"], now), row["id"]),
                            )
                        except (sqlite3.Error, RuntimeError, ValueError):
                            with self._lock:
                                self._active.discard(row["id"])
                            raise
                        job = _job(row)
                        threading.Thread(
                            target=self._execute_and_release,
                            args=(job,),
                            name=f"loa-cron-{row['id'][:8]}",
                            daemon=True,
                        ).start()
                if time.monotonic() >= next_event_check:
                    self._check_event_jobs(now)
                    next_event_check = time.monotonic() + 5
            except (OSError, RuntimeError, sqlite3.Error, ValueError):
                logging.getLogger(__name__).exception("Cron scheduler polling failed.")
                self._stop.wait(5)

    @staticmethod
    def _event_state(row: sqlite3.Row) -> dict[str, Any]:
        try:
            state = json.loads(row["last_event_state"] or "{}")
        except (TypeError, json.JSONDecodeError):
            return {}
        return state if isinstance(state, dict) else {}

    @staticmethod
    def _config(row: sqlite3.Row) -> dict[str, Any]:
        try:
            config = json.loads(row["trigger_config"])
        except (TypeError, json.JSONDecodeError):
            return {}
        return config if isinstance(config, dict) else {}

    def _check_event_jobs(self, now: float) -> None:
        with _managed_connection() as connection:
            rows = connection.execute(
                "SELECT * FROM cron_jobs WHERE enabled=1 AND trigger_type!='schedule'"
            ).fetchall()
        connected_names: list[str] | None = None
        if any(row["trigger_type"] == "device_connected" for row in rows):
            connected_names = _connected_device_names()
        for row in rows:
            trigger_type = row["trigger_type"]
            if trigger_type in {"folder_new_file", "folder_change"}:
                self._check_folder_job(row, now)
            elif trigger_type == "device_connected":
                self._check_device_job(row, now, connected_names or [])

    def _check_folder_job(self, row: sqlite3.Row, now: float) -> None:
        config = self._config(row)
        directory = Path(str(config.get("path", "~/Downloads"))).expanduser()
        pattern = str(config.get("pattern", "*"))
        try:
            current: dict[str, dict[str, int]] = {}
            for path in directory.glob(pattern):
                if not path.is_file():
                    continue
                try:
                    file_stat = path.stat()
                    current[str(path.resolve())] = {
                        "size": file_stat.st_size,
                        "mtime_ns": file_stat.st_mtime_ns,
                        "ctime_ns": file_stat.st_ctime_ns,
                        "device": file_stat.st_dev,
                        "inode": file_stat.st_ino,
                    }
                except OSError:
                    continue
        except (OSError, ValueError):
            logging.getLogger(__name__).exception(
                "Could not scan folder trigger for job %s.", row["id"]
            )
            return
        state = self._event_state(row)
        previous = state.get("files")
        if not isinstance(previous, dict):
            legacy_seen = state.get("seen")
            if isinstance(legacy_seen, list):
                previous = {str(path): {} for path in legacy_seen}
            else:
                self._save_event_state(row["id"], {"files": current})
                return

        created = set(current) - set(previous)
        deleted = set(previous) - set(current)
        modified = {
            path
            for path in set(current) & set(previous)
            if isinstance(previous[path], dict)
            and previous[path]
            and previous[path] != current[path]
        }

        old_by_identity = {
            (details.get("device"), details.get("inode")): path
            for path, details in previous.items()
            if path in deleted
            and isinstance(details, dict)
            and details.get("inode")
        }
        renamed_files: list[dict[str, str]] = []
        for path in sorted(created):
            details = current[path]
            identity = (details.get("device"), details.get("inode"))
            old_path = old_by_identity.get(identity)
            if old_path:
                renamed_files.append({"from": old_path, "to": path})
                deleted.discard(old_path)
                created.discard(path)

        operation_files = {
            "create": sorted(created),
            "modify": sorted(modified),
            "delete": sorted(deleted),
            "rename": renamed_files,
        }
        operations = config.get("operations")
        if not isinstance(operations, list) or not operations or any(
            not isinstance(operation, str) or operation not in _FOLDER_OPERATIONS
            for operation in operations
        ):
            operations = ["create"] if row["trigger_type"] == "folder_new_file" else [
                "create", "modify", "delete", "rename"
            ]
        matching_operations = [
            operation for operation in operations if operation_files[operation]
        ]
        if not matching_operations:
            self._save_event_state(row["id"], {"files": current, **{
                key: value for key, value in state.items() if key != "files"
            }})
            return
        if now - _last_event_time(state) < int(row["cooldown_seconds"]):
            return
        summary_parts = ", ".join(
            f"{operation}: {len(operation_files[operation])}"
            for operation in matching_operations
        )
        new_files = operation_files["create"]
        event_data = {
            "event_summary": f"Folder changes in {directory} ({summary_parts})",
            "new_files": new_files,
            "created_files": operation_files["create"],
            "modified_files": operation_files["modify"],
            "deleted_files": operation_files["delete"],
            "renamed_files": operation_files["rename"],
            "operations": matching_operations,
        }
        if not self._start_event_job(row, event_data):
            return
        state.update({"files": current, "last_fired": now})
        state.pop("seen", None)
        self._save_event_state(row["id"], state)

    def _check_device_job(
        self, row: sqlite3.Row, now: float, connected_names: list[str]
    ) -> None:
        config = self._config(row)
        match = str(config.get("match", "")).casefold()
        connected = [name for name in connected_names if match in name.casefold()]
        state = self._event_state(row)
        was_connected = state.get("connected")
        if was_connected is None:
            self._save_event_state(row["id"], {"connected": bool(connected)})
            return
        next_state = dict(state)
        next_state["connected"] = bool(connected)
        if not was_connected and connected:
            last_fired = _last_event_time(state)
            if now - last_fired >= int(row["cooldown_seconds"]):
                next_state["last_fired"] = now
                self._save_event_state(row["id"], next_state)
                self._start_event_job(
                    row,
                    {
                        "event_summary": f"Device connected: {', '.join(connected)}",
                        "device_names": connected,
                    },
                )
                return
        self._save_event_state(row["id"], next_state)

    def _save_event_state(self, job_id: str, state: dict[str, Any]) -> None:
        with _managed_connection() as connection:
            connection.execute(
                "UPDATE cron_jobs SET last_event_state=? WHERE id=?",
                (json.dumps(state, ensure_ascii=False), job_id),
            )

    def _start_event_job(self, row: sqlite3.Row, event_data: dict[str, Any]) -> bool:
        job = _job(row)
        job["event_data"] = event_data
        with self._lock:
            if job["id"] in self._active:
                return False
            self._active.add(job["id"])
        threading.Thread(
            target=self._execute_and_release,
            args=(job,),
            name=f"loa-event-{job['id'][:8]}",
            daemon=True,
        ).start()
        return True

    def trigger_external_event(
        self, event_name: str, event_data: dict[str, Any]
    ) -> list[str]:
        if not isinstance(event_name, str) or not event_name.strip():
            raise ValueError("Event name must be non-empty text.")
        if not isinstance(event_data, dict):
            raise ValueError("Event context must be a JSON object.")
        started: list[str] = []
        now = time.time()
        with self._event_lock, _managed_connection() as connection:
            rows = connection.execute(
                "SELECT * FROM cron_jobs WHERE enabled=1 AND trigger_type='webhook'"
            ).fetchall()
            for row in rows:
                config = self._config(row)
                if config.get("event_name") != event_name:
                    continue
                state = self._event_state(row)
                event_id = event_data.get("message_id") or event_data.get("id")
                if isinstance(event_id, str) and event_id and state.get("last_event_id") == event_id:
                    continue
                if now - _last_event_time(state) < int(row["cooldown_seconds"]):
                    continue
                state["last_event_id"] = event_id
                state["last_fired"] = now
                connection.execute(
                    "UPDATE cron_jobs SET last_event_state=? WHERE id=?",
                    (json.dumps(state, ensure_ascii=False), row["id"]),
                )
                event_summary = event_data.get("event_summary")
                if not isinstance(event_summary, str) or not event_summary.strip():
                    event_summary = f"Webhook event: {event_name}"
                run_data = dict(event_data)
                run_data["event_summary"] = event_summary
                if self._start_event_job(row, run_data):
                    started.append(str(row["id"]))
        return started

    def _execute_and_release(self, job: dict[str, Any]) -> None:
        try:
            self._execute(job)
        finally:
            with self._lock:
                self._active.discard(job["id"])

    def _execute(self, job: dict[str, Any]) -> str:
        started = time.time()
        history_id: int | None = None
        unexpected_error: Exception | None = None
        try:
            with _managed_connection() as connection:
                cursor = connection.execute(
                    "INSERT INTO cron_history(job_id, started_at, status) VALUES (?, ?, 'running')",
                    (job["id"], started),
                )
                history_id = cursor.lastrowid
            with self._lock:
                executor = self._executor
            if executor is None:
                output = "Scheduler has no executor configured; start the LOA web service."
                status = "failed"
            else:
                output = executor(job)
                status = "completed"
        except (
            DDGSException,
            httpx.HTTPError,
            ollama.ResponseError,
            OSError,
            RuntimeError,
            subprocess.SubprocessError,
            TimeoutError,
            ValueError,
            sqlite3.Error,
        ) as error:
            output = f"Cronjob failed: {error}"
            status = "failed"
            logging.getLogger(__name__).exception("Cronjob execution failed.")
        except Exception as error:
            output = f"Cronjob failed unexpectedly: {error}"
            status = "failed"
            unexpected_error = error
            logging.getLogger(__name__).exception("Cronjob execution failed unexpectedly.")
        if history_id is None:
            raise RuntimeError(output)
        try:
            with _managed_connection() as connection:
                connection.execute(
                    "UPDATE cron_history SET finished_at=?, status=?, output=? WHERE id=?",
                    (time.time(), status, str(output)[:10000], history_id),
                )
                if job.get("one_time"):
                    connection.execute(
                        "UPDATE cron_jobs SET enabled=0, completed=1 WHERE id=?",
                        (job["id"],),
                    )
        except sqlite3.Error as error:
            raise RuntimeError(f"Could not save cronjob execution history: {error}") from error
        if unexpected_error is not None:
            raise RuntimeError(output) from unexpected_error
        return str(output)


cron_scheduler = CronScheduler()
