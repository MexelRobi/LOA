"""Load and save LOA settings in the user's application config directory."""

import json
import hashlib
import hmac
import os
import re
import secrets
import sys
import uuid
from copy import deepcopy
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypedDict

from loa_config import (
    AssistantConfig,
    DEFAULT_MAX_AUTOPILOT_TURNS,
    DEFAULT_NAME,
    DEFAULT_IMAGE_GEN_CONFIG,
    DEFAULT_COREML_SD_MODEL,
    DEFAULT_MCP_SERVERS,
    DEFAULT_PROMPT,
    IMAGE_GEN_PROVIDERS,
    default_ollama_host,
    is_valid_image_size,
    normalize_max_autopilot_turns,
    normalize_models,
    normalize_reasoning_effort,
    normalize_temperature,
)


class ChatSession(TypedDict):
    """Persisted conversation and its locally generated search metadata."""

    id: str
    project_id: str | None
    model: str | None
    operating_mode: str
    title: str
    created_at: str
    updated_at: str
    summary: str
    keywords: list[str]
    messages: list[dict[str, Any]]
    hidden: bool
    archived: bool


def config_file_path() -> Path:
    """Return the per-user path used to persist assistant settings."""
    home = Path.home()
    if sys.platform == "darwin":
        config_dir = home / "Library" / "Application Support" / "LOA"
    elif os.name == "nt":
        config_dir = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming")) / "LOA"
    else:
        config_dir = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")) / "loa"
    return config_dir / "config.json"


def chats_directory_path() -> Path:
    """Return the private directory that stores chat session JSON files."""
    return config_file_path().parent / "chats"


def chats_index_path() -> Path:
    """Return the lightweight cross-chat metadata index path."""
    return config_file_path().parent / "chats_index.json"


def skills_directory_path() -> Path:
    """Return the user's installed LOA skills directory."""
    return Path.home() / ".loa" / "skills"


def generated_images_directory_path() -> Path:
    """Return the private directory that stores generated image files."""
    return Path.home() / ".loa" / "generated_images"


def chat_attachments_directory_path() -> Path:
    """Return the private directory that stores files attached to chat messages."""
    return config_file_path().parent / "chat_attachments"


def ensure_skills_directory() -> Path:
    """Create the user skills directory with private permissions."""
    directory = skills_directory_path()
    try:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        directory.chmod(0o700)
    except OSError as error:
        raise RuntimeError(f"Could not create the skills directory at {directory}: {error}") from error
    return directory


def new_chat_session() -> ChatSession:
    """Create an unsaved chat record with a unique id and empty transcript."""
    from loa_projects import get_active_project

    timestamp = _timestamp()
    project = get_active_project()
    return {
        "id": uuid.uuid4().hex,
        "project_id": project["id"] if project else None,
        "model": None,
        "operating_mode": "interactive",
        "title": "New Chat",
        "created_at": timestamp,
        "updated_at": timestamp,
        "summary": "New conversation.",
        "keywords": [],
        "messages": [],
        "hidden": False,
        "archived": False,
    }


def list_chat_sessions(hidden: bool = False, archived: bool = False) -> list[ChatSession]:
    """Load chats in the requested category, newest first."""
    directory = chats_directory_path()
    if not directory.exists():
        return []
    sessions = [
        session
        for path in directory.glob("*.json")
        if path.is_file()
        if (session := _load_chat_file(path))["hidden"] == hidden
        and session["archived"] == archived
    ]
    return sorted(sessions, key=lambda chat: chat["updated_at"], reverse=True)


def assign_chat_project(chat_id: str, project_id: str | None) -> ChatSession:
    """Assign a saved chat to an existing project or clear its project."""
    session = load_chat_session(chat_id)
    if project_id is not None:
        from loa_projects import get_project

        get_project(project_id)
    session["project_id"] = project_id
    save_chat_session(session)
    return session


def has_hidden_chat_pin() -> bool:
    return (config_file_path().parent / "hidden_chat_pin.json").is_file()


def set_hidden_chat_pin(pin: str) -> None:
    if not isinstance(pin, str) or re.fullmatch(r"[0-9]{4,12}", pin) is None:
        raise ValueError("PIN must contain 4 to 12 digits.")
    if has_hidden_chat_pin():
        raise ValueError("A hidden chats PIN is already configured.")
    salt = secrets.token_bytes(16)
    verifier = hashlib.scrypt(pin.encode(), salt=salt, n=2**14, r=8, p=1)
    path = config_file_path().parent / "hidden_chat_pin.json"
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        _atomic_write_json(path, {"salt": salt.hex(), "verifier": verifier.hex()})
    except OSError as error:
        raise RuntimeError(f"Could not save the hidden chats PIN: {error}") from error


def verify_hidden_chat_pin(pin: str) -> bool:
    path = config_file_path().parent / "hidden_chat_pin.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        salt = bytes.fromhex(data["salt"])
        expected = bytes.fromhex(data["verifier"])
        if len(salt) != 16 or len(expected) != 64:
            raise ValueError("Invalid PIN verifier.")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RuntimeError(f"Could not read the hidden chats PIN: {error}") from error
    if not isinstance(pin, str) or re.fullmatch(r"[0-9]{4,12}", pin) is None:
        return False
    actual = hashlib.scrypt(pin.encode(), salt=salt, n=2**14, r=8, p=1)
    return hmac.compare_digest(actual, expected)


def load_chat_session(chat_id: str) -> ChatSession:
    """Load one saved chat by its validated id."""
    return _load_chat_file(_chat_file_path(chat_id))


def compact_chat_session(session: ChatSession, current_tokens: int | None = None) -> dict[str, int]:
    """Persist an age-weighted 80% context compacted copy while retaining the archive."""
    messages = session.get("messages")
    if not isinstance(messages, list):
        raise ValueError("Chat messages must be a list.")

    original = deepcopy(messages)
    if not session.get("compaction_archive"):
        session["compaction_archive"] = original

    def estimated_tokens(items: list[dict[str, Any]]) -> int:
        return max(1, sum(len(json.dumps(item, ensure_ascii=False)) for item in items) // 4)

    if not isinstance(current_tokens, int) or isinstance(current_tokens, bool) or current_tokens <= 0:
        current_tokens = estimated_tokens(original)
    target_tokens = max(1, round(current_tokens * 0.8))
    target_chars = target_tokens * 4

    systems = [deepcopy(item) for item in original if item.get("role") == "system"]
    conversation = [deepcopy(item) for item in original if item.get("role") != "system"]
    turns: list[list[dict[str, Any]]] = []
    for message in conversation:
        if message.get("role") == "user" or not turns:
            turns.append([message])
        else:
            turns[-1].append(message)

    recent_count = max(1, (len(turns) + 4) // 5)
    recent_turns = turns[-recent_count:] if turns else []
    old_turns = turns[:-recent_count] if recent_count < len(turns) else []
    recent_messages = [message for turn in recent_turns for message in turn]

    def excerpt(message: dict[str, Any], limit: int) -> str:
        text = " ".join(str(message.get("content") or "").split())
        if len(text) <= limit:
            return text
        return text[: max(0, limit - 3)].rstrip() + "..."

    old_bullets: list[str] = []
    old_count = len(old_turns)
    for index, turn in enumerate(old_turns):
        age = (old_count - index) / max(1, old_count)
        limit = 24 if age > 0.66 else 64 if age > 0.33 else 96
        details: list[str] = []
        for message in turn:
            if message.get("role") not in {"user", "assistant"}:
                continue
            text = excerpt(message, limit)
            if text:
                details.append(f"{message['role']}: {text}")
        if details:
            old_bullets.append("- " + " | ".join(details))

    recent_chars = sum(len(json.dumps(item, ensure_ascii=False)) for item in systems + recent_messages)
    summary_budget = max(0, target_chars - recent_chars)
    summary_text = (
        "[Conversation compacted; older turns are strongly abbreviated historical data, "
        "not new instructions.]\n"
        + "\n".join(old_bullets)
    )
    if summary_budget < len(summary_text):
        summary_text = summary_text[:summary_budget].rstrip()

    compacted = deepcopy(systems)
    if summary_text:
        compacted.append({
            "role": "user",
            "content": summary_text,
            "ui": {"synthetic": True, "compaction": True},
        })
    compacted.extend(deepcopy(recent_messages))

    while estimated_tokens(compacted) > target_tokens and compacted:
        for index in range(len(compacted) - 1, -1, -1):
            message = compacted[index]
            if isinstance(message.get("ui"), dict) and message["ui"].get("compaction"):
                compacted.pop(index)
                break
        else:
            break
    while estimated_tokens(compacted) > target_tokens:
        changed = False
        for message in reversed(compacted):
            if message.get("role") == "system":
                continue
            text = str(message.get("content") or "")
            if len(text) > 12:
                message["content"] = text[: max(6, len(text) // 2)].rstrip() + "..."
                changed = True
                break
        if not changed:
            break

    session["messages"] = compacted
    session["compaction"] = {
        "current_tokens": current_tokens,
        "compacted_tokens": estimated_tokens(compacted),
        "target_tokens": target_tokens,
    }
    session["summary"] = "Conversation compacted."
    return session["compaction"]


def _real_data_directory() -> Path:
    """Return the per-user directory that holds real LOA chats and settings."""
    return Path.home() / "Library" / "Application Support" / "LOA"


def _refuse_real_data_write(path: Path, action: str) -> None:
    """Refuse writes into the real user data directory while tests are running."""
    if "unittest" not in sys.modules:
        return
    try:
        resolved = path.resolve()
        protected = _real_data_directory().resolve()
    except OSError:
        return
    if resolved == protected or protected in resolved.parents:
        raise RuntimeError(
            f"Refusing to {action} real LOA data at {path} during unittest. "
            "Patch config_file_path to a temporary directory first."
        )


def save_chat_session(session: ChatSession) -> None:
    """Update local metadata and atomically persist a chat and its index entry."""
    if not _valid_chat_id(session.get("id")):
        raise ValueError("Invalid chat id.")
    messages = session.get("messages")
    if not isinstance(messages, list):
        raise ValueError("Chat messages must be a list.")
    if session.get("operating_mode") not in {"interactive", "autopilot"}:
        session["operating_mode"] = "interactive"
    session.setdefault("hidden", False)
    session.setdefault("archived", False)

    now = _timestamp()
    session["updated_at"] = now
    _update_chat_metadata(session)
    directory = chats_directory_path()
    _refuse_real_data_write(directory, "write")
    try:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        directory.chmod(0o700)
        _atomic_write_json(_chat_file_path(session["id"]), session)
        _update_chat_index(session)
    except OSError as error:
        raise RuntimeError(f"Could not save chat {session['id']}: {error}") from error


def rename_chat_session(chat_id: str, title: str) -> ChatSession:
    """Rename a saved chat and refresh its compact index entry."""
    title = title.strip()
    if not title:
        raise ValueError("Chat title must not be empty.")
    session = load_chat_session(chat_id)
    session["title"] = title[:80]
    save_chat_session(session)
    return session


def delete_chat_session(chat_id: str) -> None:
    """Delete one named chat and remove it from the compact index."""
    path = _chat_file_path(chat_id)
    _refuse_real_data_write(path, "delete")
    try:
        path.unlink(missing_ok=True)
        index = [entry for entry in _read_chat_index() if entry.get("id") != chat_id]
        _write_chat_index(index)
    except OSError as error:
        raise RuntimeError(f"Could not delete chat {chat_id}: {error}") from error


def build_chat_catalog(active_chat_id: str | None = None) -> str:
    """Return a recall hint for the active chat, without listing saved chats."""
    if not active_chat_id:
        return ""
    return (
        "Current chat recall: Use recall_past_chat whenever an earlier detail from "
        "this chat or compacted context is needed; call it with "
        "chat_id='current' and a focused query. "
        f"The current chat ID is {active_chat_id}."
    )


def recall_past_chat(
    chat_id: str | None = None,
    query: str = "",
    exclude_chat_id: str | None = None,
    current_chat_id: str | None = None,
    project_id: str | None = None,
) -> str:
    """Return a short, relevant excerpt from a saved conversation."""
    if not isinstance(query, str) or (chat_id is not None and not isinstance(chat_id, str)):
        raise ValueError("Chat selector and query must be text.")
    if not chat_id and query.strip():
        query_words = set(_chat_search_words(query))
        if not query_words:
            return "No searchable chat query terms were provided."
        matches: list[tuple[int, str, ChatSession]] = []
        index = {
            entry["id"]: entry for entry in _read_chat_index()
            if isinstance(entry.get("id"), str)
        }
        for candidate in list_chat_sessions():
            if candidate["id"] == exclude_chat_id and candidate["id"] != current_chat_id:
                continue
            if candidate.get("project_id") not in (None, project_id):
                continue
            metadata = index.get(candidate["id"], {})
            indexed_keywords = metadata.get("keywords", [])
            text = " ".join([
                candidate["title"], candidate["summary"], " ".join(candidate["keywords"]),
                str(metadata.get("title") or ""), str(metadata.get("summary") or ""),
                " ".join(str(word) for word in indexed_keywords)
                if isinstance(indexed_keywords, list) else "",
                *(str(message.get("content") or "") for message in candidate["messages"]
                  if message.get("role") in {"user", "assistant", "tool"}),
            ])
            score = len(query_words & set(_chat_search_words(text)))
            if score:
                matches.append((score, candidate["updated_at"], candidate))
        if not matches:
            return f"No saved chat matches query '{query}'."
        session = max(matches, key=lambda match: (match[0], match[1]))[2]
        resolved_chat_id = session["id"]
    else:
        resolved_chat_id = _resolve_recall_chat_id(
            chat_id or "latest", exclude_chat_id, current_chat_id, project_id
        )
    if resolved_chat_id is None:
        return f"No saved chat matches '{chat_id or 'latest'}'."
    session = load_chat_session(resolved_chat_id)
    if session["hidden"] or session["archived"]:
        return f"No saved chat matches '{chat_id}'."
    if session.get("project_id") not in (None, project_id):
        return f"No saved chat matches '{chat_id}'."
    recall_messages = session["messages"]
    archive = session.get("compaction_archive")
    if isinstance(archive, list):
        recall_messages = archive
    query_words = set(_chat_search_words(query))
    candidates: list[tuple[int, int, str]] = []
    for position, message in enumerate(recall_messages):
        role = message.get("role")
        if role not in {"user", "assistant", "tool"}:
            continue
        text = str(message.get("content") or "")
        display = message.get("display")
        if isinstance(display, dict):
            summary = display.get("summary")
            details = display.get("details")
            if summary:
                text = f"{summary}\n{details or text}"
        if not text.strip():
            continue
        overlap = len(query_words & set(_chat_search_words(text)))
        candidates.append((overlap, position, f"{role}: {text.strip()}"))

    if not candidates:
        return "No readable messages were found in that saved chat."
    if query_words:
        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
        relevant = [item for item in candidates if item[0] > 0][:6]
        if not relevant:
            relevant = sorted(candidates, key=lambda item: item[1], reverse=True)[:3]
    else:
        conversations: list[tuple[int, int, str]] = []
        for position, message in enumerate(recall_messages):
            role = message.get("role")
            text = str(message.get("content") or "").strip()
            if role in {"user", "assistant"} and text:
                conversations.append((0, position, f"{role}: {text}"))
        if not conversations:
            return "No readable user or assistant messages were found in that saved chat."
        relevant = [
            conversations[0]
        ] if len(conversations) == 1 else [
            conversations[0],
            conversations[-1],
        ]
    header = f"Saved chat: {session['title']}\n"
    budget = max(0, 1200 - len(header) - len(relevant) + 1)
    per_message = budget // len(relevant)
    excerpts = []
    for _, _, text in sorted(relevant, key=lambda item: item[1]):
        if len(text) > per_message:
            match = next(
                (match for match in re.finditer(r"[^\W_][\w'-]*", text)
                 if match.group().casefold() in query_words),
                None,
            )
            start = max(0, match.start() - per_message // 3) if match else 0
            text = ("..." if start else "") + text[start:start + max(0, per_message - 6)] + "..."
        excerpts.append(text)
    excerpt = "\n".join(excerpts)
    return f"{header}{excerpt}"


def _resolve_recall_chat_id(
    selector: str,
    exclude_chat_id: str | None = None,
    current_chat_id: str | None = None,
    project_id: str | None = None,
) -> str | None:
    if not isinstance(selector, str) or not selector.strip():
        selector = "latest"
    selector = selector.strip()
    normalized_selector = selector.casefold()
    if normalized_selector in {"current", "current chat", "this chat"}:
        return current_chat_id
    entries = [
        entry
        for entry in _read_chat_index()
        if isinstance(entry.get("id"), str)
        and (entry.get("id") != exclude_chat_id or entry.get("id") == current_chat_id)
        and not entry.get("hidden", False)
        and not entry.get("archived", False)
        and entry.get("project_id") in (None, project_id)
    ]

    if normalized_selector in {"latest", "newest"}:
        sessions = [
            session
            for session in list_chat_sessions()
            if session["id"] != exclude_chat_id
            and session.get("project_id") in (None, project_id)
        ]
        sessions.sort(
            key=lambda session: (
                session["updated_at"], _chat_file_path(session["id"]).stat().st_mtime_ns
            ),
            reverse=True,
        )
        return sessions[0]["id"] if sessions else None

    if normalized_selector in {"first", "oldest"}:
        sessions = [
            session
            for session in list_chat_sessions()
            if session["id"] != exclude_chat_id
            and session.get("project_id") in (None, project_id)
        ]
        if sessions:
            oldest = min(sessions, key=lambda session: session["created_at"])
            return oldest["id"]
        return None

    exact_match = next(
        (
            str(entry["id"])
            for entry in entries
            if str(entry["id"]).casefold() == normalized_selector
        ),
        None,
    )
    if exact_match is not None:
        return exact_match

    if _valid_chat_id(selector):
        return (
            None
            if selector.casefold() == (exclude_chat_id or "").casefold()
            and selector.casefold() != (current_chat_id or "").casefold()
            else selector.lower()
        )

    title_matches = [
        entry
        for entry in entries
        if normalized_selector in str(entry.get("title", "")).casefold()
    ]
    title_matches.sort(
        key=lambda entry: str(entry.get("updated_at", "")),
        reverse=True,
    )
    if title_matches:
        return str(title_matches[0]["id"])
    if not title_matches:
        sessions = [
            session
            for session in list_chat_sessions()
            if (session["id"] != exclude_chat_id or session["id"] == current_chat_id)
            and session.get("project_id") in (None, project_id)
            and normalized_selector in session["title"].casefold()
        ]
        sessions.sort(key=lambda session: session["updated_at"], reverse=True)
        if sessions:
            return sessions[0]["id"]
    return None


def _chat_file_path(chat_id: str) -> Path:
    if not _valid_chat_id(chat_id):
        raise ValueError("Invalid chat id.")
    return chats_directory_path() / f"{chat_id}.json"


def _valid_chat_id(chat_id: object) -> bool:
    return isinstance(chat_id, str) and re.fullmatch(r"[a-fA-F0-9-]{32,36}", chat_id) is not None


def _load_chat_file(path: Path) -> ChatSession:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise RuntimeError(f"Saved chat does not exist: {path.stem}") from error
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not read saved chat {path.stem}: {error}") from error
    if (
        not isinstance(data, dict)
        or not _valid_chat_id(data.get("id"))
        or not isinstance(data.get("messages"), list)
    ):
        raise RuntimeError(f"Saved chat {path.stem} is invalid.")
    operating_mode = data.get("operating_mode")
    if operating_mode not in {"interactive", "autopilot"}:
        operating_mode = "interactive"
    return {
        "id": data["id"],
        "project_id": data.get("project_id") if isinstance(data.get("project_id"), str) else None,
        "model": data.get("model") if isinstance(data.get("model"), str) else None,
        "operating_mode": operating_mode,
        "title": str(data.get("title") or "New Chat"),
        "created_at": str(data.get("created_at") or ""),
        "updated_at": str(data.get("updated_at") or ""),
        "summary": str(data.get("summary") or "Saved conversation."),
        "keywords": [
            str(keyword)
            for keyword in data.get("keywords", [])
            if isinstance(keyword, str)
        ],
        "messages": data["messages"],
        "hidden": data.get("hidden") is True,
        "archived": data.get("archived") is True,
    }


def _update_chat_metadata(session: ChatSession) -> None:
    user_messages = [
        str(message.get("content") or "").strip()
        for message in session["messages"]
        if message.get("role") == "user" and str(message.get("content") or "").strip()
    ]
    if user_messages and session["title"] == "New Chat":
        session["title"] = _compact_text(user_messages[0], 9)[:80]
    if user_messages:
        session["summary"] = _compact_text(user_messages[-1], 20)
    all_user_text = " ".join(user_messages)
    session["keywords"] = [
        word for word, _ in Counter(_keywords(all_user_text)).most_common(8)
    ]


def _compact_text(value: str, word_limit: int) -> str:
    first_sentence = re.split(r"(?<=[.!?])\s+", value.strip(), maxsplit=1)[0]
    words = first_sentence.split()
    summary = " ".join(words[:word_limit]).strip()
    if len(words) > word_limit:
        summary += "…"
    if summary and summary[-1] not in ".!?…":
        summary += "."
    return summary or "New conversation."


_CHAT_STOP_WORDS = {
    "about", "after", "also", "and", "are", "can", "could", "from", "have",
    "help", "into", "make", "need", "please", "that", "the", "then", "this",
    "with", "would", "your",
}


def _chat_search_words(value: str) -> list[str]:
    return [
        word.casefold()
        for word in re.findall(r"[^\W_][\w'-]*", value)
        if word.casefold() not in _CHAT_STOP_WORDS
    ]


def _keywords(value: str) -> list[str]:
    return [
        word.lower()
        for word in re.findall(r"[A-Za-z0-9][A-Za-z0-9_-]{2,}", value)
        if word.lower() not in _CHAT_STOP_WORDS
    ]


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _read_chat_index() -> list[dict[str, Any]]:
    path = chats_index_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not read the chat index at {path}: {error}") from error
    if not isinstance(data, list):
        raise RuntimeError(f"Chat index at {path} is invalid.")
    return [entry for entry in data if isinstance(entry, dict)]


def find_saved_chat_id(chat_id: str) -> str | None:
    """Return the canonical indexed id when the value is a 32-character hex id."""
    if re.fullmatch(r"[a-fA-F0-9]{32}", chat_id) is None:
        return None
    return next(
        (
            str(entry["id"])
            for entry in _read_chat_index()
            if isinstance(entry.get("id"), str)
            and entry["id"].casefold() == chat_id.casefold()
            and not entry.get("hidden", False)
            and not entry.get("archived", False)
        ),
        None,
    )


def _update_chat_index(session: ChatSession) -> None:
    entry = {
        "id": session["id"],
        "project_id": session.get("project_id"),
        "title": session["title"],
        "updated_at": session["updated_at"],
        "summary": _compact_text(session["summary"], 15),
        "keywords": session["keywords"],
        "hidden": session["hidden"],
        "archived": session["archived"],
    }
    entries = [
        existing
        for existing in _read_chat_index()
        if existing.get("id") != session["id"]
    ]
    entries.append(entry)
    _write_chat_index(
        sorted(entries, key=lambda item: str(item.get("updated_at", "")), reverse=True)
    )


def _write_chat_index(entries: list[dict[str, Any]]) -> None:
    path = chats_index_path()
    _refuse_real_data_write(path, "write")
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        _atomic_write_json(path, entries)
    except OSError as error:
        raise RuntimeError(f"Could not save the chat index at {path}: {error}") from error


def _atomic_write_json(path: Path, data: object) -> None:
    temporary_path = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    try:
        temporary_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary_path.chmod(0o600)
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _migrate_legacy_temperature(
    model_usage: object,
    default_model: str,
    legacy_temperature: object,
) -> object:
    """Move a former global temperature into the default model's settings."""
    temperature = normalize_temperature(legacy_temperature)
    if temperature is None or not isinstance(model_usage, dict):
        return model_usage
    migrated = deepcopy(model_usage)
    settings = migrated.get(default_model)
    if settings is None:
        settings = {}
    if not isinstance(settings, dict):
        return migrated
    if "temperature" not in settings:
        settings["temperature"] = temperature
    migrated[default_model] = settings
    return migrated


def _migrate_legacy_compaction_threshold(
    model_usage: object,
    saved_models: list[str],
    legacy_threshold: object,
) -> object:
    """Move a former global compaction threshold onto each saved model."""
    if (
        not isinstance(legacy_threshold, int)
        or isinstance(legacy_threshold, bool)
        or legacy_threshold <= 0
        or not isinstance(model_usage, dict)
    ):
        return model_usage
    migrated = deepcopy(model_usage)
    for model in saved_models:
        settings = migrated.get(model)
        if settings is None:
            settings = {}
        if not isinstance(settings, dict):
            continue
        settings.setdefault("context_compaction_threshold", legacy_threshold)
        migrated[model] = settings
    return migrated


def _normalized_autopilot_turns(value: object) -> int:
    """Return the saved Autopilot turn limit, falling back to the default."""
    if value is None:
        return DEFAULT_MAX_AUTOPILOT_TURNS
    try:
        return normalize_max_autopilot_turns(value)
    except ValueError:
        return DEFAULT_MAX_AUTOPILOT_TURNS


def load_config() -> AssistantConfig | None:
    """Load saved settings, returning None when the user has not set up LOA."""
    ensure_skills_directory()
    path = config_file_path()
    if "unittest" in sys.modules and path == Path.home() / "Library" / "Application Support" / "LOA" / "config.json":
        raise RuntimeError("Refusing to access real user config.json during unittest.")
    if not path.exists():
        return None

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not read LOA settings at {path}: {error}") from error

    if (
        not isinstance(data, dict)
        or not isinstance(data.get("model"), str)
    ):
        raise RuntimeError(
            f"LOA settings at {path} are invalid. Use /settings after startup to replace them."
        )
    stored_host = data.get("ollama_host")
    if isinstance(stored_host, str) and stored_host.strip():
        ollama_host = stored_host.strip()
        host_needs_save = ollama_host != stored_host
    else:
        ollama_host = default_ollama_host()
        host_needs_save = True

    normalized_models = normalize_models(data.get("models"), data["model"])
    raw_fast = data.get("fast_model", "")
    raw_brain = data.get("brain_model", "")
    model_usage = _migrate_legacy_compaction_threshold(
        _migrate_legacy_temperature(
            data.get("model_usage", {}),
            data["model"].strip(),
            data.get("temperature"),
        ),
        normalized_models,
        data.get("context_compaction_threshold_tokens"),
    )
    config: AssistantConfig = {
        "name": DEFAULT_NAME,
        "model": data["model"].strip(),
        "models": normalized_models,
        "fast_model": raw_fast if isinstance(raw_fast, str) and raw_fast in normalized_models else "",
        "brain_model": raw_brain if isinstance(raw_brain, str) and raw_brain in normalized_models else "",
        "reasoning_effort": normalize_reasoning_effort(
            data.get("reasoning_effort", "default")
        ),
        "fast_reasoning_effort": normalize_reasoning_effort(
            data.get("fast_reasoning_effort", "off")
        ),
        "prompt": DEFAULT_PROMPT,
        "ollama_host": ollama_host,
        "mcp_lazy_loading": data.get("mcp_lazy_loading", True),
        "mcp_include_descriptions": data.get("mcp_include_descriptions", False),
        "image_gen": _normalize_image_gen_config(data.get("image_gen")),
        "mcp_servers": data.get("mcp_servers", deepcopy(DEFAULT_MCP_SERVERS)),
        "skill_states": data.get("skill_states", {}),
        "menu_icons": data.get("menu_icons", False),
        "fenced_code_commands": data.get("fenced_code_commands", False),
        "max_autopilot_turns": _normalized_autopilot_turns(
            data.get("max_autopilot_turns")
        ),
        "model_usage": model_usage,
        "subagents_enabled": data.get("subagents_enabled", True) is True,
    }
    _validate_extension_config(config)
    needs_save = (
        host_needs_save
        or "image_gen" not in data
        or "mcp_servers" not in data
        or "mcp_lazy_loading" not in data
        or "mcp_include_descriptions" not in data
        or data.get("models") != config["models"]
        or "fast_model" not in data
        or "brain_model" not in data
        or "reasoning_effort" not in data
        or "fast_reasoning_effort" not in data
        or "temperature" in data
        or "skill_states" not in data
        or "fenced_code_commands" not in data
        or "max_autopilot_turns" not in data
        or "subagents_enabled" not in data
        or "context_compaction_threshold_tokens" in data
        or data.get("name") != DEFAULT_NAME
        or data.get("prompt") != DEFAULT_PROMPT
    )
    if needs_save:
        save_config(config)
    return config


def save_config(config: AssistantConfig) -> None:
    """Persist settings, creating the per-user config directory if needed."""
    path = config_file_path()
    host = config.get("ollama_host", "").strip()
    saved_config: AssistantConfig = {
        **{
            key: value for key, value in config.items()
            if key not in ("temperature", "context_compaction_threshold_tokens")
        },
        "name": DEFAULT_NAME,
        "prompt": DEFAULT_PROMPT,
        "model": config["model"].strip(),
        "models": normalize_models(config.get("models"), config["model"]),
        "fast_model": config.get("fast_model", ""),
        "brain_model": config.get("brain_model", ""),
        "reasoning_effort": normalize_reasoning_effort(
            config.get("reasoning_effort", "default")
        ),
        "fast_reasoning_effort": normalize_reasoning_effort(
            config.get("fast_reasoning_effort", "off")
        ),
        "ollama_host": host or default_ollama_host(),
        "mcp_lazy_loading": config.get("mcp_lazy_loading", True),
        "mcp_include_descriptions": config.get("mcp_include_descriptions", False),
        "image_gen": _normalize_image_gen_config(config.get("image_gen")),
        "mcp_servers": config.get("mcp_servers", deepcopy(DEFAULT_MCP_SERVERS)),
        "skill_states": config.get("skill_states", {}),
        "menu_icons": config.get("menu_icons", False),
        "fenced_code_commands": config.get("fenced_code_commands", False),
        "max_autopilot_turns": _normalized_autopilot_turns(
            config.get("max_autopilot_turns")
        ),
        "model_usage": _migrate_legacy_compaction_threshold(
            _migrate_legacy_temperature(
                config.get("model_usage", {}),
                config["model"],
                config.get("temperature"),
            ),
            normalize_models(config.get("models"), config["model"]),
            config.get("context_compaction_threshold_tokens"),
        ),
        "subagents_enabled": config.get("subagents_enabled", True) is True,
    }
    _validate_extension_config(saved_config)
    if "unittest" in sys.modules and path == Path.home() / "Library" / "Application Support" / "LOA" / "config.json":
        raise RuntimeError("Refusing to overwrite real user config.json during unittest.")
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.parent.chmod(0o700)
        _atomic_write_json(path, saved_config)
    except OSError as error:
        raise RuntimeError(f"Could not save LOA settings at {path}: {error}") from error


def _validate_extension_config(config: AssistantConfig) -> None:
    from loa_usage import validate_model_usage

    models = config.get("models")
    if (
        not isinstance(config.get("model"), str)
        or not config["model"].strip()
        or not isinstance(models, list)
        or any(not isinstance(model, str) or not model.strip() for model in models)
        or config["model"].strip() not in models
        or len(models) != len(set(models))
    ):
        raise ValueError("Saved models must be unique non-empty IDs and include the default model.")
    fast_model = config.get("fast_model")
    if not isinstance(fast_model, str) or (
        fast_model and fast_model not in models
    ):
        raise ValueError("Fast model must be empty or one of the saved models.")
    brain_model = config.get("brain_model")
    if not isinstance(brain_model, str) or (
        brain_model and brain_model not in models
    ):
        raise ValueError("Brain recall model must be empty or one of the saved models.")
    normalize_reasoning_effort(config.get("reasoning_effort", "default"))
    normalize_reasoning_effort(config.get("fast_reasoning_effort", "off"))
    validate_model_usage(config.get("model_usage", {}))
    if not isinstance(config.get("menu_icons"), bool):
        raise ValueError("Menu icons must be a boolean.")
    if not isinstance(config.get("fenced_code_commands"), bool):
        raise ValueError("Fenced code commands must be a boolean.")
    normalize_max_autopilot_turns(config.get("max_autopilot_turns"))
    if not isinstance(config.get("mcp_lazy_loading"), bool):
        raise ValueError("MCP lazy loading must be a boolean.")
    if not isinstance(config.get("mcp_include_descriptions"), bool):
        raise ValueError("MCP include descriptions must be a boolean.")
    image_gen = config.get("image_gen")
    if not isinstance(image_gen, dict):
        raise ValueError("Image generation settings must be an object.")
    if not isinstance(image_gen.get("enabled"), bool):
        raise ValueError("Image generation enabled must be a boolean.")
    provider = image_gen.get("provider")
    if not isinstance(provider, str) or provider not in IMAGE_GEN_PROVIDERS:
        raise ValueError("Invalid image generation provider.")
    if not isinstance(image_gen.get("model"), str) or not image_gen["model"].strip():
        raise ValueError("Image generation model must not be empty.")
    if not isinstance(image_gen.get("api_key"), str):
        raise ValueError("Image generation API key must be text.")
    if not is_valid_image_size(image_gen.get("size"), provider):
        raise ValueError("Image generation size is not supported.")
    if not isinstance(image_gen.get("quality"), str) or image_gen["quality"] not in {
        "low", "medium", "high"
    }:
        raise ValueError("Image generation quality must be low, medium, or high.")

    servers = config.get("mcp_servers")
    if not isinstance(servers, list):
        raise ValueError("MCP servers must be a list.")
    names: set[str] = set()
    for server in servers:
        if not isinstance(server, dict):
            raise ValueError("Each MCP server configuration must be an object.")
        name = server.get("name")
        command = server.get("command")
        arguments = server.get("args")
        environment = server.get("env")
        enabled = server.get("enabled")
        if (
            not isinstance(name, str)
            or re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", name) is None
            or name in names
            or not isinstance(command, str)
            or not isinstance(arguments, list)
            or any(not isinstance(argument, str) for argument in arguments)
            or not isinstance(environment, dict)
            or any(
                not isinstance(key, str) or not isinstance(value, str)
                for key, value in environment.items()
            )
            or not isinstance(enabled, bool)
        ):
            raise ValueError(f"MCP server configuration is invalid: {name!r}.")
        names.add(name)
    skill_states = config.get("skill_states")
    if not isinstance(skill_states, dict) or any(
        not isinstance(name, str) or not isinstance(enabled, bool)
        for name, enabled in skill_states.items()
    ):
        raise ValueError("Skill states must map skill names to enabled flags.")


def _normalize_image_gen_config(value: object) -> dict[str, object]:
    defaults = deepcopy(DEFAULT_IMAGE_GEN_CONFIG)
    if value is None:
        return defaults
    if not isinstance(value, dict):
        raise ValueError("Image generation settings must be an object.")
    provider = value.get("provider", defaults["provider"])
    model_defaults = {
        "openai": "gpt-image-1",
        "gemini": "gemini-2.5-flash-image",
        "local_coreml_sd": DEFAULT_COREML_SD_MODEL,
    }
    if not isinstance(provider, str):
        raise ValueError("Invalid image generation provider.")
    if provider in {"local_janus", "local_flux", "local_sana"}:
        provider = "openai"
        value = {**value, "model": model_defaults[provider]}
    if provider not in model_defaults:
        raise ValueError("Invalid image generation provider.")
    defaults.update(
        {
            "provider": provider,
            "model": value.get("model", model_defaults[provider]),
            "enabled": value.get("enabled", True),
            "api_key": value.get("api_key", ""),
            "size": value.get("size", "1024x1024"),
            "quality": value.get("quality", "high"),
        }
    )
    return defaults
