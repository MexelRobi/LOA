"""Local project spaces and their active-chat context."""

from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def project_database_path() -> Path:
    from loa_storage import config_file_path

    return config_file_path().parent / "projects.sqlite3"


def _connect() -> sqlite3.Connection:
    path = project_database_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.parent.chmod(0o700)
        connection = sqlite3.connect(path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute(
            """CREATE TABLE IF NOT EXISTS project_spaces (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                directory TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS project_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )"""
        )
        path.chmod(0o600)
        return connection
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not open the local projects database: {error}") from error


@contextmanager
def _managed_connection() -> Iterator[sqlite3.Connection]:
    connection = _connect()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _normalize_directory(directory: str) -> str:
    if not isinstance(directory, str):
        raise ValueError("Project directory must be text.")
    if not directory.strip():
        return ""
    try:
        path = Path(directory.strip()).expanduser().resolve(strict=True)
    except OSError as error:
        raise ValueError(f"Project directory does not exist: {directory}") from error
    if not path.is_dir():
        raise ValueError("Project directory must be an existing folder.")
    return str(path)


def _validate_text(name: str, description: str) -> tuple[str, str]:
    if not isinstance(name, str) or not isinstance(description, str):
        raise ValueError("Project name and description must be text.")
    name = name.strip()
    description = description.strip()
    if not name or len(name) > 80:
        raise ValueError("Project name must contain 1 to 80 characters.")
    if len(description) > 4000:
        raise ValueError("Project description must contain no more than 4,000 characters.")
    return name, description


def _project_from_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "directory": row["directory"],
        "description": row["description"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_projects() -> list[dict[str, Any]]:
    try:
        with _managed_connection() as connection:
            rows = connection.execute(
                "SELECT * FROM project_spaces ORDER BY name COLLATE NOCASE, id"
            ).fetchall()
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not list project spaces: {error}") from error
    return [_project_from_row(row) for row in rows]


def get_project(project_id: str) -> dict[str, Any]:
    if not isinstance(project_id, str) or len(project_id) != 32:
        raise ValueError("Invalid project id.")
    try:
        with _managed_connection() as connection:
            row = connection.execute(
                "SELECT * FROM project_spaces WHERE id = ?", (project_id,)
            ).fetchone()
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not read project {project_id}: {error}") from error
    if row is None:
        raise ValueError(f"Project {project_id} was not found.")
    return _project_from_row(row)


def create_project(
    name: str, directory: str = "", description: str = ""
) -> dict[str, Any]:
    name, description = _validate_text(name, description)
    directory = _normalize_directory(directory)
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    project = {
        "id": uuid.uuid4().hex,
        "name": name,
        "directory": directory,
        "description": description,
        "created_at": timestamp,
        "updated_at": timestamp,
    }
    try:
        with _managed_connection() as connection:
            connection.execute(
                """INSERT INTO project_spaces
                   (id, name, directory, description, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                tuple(project[key] for key in (
                    "id", "name", "directory", "description", "created_at", "updated_at"
                )),
            )
    except sqlite3.IntegrityError as error:
        raise ValueError(f"A project named {name!r} already exists.") from error
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not create project {name!r}: {error}") from error
    return project


def update_project(
    project_id: str,
    *,
    name: str | None = None,
    directory: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    current = get_project(project_id)
    next_name = current["name"] if name is None else name
    next_description = current["description"] if description is None else description
    next_directory = current["directory"] if directory is None else directory
    next_name, next_description = _validate_text(next_name, next_description)
    next_directory = _normalize_directory(next_directory)
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with _managed_connection() as connection:
            cursor = connection.execute(
                """UPDATE project_spaces
                   SET name = ?, directory = ?, description = ?, updated_at = ?
                   WHERE id = ?""",
                (next_name, next_directory, next_description, timestamp, project_id),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"Project {project_id} was not found.")
    except sqlite3.IntegrityError as error:
        raise ValueError(f"A project named {next_name!r} already exists.") from error
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not update project {project_id}: {error}") from error
    return get_project(project_id)


def set_active_project(project_id: str | None) -> None:
    if project_id is not None:
        get_project(project_id)
    try:
        with _managed_connection() as connection:
            if project_id is None:
                connection.execute(
                    "DELETE FROM project_settings WHERE key = 'active_project_id'"
                )
            else:
                connection.execute(
                    """INSERT INTO project_settings(key, value) VALUES ('active_project_id', ?)
                       ON CONFLICT(key) DO UPDATE SET value = excluded.value""",
                    (project_id,),
                )
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not set the active project: {error}") from error


def get_active_project() -> dict[str, Any] | None:
    try:
        with _managed_connection() as connection:
            row = connection.execute(
                """SELECT p.* FROM project_settings AS s
                   JOIN project_spaces AS p ON p.id = s.value
                   WHERE s.key = 'active_project_id'"""
            ).fetchone()
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not read the active project: {error}") from error
    return _project_from_row(row) if row is not None else None


def project_context_for_chat(chat_id: str | None) -> dict[str, Any] | None:
    from loa_storage import chats_directory_path, load_chat_session

    project_id: str | None = None
    if chat_id is not None:
        chat_path = chats_directory_path() / f"{chat_id}.json"
        if chat_path.is_file():
            project_id = load_chat_session(chat_id).get("project_id")
        else:
            active = get_active_project()
            return active
    if project_id is None:
        return None
    try:
        return get_project(project_id)
    except ValueError:
        return None


def delete_project(project_id: str) -> None:
    from loa_brain import make_project_memories_global
    from loa_storage import assign_chat_project, list_chat_sessions

    get_project(project_id)
    make_project_memories_global(project_id)
    linked_chats = [
        session
        for hidden in (False, True)
        for archived in (False, True)
        for session in list_chat_sessions(hidden=hidden, archived=archived)
        if session.get("project_id") == project_id
    ]
    for session in linked_chats:
        assign_chat_project(session["id"], None)
    try:
        with _managed_connection() as connection:
            connection.execute(
                "DELETE FROM project_spaces WHERE id = ?", (project_id,)
            )
            connection.execute(
                """DELETE FROM project_settings
                   WHERE key = 'active_project_id' AND value = ?""",
                (project_id,),
            )
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not delete project {project_id}: {error}") from error
