"""Private, fully local memory storage and lightweight token-based retrieval."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


_TOKEN_PATTERN = re.compile(r"[^\W_][\w'-]{1,}", re.UNICODE)
_STOP_WORDS = {
    "about", "after", "also", "and", "are", "because", "been", "being", "but",
    "can", "could", "did", "does", "for", "from", "had", "has", "have", "her",
    "here", "him", "his", "how", "into", "its", "just", "like", "make", "more",
    "not", "our", "please", "she", "should", "that", "the", "their", "them",
    "then", "there", "these", "they", "this", "those", "through", "too", "use",
    "was", "were", "what", "when", "where", "which", "who", "will", "with",
    "would", "you", "your",
}
_DURABLE_FACT_PATTERN = re.compile(
    r"\b(?:i(?:'m| am| prefer| like| love| enjoy| use| work| live| have| want| "
    r"need| usually| always| never| plan| decided)|my (?:name|goal|routine|"
    r"computer|mac|pc|project|preference|schedule|favorite|favourite)|"
    r"(?:we decided|let['’]s use|i choose|we chose))\b",
    re.IGNORECASE,
)
_ENTITY_PATTERN = re.compile(
    r"\b(?:[A-Z][a-z][A-Za-z0-9'-]*|[A-Z]{2,})(?:\s+(?:[A-Z][a-z][A-Za-z0-9'-]*|[A-Z]{2,}))*\b"
)
_NON_ENTITY_WORDS = {"I", "My", "The", "We", "Please", "Can", "Could", "How", "What", "User", "Assistant"}


def brain_database_path() -> Path:
    from loa_storage import config_file_path

    return config_file_path().parent / "brain.sqlite3"


def _connect() -> sqlite3.Connection:
    path = brain_database_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.parent.chmod(0o700)
        connection = sqlite3.connect(path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute(
            """CREATE TABLE IF NOT EXISTS brain_entries (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                category TEXT NOT NULL,
                tokens TEXT NOT NULL,
                created_at TEXT NOT NULL,
                source TEXT,
                source_metadata TEXT DEFAULT 'null',
                source_type TEXT,
                source_chat_id TEXT,
                project_id TEXT
            )"""
        )
        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(brain_entries)")
        }
        if "source" not in columns:
            connection.execute("ALTER TABLE brain_entries ADD COLUMN source TEXT")
        if "source_metadata" not in columns:
            connection.execute(
                "ALTER TABLE brain_entries ADD COLUMN source_metadata TEXT DEFAULT 'null'"
            )
        for column in ("source_type", "source_chat_id", "project_id"):
            if column not in columns:
                connection.execute(f"ALTER TABLE brain_entries ADD COLUMN {column} TEXT")
        if "pinned" not in columns:
            connection.execute(
                "ALTER TABLE brain_entries ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0"
            )
        connection.execute(
            """CREATE VIRTUAL TABLE IF NOT EXISTS brain_search
            USING fts5(entry_id UNINDEXED, content, tokens, category,
                       tokenize='unicode61')"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS brain_entry_links (
                source_entry_id TEXT NOT NULL REFERENCES brain_entries(id) ON DELETE CASCADE,
                target_entry_id TEXT NOT NULL REFERENCES brain_entries(id) ON DELETE CASCADE,
                relationship TEXT NOT NULL,
                created_at TEXT NOT NULL,
                link_metadata TEXT NOT NULL DEFAULT '{}',
                PRIMARY KEY (source_entry_id, target_entry_id, relationship),
                CHECK (source_entry_id != target_entry_id)
            )"""
        )
        link_columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(brain_entry_links)")
        }
        if "link_metadata" not in link_columns:
            connection.execute(
                "ALTER TABLE brain_entry_links "
                "ADD COLUMN link_metadata TEXT NOT NULL DEFAULT '{}'"
            )
        path.chmod(0o600)
        return connection
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not open the local Brain database: {error}") from error


@contextmanager
def _managed_connection() -> Iterator[sqlite3.Connection]:
    connection = _connect()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def tokenize(text: str) -> list[str]:
    """Return normalized local tokens; no model or network service is used."""
    return [
        token.casefold()
        for token in _TOKEN_PATTERN.findall(text)
        if token.casefold() not in _STOP_WORDS
    ]


def weighted_tokens(text: str, limit: int = 20) -> list[dict[str, Any]]:
    counts = Counter(tokenize(text))
    return [
        {"token": token, "weight": count}
        for token, count in counts.most_common(limit)
    ]


def add_brain_entry(
    content: str,
    category: str = "fact",
    *,
    source: str | None = None,
    source_metadata: dict[str, Any] | None = None,
    source_type: str | None = None,
    source_chat_id: str | None = None,
    project_id: str | None = None,
) -> dict[str, Any]:
    if not isinstance(content, str) or not isinstance(category, str):
        raise ValueError("Brain entry content and category must be text.")
    content = content.strip()
    category = category.strip().lower()
    if not content or len(content) > 4000:
        raise ValueError("Brain entries must contain 1 to 4,000 characters.")
    if not category or len(category) > 40:
        raise ValueError("Brain entry category must contain 1 to 40 characters.")
    source = _validate_optional_text(source, "source", 100, lowercase=True)
    source_type = _validate_optional_text(source_type, "source type", 100, lowercase=True)
    source_chat_id = _validate_optional_text(source_chat_id, "source chat id", 200)
    project_id = _validate_optional_text(project_id, "project id", 100)
    if source_metadata is not None and not isinstance(source_metadata, dict):
        raise ValueError("Brain entry source metadata must be an object or null.")
    try:
        serialized_metadata = json.dumps(source_metadata, ensure_ascii=False)
    except (TypeError, ValueError) as error:
        raise ValueError("Brain entry source metadata must contain JSON values.") from error
    tokens = weighted_tokens(content)
    entry = {
        "id": uuid.uuid4().hex,
        "content": content,
        "category": category,
        "tokens": tokens,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": source,
        "source_metadata": source_metadata,
        "source_type": source_type,
        "source_chat_id": source_chat_id,
        "project_id": project_id,
    }
    try:
        with _managed_connection() as connection:
            connection.execute(
                """INSERT INTO brain_entries
                   (id, content, category, tokens, created_at, source, source_metadata,
                    source_type, source_chat_id, project_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    entry["id"],
                    entry["content"],
                    entry["category"],
                    json.dumps(tokens, ensure_ascii=False),
                    entry["created_at"],
                    entry["source"],
                    serialized_metadata,
                    entry["source_type"],
                    entry["source_chat_id"],
                    entry["project_id"],
                ),
            )
            connection.execute(
                "INSERT INTO brain_search(entry_id, content, tokens, category) "
                "VALUES (?, ?, ?, ?)",
                (entry["id"], content, " ".join(item["token"] for item in tokens), category),
            )
            _create_related_links(connection, entry)
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not save a Brain entry: {error}") from error
    return entry


def list_brain_entries(
    query: str = "", limit: int | None = 200, *, project_id: str | None = None
) -> list[dict[str, Any]]:
    if not isinstance(query, str):
        raise ValueError("Brain search query must be text.")
    project_id = _validate_optional_text(project_id, "project id", 100)
    query = query.strip()
    try:
        with _managed_connection() as connection:
            if query:
                terms = list(dict.fromkeys(tokenize(query)))
                if not terms:
                    return []
                match = " OR ".join(f'"{term.replace(chr(34), chr(34) * 2)}"' for term in terms)
                statement = """SELECT e.* FROM brain_search AS f
                    JOIN brain_entries AS e ON e.id = f.entry_id
                    WHERE brain_search MATCH ?
                    ORDER BY bm25(brain_search), e.created_at DESC, e.rowid DESC"""
                parameters: tuple[Any, ...] = (match,)
            else:
                statement = "SELECT * FROM brain_entries ORDER BY created_at DESC, rowid DESC"
                parameters = ()
            if project_id is not None:
                if query:
                    statement = statement.replace(
                        "ORDER BY",
                        "AND (e.project_id IS NULL OR e.project_id = ?) ORDER BY",
                    )
                else:
                    statement = statement.replace(
                        " ORDER BY",
                        " WHERE project_id IS NULL OR project_id = ? ORDER BY",
                    )
                parameters += (project_id,)
            if limit is not None:
                statement += " LIMIT ?"
                parameters += (min(max(limit, 1), 500),)
            rows = connection.execute(statement, parameters).fetchall()
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not search the local Brain database: {error}") from error
    return [_entry_from_row(row) for row in rows]


def search_brain(
    query: str, limit: int = 5, *, project_id: str | None = None
) -> list[dict[str, Any]]:
    """Return relevant entries using local SQLite FTS5 ranking."""
    query = query.strip()
    if not query:
        return []
    matches = list_brain_entries(query, limit, project_id=project_id)
    by_id = {entry["id"]: entry for entry in matches}
    related: dict[str, dict[str, Any]] = {}
    for match in matches:
        for link in list_brain_links(match["id"]):
            related_id = (
                link["target_entry_id"]
                if link["source_entry_id"] == match["id"]
                else link["source_entry_id"]
            )
            if related_id in by_id:
                continue
            entry = related.get(related_id)
            if entry is None:
                entry = get_brain_entry(related_id)
                if project_id is not None and entry["project_id"] not in (None, project_id):
                    continue
                entry["related_via"] = []
                related[related_id] = entry
            entry["related_via"].append({
                "entry_id": match["id"],
                "relationship": link["relationship"],
                "link_metadata": link["link_metadata"],
            })
    return matches + list(related.values())[:max(1, limit)]


def list_brain_links_for_entries(
    entry_ids: list[str],
) -> dict[str, list[dict[str, Any]]]:
    """Read relationship edges for several entries in one database operation."""
    for entry_id in entry_ids:
        _validate_entry_id(entry_id)
    unique_ids = list(dict.fromkeys(entry_ids))
    if not unique_ids:
        return {}
    placeholders = ", ".join("?" for _ in unique_ids)
    try:
        with _managed_connection() as connection:
            rows = connection.execute(
                f"""SELECT source_entry_id, target_entry_id, relationship,
                           created_at, link_metadata
                    FROM brain_entry_links
                    WHERE source_entry_id IN ({placeholders})
                       OR target_entry_id IN ({placeholders})
                    ORDER BY created_at, source_entry_id, target_entry_id, relationship""",
                (*unique_ids, *unique_ids),
            ).fetchall()
    except sqlite3.Error as error:
        raise RuntimeError("Could not read Brain relationships.") from error
    result = {entry_id: [] for entry_id in unique_ids}
    for row in rows:
        link = _link_from_row(row)
        for entry_id in (link["source_entry_id"], link["target_entry_id"]):
            if entry_id in result:
                result[entry_id].append(link)
    return result


def get_brain_entry(entry_id: str) -> dict[str, Any]:
    _validate_entry_id(entry_id)
    try:
        with _managed_connection() as connection:
            row = connection.execute(
                "SELECT * FROM brain_entries WHERE id = ?", (entry_id,)
            ).fetchone()
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not read Brain entry {entry_id}: {error}") from error
    if row is None:
        raise ValueError(f"Brain entry {entry_id} was not found.")
    return _entry_from_row(row)


def update_brain_entry(
    entry_id: str,
    *,
    content: str | None = None,
    category: str | None = None,
    project_id: str | None = ...,
    pinned: bool | None = None,
) -> dict[str, Any]:
    _validate_entry_id(entry_id)
    if content is not None:
        if not isinstance(content, str):
            raise ValueError("Brain entry content must be text.")
        content = content.strip()
        if not content or len(content) > 4000:
            raise ValueError("Brain entries must contain 1 to 4,000 characters.")
    if category is not None:
        if not isinstance(category, str):
            raise ValueError("Brain entry category must be text.")
        category = category.strip().lower()
        if not category or len(category) > 40:
            raise ValueError("Brain entry category must contain 1 to 40 characters.")
    if project_id is not ...:
        project_id = _validate_optional_text(project_id, "project id", 100)
        if project_id is not None:
            from loa_projects import get_project

            get_project(project_id)
    try:
        with _managed_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM brain_entries WHERE id = ?", (entry_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"Brain entry {entry_id} was not found.")
            entry = _entry_from_row(row)
            updated_content = content if content is not None else entry["content"]
            updated_category = category if category is not None else entry["category"]
            updated_project_id = (
                project_id if project_id is not ... else entry["project_id"]
            )
            updated_pinned = (
                bool(pinned) if pinned is not None else bool(entry.get("pinned", False))
            )
            tokens = (
                weighted_tokens(updated_content)
                if content is not None
                else entry["tokens"]
            )
            connection.execute(
                """UPDATE brain_entries
                   SET content = ?, category = ?, tokens = ?, project_id = ?, pinned = ?
                   WHERE id = ?""",
                (
                    updated_content,
                    updated_category,
                    json.dumps(tokens, ensure_ascii=False),
                    updated_project_id,
                    1 if updated_pinned else 0,
                    entry_id,
                ),
            )
            if content is not None or category is not None:
                connection.execute(
                    "DELETE FROM brain_search WHERE entry_id = ?", (entry_id,)
                )
                connection.execute(
                    "INSERT INTO brain_search(entry_id, content, tokens, category) "
                    "VALUES (?, ?, ?, ?)",
                    (
                        entry_id,
                        updated_content,
                        " ".join(item["token"] for item in tokens),
                        updated_category,
                    ),
                )
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not update Brain entry {entry_id}: {error}") from error
    return {
        **entry,
        "content": updated_content,
        "category": updated_category,
        "tokens": tokens,
        "project_id": updated_project_id,
        "pinned": updated_pinned,
    }


def delete_brain_entry(
    entry_id: str, *, expected_content: str | None = None,
    expected_category: str | None = None,
) -> None:
    _validate_entry_id(entry_id)
    try:
        with _managed_connection() as connection:
            if expected_content is not None or expected_category is not None:
                connection.execute("BEGIN IMMEDIATE")
                row = connection.execute(
                    "SELECT content, category FROM brain_entries WHERE id = ?",
                    (entry_id,),
                ).fetchone()
                if row is None:
                    raise ValueError(f"Brain entry {entry_id} was not found.")
                if row["content"] != expected_content or row["category"] != expected_category:
                    raise ValueError("The Brain entry changed since approval was requested.")
            connection.execute("DELETE FROM brain_search WHERE entry_id = ?", (entry_id,))
            connection.execute(
                "DELETE FROM brain_entry_links "
                "WHERE source_entry_id = ? OR target_entry_id = ?",
                (entry_id, entry_id),
            )
            connection.execute("DELETE FROM brain_entries WHERE id = ?", (entry_id,))
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not delete Brain entry {entry_id}: {error}") from error


def add_brain_link(
    source_entry_id: str,
    target_entry_id: str,
    relationship: str = "related",
    *,
    link_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a directed, typed relationship between two existing entries."""
    _validate_entry_id(source_entry_id)
    _validate_entry_id(target_entry_id)
    relationship = _validate_relationship(relationship)
    serialized_metadata, link_metadata = _validate_link_metadata(link_metadata)
    if source_entry_id == target_entry_id:
        raise ValueError("A Brain entry cannot link to itself.")
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with _managed_connection() as connection:
            for entry_id in (source_entry_id, target_entry_id):
                if connection.execute(
                    "SELECT 1 FROM brain_entries WHERE id = ?", (entry_id,)
                ).fetchone() is None:
                    raise ValueError(f"Brain entry {entry_id} was not found.")
            connection.execute(
                """INSERT INTO brain_entry_links
                   (source_entry_id, target_entry_id, relationship, created_at, link_metadata)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(source_entry_id, target_entry_id, relationship) DO NOTHING""",
                (source_entry_id, target_entry_id, relationship, created_at, serialized_metadata),
            )
            row = connection.execute(
                """SELECT source_entry_id, target_entry_id, relationship, created_at, link_metadata
                   FROM brain_entry_links
                   WHERE source_entry_id = ? AND target_entry_id = ? AND relationship = ?""",
                (source_entry_id, target_entry_id, relationship),
            ).fetchone()
    except sqlite3.Error as error:
        raise RuntimeError("Could not save a Brain entry link.") from error
    return _link_from_row(row)


def list_brain_links(entry_id: str) -> list[dict[str, Any]]:
    """Return all incoming and outgoing relationship edges for an entry."""
    _validate_entry_id(entry_id)
    try:
        with _managed_connection() as connection:
            if connection.execute(
                "SELECT 1 FROM brain_entries WHERE id = ?", (entry_id,)
            ).fetchone() is None:
                raise ValueError(f"Brain entry {entry_id} was not found.")
            rows = connection.execute(
                """SELECT source_entry_id, target_entry_id, relationship, created_at, link_metadata
                   FROM brain_entry_links
                   WHERE source_entry_id = ? OR target_entry_id = ?
                   ORDER BY created_at, source_entry_id, target_entry_id, relationship""",
                (entry_id, entry_id),
            ).fetchall()
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not read links for Brain entry {entry_id}.") from error
    return [_link_from_row(row) for row in rows]


def remove_brain_link(
    source_entry_id: str,
    target_entry_id: str,
    relationship: str = "related",
) -> None:
    """Remove a directed relationship edge if it exists."""
    _validate_entry_id(source_entry_id)
    _validate_entry_id(target_entry_id)
    relationship = _validate_relationship(relationship)
    try:
        with _managed_connection() as connection:
            connection.execute(
                """DELETE FROM brain_entry_links
                   WHERE source_entry_id = ? AND target_entry_id = ? AND relationship = ?""",
                (source_entry_id, target_entry_id, relationship),
            )
    except sqlite3.Error as error:
        raise RuntimeError("Could not remove a Brain entry link.") from error


def make_project_memories_global(project_id: str) -> int:
    """Keep project memories when a project is removed, but clear their scope."""
    project_id = _validate_optional_text(project_id, "project id", 100)
    if project_id is None:
        raise ValueError("Project id is required.")
    try:
        with _managed_connection() as connection:
            cursor = connection.execute(
                "UPDATE brain_entries SET project_id = NULL WHERE project_id = ?",
                (project_id,),
            )
    except sqlite3.Error as error:
        raise RuntimeError("Could not preserve project Brain memories.") from error
    return cursor.rowcount


def extract_chat_memories(
    messages: list[dict[str, Any]],
    *,
    source_chat_id: str | None = None,
    project_id: str | None = None,
) -> list[dict[str, Any]]:
    """Extract useful text and weighted tokens locally, without an LLM call."""
    user_text = "\n".join(
        str(message.get("content") or "")
        for message in messages
        if message.get("role") == "user"
    )
    candidates: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", user_text):
        sentence = sentence.strip(" \t-*")
        words = tokenize(sentence)
        if len(words) >= 3 and sentence not in candidates:
            candidates.append(sentence)
    token_counts = Counter(tokenize(user_text))
    candidates.sort(
        key=lambda sentence: (
            10 if _DURABLE_FACT_PATTERN.search(sentence) else 0,
            sum(token_counts[token] for token in set(tokenize(sentence))),
            len(tokenize(sentence)),
        ),
        reverse=True,
    )
    selected = candidates[:20]
    if not selected:
        return []
    saved: list[dict[str, Any]] = []
    for sentence in selected:
        category = "preference" if _DURABLE_FACT_PATTERN.search(sentence) else "chat fact"
        saved.append(add_brain_entry(
            sentence,
            category,
            source="chat",
            source_metadata={"method": "local_extraction"},
            source_type="chat",
            source_chat_id=source_chat_id,
            project_id=project_id,
        ))
    key_tokens = weighted_tokens(user_text, 24)
    if key_tokens:
        saved.append(
            add_brain_entry(
                "Chat keywords: " + ", ".join(item["token"] for item in key_tokens),
                "chat keywords",
                source="chat",
                source_metadata={"method": "local_extraction"},
                source_type="chat",
                source_chat_id=source_chat_id,
                project_id=project_id,
            )
        )
    entities = list(dict.fromkeys(
        entity for entity in _ENTITY_PATTERN.findall(user_text)
        if entity not in _NON_ENTITY_WORDS
    ))[:20]
    if entities:
        saved.append(add_brain_entry(
            "Entities: " + ", ".join(entities),
            "entities",
            source="chat",
            source_metadata={"method": "local_extraction"},
            source_type="chat",
            source_chat_id=source_chat_id,
            project_id=project_id,
        ))
    return saved


def load_about_me() -> dict[str, str]:
    from loa_storage import config_file_path

    path = config_file_path().parent / "about_me.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not read the About Me profile at {path}: {error}") from error
    if not isinstance(data, dict) or any(
        not isinstance(key, str) or not isinstance(value, str)
        for key, value in data.items()
    ):
        raise RuntimeError(f"The About Me profile at {path} is invalid.")
    return {key: value for key, value in data.items() if value.strip()}


def save_about_me(profile: dict[str, str]) -> dict[str, str]:
    allowed = {"name", "preferences", "hardware", "routines", "goals", "notes"}
    if any(key not in allowed or not isinstance(value, str) for key, value in profile.items()):
        raise ValueError("About Me profile fields are invalid.")
    clean = {key: value.strip()[:4000] for key, value in profile.items() if value.strip()}
    from loa_storage import config_file_path

    path = config_file_path().parent / "about_me.json"
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.parent.chmod(0o700)
        temporary = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
        try:
            temporary.write_text(json.dumps(clean, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporary.chmod(0o600)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    except OSError as error:
        raise RuntimeError(f"Could not save the About Me profile at {path}: {error}") from error
    return clean


def about_me_context() -> str:
    profile = load_about_me()
    if not profile:
        return ""
    labels = {
        "name": "Name",
        "preferences": "Preferences",
        "hardware": "Hardware and environment",
        "routines": "Routines",
        "goals": "Goals",
        "notes": "Notes",
    }
    return "\n".join(
        f"- {labels.get(key, key)}: {value}"
        for key, value in profile.items()
    )[:8000]


def _entry_from_row(row: sqlite3.Row) -> dict[str, Any]:
    try:
        tokens = json.loads(row["tokens"])
    except (TypeError, json.JSONDecodeError):
        tokens = []
    try:
        source_metadata = json.loads(row["source_metadata"])
        if source_metadata is not None and not isinstance(source_metadata, dict):
            source_metadata = None
    except (KeyError, TypeError, json.JSONDecodeError):
        source_metadata = None
    return {
        "id": row["id"],
        "content": row["content"],
        "category": row["category"],
        "tokens": tokens,
        "created_at": row["created_at"],
        "source": row["source"] if "source" in row.keys() else None,
        "source_metadata": source_metadata,
        "source_type": row["source_type"] if "source_type" in row.keys() else None,
        "source_chat_id": row["source_chat_id"] if "source_chat_id" in row.keys() else None,
        "project_id": row["project_id"] if "project_id" in row.keys() else None,
        "pinned": bool(row["pinned"]) if "pinned" in row.keys() and row["pinned"] else False,
    }


def _validate_entry_id(entry_id: str) -> None:
    if not isinstance(entry_id, str) or not re.fullmatch(r"[a-f0-9]{32}", entry_id):
        raise ValueError("Invalid Brain entry id.")


def _validate_relationship(relationship: str) -> str:
    if not isinstance(relationship, str):
        raise ValueError("Brain relationship must be text.")
    relationship = relationship.strip().lower()
    if not relationship or len(relationship) > 80:
        raise ValueError("Brain relationship must contain 1 to 80 characters.")
    return relationship


def _validate_optional_text(
    value: str | None,
    label: str,
    limit: int,
    *,
    lowercase: bool = False,
) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"Brain entry {label} must be text or null.")
    value = value.strip()
    if lowercase:
        value = value.lower()
    if not value or len(value) > limit:
        raise ValueError(f"Brain entry {label} must contain 1 to {limit} characters.")
    return value


def _validate_link_metadata(
    link_metadata: dict[str, Any] | None,
) -> tuple[str, dict[str, Any]]:
    if link_metadata is None:
        link_metadata = {}
    if not isinstance(link_metadata, dict):
        raise ValueError("Brain link metadata must be an object.")
    try:
        serialized = json.dumps(link_metadata, ensure_ascii=False)
    except (TypeError, ValueError) as error:
        raise ValueError("Brain link metadata must contain JSON values.") from error
    return serialized, link_metadata


def _create_related_links(connection: sqlite3.Connection, entry: dict[str, Any]) -> None:
    current_tokens = {item["token"]: item["weight"] for item in entry["tokens"]}
    if not current_tokens:
        return
    matches = []
    for row in connection.execute(
        """SELECT id, tokens FROM brain_entries
           WHERE id != ? AND (project_id IS NULL OR project_id = ?)""",
        (entry["id"], entry["project_id"]),
    ):
        try:
            previous_tokens = json.loads(row["tokens"])
            previous_weights = {
                item["token"]: item["weight"]
                for item in previous_tokens
                if isinstance(item, dict)
                and isinstance(item.get("token"), str)
                and isinstance(item.get("weight"), int)
            }
        except (TypeError, json.JSONDecodeError):
            continue
        shared = set(current_tokens) & set(previous_weights)
        if not shared:
            continue
        term_scores = {
            term: min(current_tokens[term], previous_weights[term])
            for term in shared
        }
        score = sum(term_scores.values())
        matches.append((score, row["id"], term_scores))
    matches.sort(key=lambda candidate: (-candidate[0], candidate[1]))
    for score, target_id, term_scores in matches[:5]:
        metadata = {
            "method": "weighted_token_overlap",
            "shared_terms": sorted(term_scores, key=lambda term: (-term_scores[term], term)),
            "score": score,
        }
        connection.execute(
            """INSERT INTO brain_entry_links
               (source_entry_id, target_entry_id, relationship, created_at, link_metadata)
               VALUES (?, ?, 'related', ?, ?)
               ON CONFLICT(source_entry_id, target_entry_id, relationship) DO NOTHING""",
            (
                entry["id"],
                target_id,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                json.dumps(metadata, ensure_ascii=False),
            ),
        )


def _link_from_row(row: sqlite3.Row) -> dict[str, Any]:
    try:
        metadata = json.loads(row["link_metadata"])
        if not isinstance(metadata, dict):
            metadata = {}
    except (KeyError, TypeError, json.JSONDecodeError):
        metadata = {}
    return {
        "source_entry_id": row["source_entry_id"],
        "target_entry_id": row["target_entry_id"],
        "relationship": row["relationship"],
        "created_at": row["created_at"],
        "link_metadata": metadata,
    }


def pinned_brain_entries(project_id: str | None = None) -> list[dict[str, Any]]:
    """Return all pinned brain entries (global and matching project)."""
    entries = list_brain_entries(limit=None, project_id=project_id)
    return [entry for entry in entries if entry.get("pinned") is True]
