"""Private, persistent accounting for reported model usage."""

import logging
import math
import os
import re
import sqlite3
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import httpx
import ollama

DEFAULT_CONTEXT_LIMIT = 131072
SERVER_SESSION_ID = uuid.uuid4().hex
RATE_KEYS = ("prompt", "cached_prompt", "completion")
_context_cache: dict[tuple[str, str], tuple[int | None, float]] = {}
_context_cache_lock = threading.Lock()


def _positive_limit(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and 0 < value <= 2**63 - 1:
        return value
    return None


def ollama_context_limit(host: str, model: str) -> int | None:
    """Read and cache a model's reported context limit for this Ollama host."""
    key = (host, model)
    with _context_cache_lock:
        cached = _context_cache.get(key)
        if cached is not None and cached[1] > time.monotonic():
            return cached[0]
    try:
        client = ollama.Client(host=host, timeout=3.0)
        try:
            # ShowResponse requires model_info even when Ollama omits it.
            response = client._request_raw("POST", "/api/show", json={"model": model}).json()
            if not isinstance(response, dict):
                raise ValueError("Ollama returned invalid model metadata.")
        finally:
            client.close()
    except (ollama.ResponseError, httpx.HTTPError, OSError, ValueError) as error:
        logging.getLogger(__name__).warning(
            "Could not detect context limit for model %s: %s", model, error
        )
        with _context_cache_lock:
            _context_cache[key] = (None, time.monotonic() + 60)
        return None

    parameters = response.get("parameters")
    limit = None
    if isinstance(parameters, str):
        match = re.search(r"(?m)^\s*num_ctx\s+(\d+)\s*$", parameters)
        if match and len(match.group(1)) <= 19:
            limit = _positive_limit(int(match.group(1)))
    elif isinstance(parameters, dict):
        limit = _positive_limit(parameters.get("num_ctx"))
    model_info = response.get("model_info")
    if limit is None and isinstance(model_info, dict):
        limits = [
            parsed for key, value in model_info.items()
            if isinstance(key, str) and key.endswith(".context_length")
            and (parsed := _positive_limit(value)) is not None
        ]
        if limits:
            limit = max(limits)
    with _context_cache_lock:
        _context_cache[key] = (limit, time.monotonic() + 300)
    return limit


def validate_model_usage(value: object) -> None:
    if not isinstance(value, dict):
        raise ValueError("Model usage settings must be an object.")
    for model, settings in value.items():
        if (
            not isinstance(model, str) or not model.strip() or model != model.strip()
            or not isinstance(settings, dict)
        ):
            raise ValueError("Model usage settings must map model names to objects.")
        if set(settings) - {
            "context_limit", "usd_per_million", "credits_per_million", "temperature",
            "context_compaction_threshold",
        }:
            raise ValueError(f"Unknown usage setting for model {model}.")
        temperature = settings.get("temperature")
        if temperature is not None and (
            isinstance(temperature, bool)
            or not isinstance(temperature, (int, float))
            or not 0.0 <= temperature <= 2.0
            or not math.isfinite(temperature)
        ):
            raise ValueError(
                f"Temperature for model {model} must be null or a finite number between 0.0 and 2.0."
            )
        compaction_threshold = settings.get("context_compaction_threshold")
        if compaction_threshold is not None and (
            isinstance(compaction_threshold, bool)
            or not isinstance(compaction_threshold, int)
            or compaction_threshold < 0
        ):
            raise ValueError(
                f"Context compaction threshold for model {model} must be null "
                "or a non-negative integer."
            )
        limit = settings.get("context_limit", DEFAULT_CONTEXT_LIMIT)
        if not isinstance(limit, int) or isinstance(limit, bool) or not 0 < limit <= 2**63 - 1:
            raise ValueError(f"Context limit for model {model} must be a positive integer.")
        for unit in ("usd_per_million", "credits_per_million"):
            if unit not in settings:
                continue
            rates = settings[unit]
            if not isinstance(rates, dict) or set(rates) != set(RATE_KEYS):
                raise ValueError(f"{unit} for model {model} must contain prompt, cached_prompt, and completion rates.")
            if any(
                isinstance(rate, bool) or not isinstance(rate, (int, float))
                or rate < 0 or rate > sys.float_info.max
                or not math.isfinite(rate)
                for rate in rates.values()
            ):
                raise ValueError(f"Rates for model {model} must be finite non-negative numbers.")


def _estimate(usage: dict[str, int], rates: object) -> float | None:
    if not isinstance(rates, dict):
        return None
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    cached = usage.get("cached_tokens")
    if prompt is None or completion is None:
        return None
    if cached is None:
        if prompt and rates["prompt"] != rates["cached_prompt"]:
            return None
        cached = 0
    if cached > prompt:
        return None
    estimate = (
        (prompt - cached) * rates["prompt"]
        + cached * rates["cached_prompt"]
        + completion * rates["completion"]
    ) / 1_000_000
    if not math.isfinite(estimate):
        raise ValueError("The estimated usage cost exceeds the supported range.")
    return estimate


def _connect() -> sqlite3.Connection:
    from loa_storage import config_file_path

    path: Path = config_file_path().parent / "usage.sqlite3"
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.parent.chmod(0o700)
        fd = os.open(path, os.O_CREAT | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(fd, 0o600)
            else:
                path.chmod(0o600)
        finally:
            os.close(fd)
        connection = sqlite3.connect(path, timeout=5)
        try:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS usage_events (
                    id TEXT PRIMARY KEY, session_id TEXT NOT NULL, chat_id TEXT,
                    model TEXT NOT NULL, prompt_tokens INTEGER, completion_tokens INTEGER,
                    cached_tokens INTEGER, cost_usd REAL, credits REAL, context_limit INTEGER NOT NULL,
                    context_estimated INTEGER NOT NULL
                )"""
            )
            connection.execute("CREATE INDEX IF NOT EXISTS usage_chat_idx ON usage_events(chat_id)")
            connection.execute("CREATE INDEX IF NOT EXISTS usage_session_idx ON usage_events(session_id)")
        except sqlite3.Error:
            connection.close()
            raise
        return connection
    except (OSError, sqlite3.Error) as error:
        raise RuntimeError(f"Could not open usage accounting: {error}") from error


def record_usage(
    model: str, chat_id: str | None, usage: dict[str, int], settings: dict[str, Any],
    detected_context_limit: int | None = None,
) -> dict[str, Any]:
    """Record a completed request once, retaining its contemporaneous rates."""
    model_settings = settings.get(model, {})
    detected_context_limit = _positive_limit(detected_context_limit)
    limit = model_settings.get("context_limit", detected_context_limit or DEFAULT_CONTEXT_LIMIT)
    cost = _estimate(usage, model_settings.get("usd_per_million"))
    credits = _estimate(usage, model_settings.get("credits_per_million"))
    result: dict[str, Any] = {
        **usage, "cost_usd": cost, "credits": credits, "context_limit": limit,
        "context_estimated": "context_limit" not in model_settings and detected_context_limit is None,
        "recorded": True,
    }
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    result["total_tokens"] = (
        prompt + completion if prompt is not None and completion is not None else None
    )
    result["context_fill_percentage"] = prompt / limit * 100 if prompt is not None else None
    connection = _connect()
    try:
        with connection:
            connection.execute(
                "INSERT INTO usage_events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    uuid.uuid4().hex, SERVER_SESSION_ID, chat_id, model,
                    usage.get("prompt_tokens"), usage.get("completion_tokens"),
                    usage.get("cached_tokens"), cost, credits, limit,
                    int(result["context_estimated"]),
                ),
            )
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not record model usage: {error}") from error
    finally:
        connection.close()
    return result


def usage_totals(
    chat_id: str | None = None,
    active_model: str | None = None,
    model_usage: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Return recorded chat, process-session, and lifetime totals."""
    from loa_storage import config_file_path

    model_settings = (model_usage or {}).get(active_model, {}) if active_model else {}
    configured_limit = (
        model_settings.get("context_limit")
        if isinstance(model_settings, dict)
        else None
    )
    if not isinstance(configured_limit, int) or isinstance(configured_limit, bool) or configured_limit <= 0:
        configured_limit = None

    def set_current_context(chat: dict[str, Any], latest: tuple[Any, ...] | None = None) -> None:
        if not active_model:
            return
        if configured_limit is not None:
            limit, estimated = configured_limit, False
        elif latest is not None and latest[0] == active_model:
            limit, estimated = latest[2], bool(latest[3])
        else:
            limit, estimated = DEFAULT_CONTEXT_LIMIT, True
        prompt = latest[1] if latest is not None else None
        chat["current_prompt_tokens"] = prompt
        chat["context_limit"] = limit
        chat["context_estimated"] = estimated
        chat["context_fill_percentage"] = (
            prompt / limit * 100 if isinstance(prompt, int) and limit else None
        )

    try:
        (config_file_path().parent / "usage.sqlite3").stat()
    except FileNotFoundError:
        empty = {
            "requests": 0, "prompt_tokens": 0, "completion_tokens": 0,
            "cached_tokens": 0, "total_tokens": 0, "cost_usd": 0, "credits": 0,
        }
        totals = {key: dict(empty) for key in ("chat", "session", "overall")}
        set_current_context(totals["chat"])
        return totals
    except OSError as error:
        raise RuntimeError(f"Could not inspect usage accounting: {error}") from error
    connection = _connect()
    try:
        def summarize(where: str, parameters: tuple[object, ...]) -> dict[str, Any]:
            columns = ("prompt_tokens", "completion_tokens", "cached_tokens", "cost_usd", "credits")
            expressions = ", ".join(
                f"CASE WHEN COUNT(*) = 0 THEN 0 WHEN COUNT({column}) = COUNT(*) "
                f"THEN SUM({column}) ELSE NULL END" for column in columns
            )
            row = connection.execute(
                f"SELECT COUNT(*), {expressions} FROM usage_events {where}", parameters
            ).fetchone()
            totals = dict(zip(("requests", *columns), row))
            prompt = totals["prompt_tokens"]
            completion = totals["completion_tokens"]
            totals["total_tokens"] = (
                prompt + completion if prompt is not None and completion is not None else None
            )
            return totals

        chat = summarize("WHERE chat_id = ?", (chat_id,)) if chat_id else summarize("WHERE 0", ())
        if chat_id:
            latest = connection.execute(
                "SELECT model, prompt_tokens, context_limit, context_estimated "
                "FROM usage_events WHERE chat_id = ? "
                + ("AND model = ? " if active_model else "")
                + "ORDER BY rowid DESC LIMIT 1",
                (chat_id, active_model) if active_model else (chat_id,),
            ).fetchone()
            if latest:
                if active_model:
                    set_current_context(chat, latest)
                else:
                    chat["current_prompt_tokens"] = latest[1]
                    chat["context_limit"] = latest[2]
                    chat["context_estimated"] = bool(latest[3])
                    chat["context_fill_percentage"] = (
                        latest[1] / latest[2] * 100 if latest[1] is not None else None
                    )
            else:
                set_current_context(chat)
        return {
            "chat": chat,
            "session": summarize("WHERE session_id = ?", (SERVER_SESSION_ID,)),
            "overall": summarize("", ()),
        }
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not read usage accounting: {error}") from error
    finally:
        connection.close()
