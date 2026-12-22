"""Long-lived stdio MCP client manager for configured user servers."""

from __future__ import annotations

import asyncio
import atexit
import concurrent.futures
from copy import deepcopy
import json
import logging
import os
import re
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

_READ_ONLY_TOOL_VERBS = (
    "list",
    "get",
    "read",
    "search",
    "find",
    "fetch",
    "snapshot",
    "screenshot",
)
_STATE_CHANGING_TOOL_VERBS = (
    "send",
    "write",
    "create",
    "update",
    "delete",
    "post",
    "push",
    "merge",
    "click",
    "type",
    "fill",
    "navigate",
    "evaluate",
    "download",
    "upload",
    "submit",
    "open",
    "go",
    "goto",
    "press",
    "hover",
    "scroll",
    "select",
    "check",
    "uncheck",
    "tap",
    "drag",
    "keyboard",
    "mouse",
    "execute",
    "run",
    "edit",
    "remove",
    "set",
    "add",
    "commit",
)
_SENSITIVE_PATH_PARTS = frozenset(
    {".ssh", ".aws", ".gnupg", ".env", "tokens", "credentials", "whatsapp.db", "messages.db"}
)
_PATH_ARGUMENT_NAMES = frozenset(
    {
        "path", "paths", "file", "files", "file_path", "file_paths",
        "filepath", "filepaths", "filename", "filenames", "directory",
        "directories", "directory_path", "directory_paths",
    }
)
_PLAYWRIGHT_PACKAGE = "@playwright/mcp"
_MCP_SHUTDOWN_TIMEOUT = 5.0
_MCP_SERVER_SUMMARIES = {
    "apple-music": "Search/control Apple Music.",
    "blitz-iphone": "Inspect/control connected iPhones.",
    "context7": "Library and framework documentation.",
    "github": "Search/manage repositories, issues, and pull requests.",
    "macos-mcp": "Read macOS/app info and control supported apps.",
    "playwright": "Browse/interact with web pages.",
    "serena": "Explore/edit code with language-aware tools.",
    "whatsapp": "Read/manage chats and contacts.",
    "wikipedia": "Search/retrieve articles.",
}
# MCP creates a separate process group; its watchdog stops that group on LOA shutdown.
_MCP_PARENT_WATCHDOG = """
owner=$1
marker=$2
shift 2
group=$$
(
    while kill -0 "$owner" 2>/dev/null && [ ! -s "$marker" ]; do /bin/sleep 0.05; done
    trap '' TERM
    kill -TERM -- "-$group" 2>/dev/null
    /bin/sleep 0.1
    /bin/rm -f -- "$marker"
    kill -KILL -- "-$group" 2>/dev/null
) </dev/null >/dev/null 2>&1 &
watchdog=$!
"$@"
status=$?
if [ -s "$marker" ]; then
    wait "$watchdog"
else
    kill "$watchdog" 2>/dev/null
    wait "$watchdog" 2>/dev/null
    /bin/rm -f -- "$marker"
fi
exit "$status"
"""


def _playwright_working_directory() -> Path:
    directory = Path.home() / ".cache" / "loa" / "playwright-mcp"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _is_playwright_server(server: dict[str, Any]) -> bool:
    if str(server.get("name", "")).casefold() == "playwright":
        return True
    command = str(server.get("command", "")).casefold()
    arguments = server.get("args", [])
    return _PLAYWRIGHT_PACKAGE in command or (
        isinstance(arguments, list)
        and any(_PLAYWRIGHT_PACKAGE in str(argument).casefold() for argument in arguments)
    )


def _playwright_arguments(arguments: list[str], output_dir: Path) -> list[str]:
    result: list[str] = []
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        if argument == "--output-dir":
            has_value = (
                index + 1 < len(arguments)
                and not arguments[index + 1].startswith("--")
            )
            index += 2 if has_value else 1
            continue
        if not argument.startswith("--output-dir="):
            result.append(argument)
        index += 1
    result.extend(["--output-dir", str(output_dir)])
    return result


def is_read_only_tool(tool_name: str) -> bool:
    """Return whether a tool name clearly identifies a read-only operation."""
    split_camel_case = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", tool_name)
    words = re.findall(r"[a-z0-9]+", split_camel_case.casefold())
    if any(
        word.startswith(verb)
        for word in words
        for verb in _STATE_CHANGING_TOOL_VERBS
    ):
        return False
    return any(
        word.startswith(verb)
        for word in words
        for verb in _READ_ONLY_TOOL_VERBS
    )


def is_sensitive_path(path_value: str) -> bool:
    """Identify credential and messaging databases before reading a path."""
    expanded = os.path.expandvars(os.path.expanduser(path_value))
    unresolved = Path(expanded)
    try:
        resolved = unresolved.resolve(strict=False)
        from loa_storage import config_file_path

        data_dir = config_file_path().parent.resolve(strict=False)
        if resolved.is_relative_to(data_dir):
            return True
    except (OSError, RuntimeError):
        return True
    for candidate in (unresolved, resolved):
        for component in candidate.parts:
            normalized = component.casefold()
            if (
                normalized in _SENSITIVE_PATH_PARTS
                or normalized.startswith(".env.")
                or "token" in normalized
                or "credential" in normalized
            ):
                return True
    return False


def _contains_sensitive_path(value: Any, *, path_argument: bool = False) -> bool:
    if isinstance(value, str):
        return path_argument and is_sensitive_path(value)
    if isinstance(value, list):
        return any(_contains_sensitive_path(item, path_argument=path_argument) for item in value)
    if isinstance(value, dict):
        return any(
            _contains_sensitive_path(
                item, path_argument=path_argument or (
                    isinstance(key, str) and key.casefold() in _PATH_ARGUMENT_NAMES
                )
            )
            for key, item in value.items()
        )
    return False


def format_mcp_server_catalog(servers: list[dict[str, Any]]) -> str:
    """Return one concise description for each enabled MCP server."""
    catalog = []
    for server in servers:
        name = server.get("name")
        if server.get("enabled") is not True or not isinstance(name, str) or not name:
            continue
        summary = _MCP_SERVER_SUMMARIES.get(
            name,
            f"Tools for {name}.",
        )
        catalog.append(f"- {name}: {summary}")
    return "\n".join(sorted(catalog, key=str.casefold))


class MCPManager:
    """Keep enabled MCP servers connected and expose their tools to LOA."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._close_lock = threading.Lock()
        self._reload_lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_thread: threading.Thread | None = None
        self._shutdown_incomplete = False
        self._shutdown_requested = False
        self._stop_markers: set[str] = set()
        self._requested_stop_markers: set[str] = set()
        self._active_process_markers: set[str] = set()
        self._tasks: dict[str, concurrent.futures.Future[None]] = {}
        self._connections: dict[str, ClientSession] = {}
        self._schemas: list[dict[str, Any]] = []
        self._tool_map: dict[str, tuple[str, str]] = {}
        self._statuses: dict[str, dict[str, Any]] = {}
        self._configuration: str | None = None
        self._generation = 0

    def ensure_configured(self, servers: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Connect to enabled servers only when the saved configuration changes."""
        signature = json.dumps(servers, sort_keys=True, ensure_ascii=False)
        with self._lock:
            if self._shutdown_requested:
                raise RuntimeError("The MCP manager is shutting down.")
            configured = self._configuration == signature and all(
                not server["enabled"]
                or self._statuses.get(server["name"], {}).get("status") == "Connected"
                for server in servers
            )
        return self.reload(servers) if not configured else self.statuses()

    def reload(self, servers: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Disconnect old servers and reconnect enabled server configurations."""
        with self._reload_lock:
            return self._reload(servers)

    def _reload(self, servers: list[dict[str, Any]]) -> list[dict[str, Any]]:
        signature = json.dumps(servers, sort_keys=True, ensure_ascii=False)
        with self._lock:
            if self._shutdown_requested:
                raise RuntimeError("The MCP manager is shutting down.")
            self._generation += 1
            generation = self._generation
            old_tasks = list(self._tasks.values())
            stop_markers = tuple(self._stop_markers)
            self._requested_stop_markers.update(stop_markers)
            self._tasks.clear()
            self._connections.clear()
            self._schemas.clear()
            self._tool_map.clear()
            self._configuration = signature
            self._statuses = {
                server["name"]: {
                    "name": server["name"],
                    "enabled": server["enabled"],
                    "status": "Disabled" if not server["enabled"] else "Connecting",
                    "tool_count": 0,
                }
                for server in servers
            }

        failed_markers = self._signal_process_shutdown(stop_markers)
        if failed_markers:
            with self._lock:
                self._requested_stop_markers.difference_update(failed_markers)

        for task in old_tasks:
            task.cancel()
        shutdown_error: Exception | None = None
        for task in old_tasks:
            try:
                task.result(timeout=5)
            except (concurrent.futures.CancelledError, concurrent.futures.TimeoutError):
                if not task.cancelled() and not task.done():
                    shutdown_error = RuntimeError(
                        "An MCP server task did not stop before reload."
                    )
                    break
            except Exception as error:
                shutdown_error = error
                break

        if shutdown_error is None:
            deadline = time.monotonic() + _MCP_SHUTDOWN_TIMEOUT
            while any(Path(marker).exists() for marker in stop_markers):
                if time.monotonic() >= deadline:
                    shutdown_error = RuntimeError(
                        "An MCP server process group did not stop before reload."
                    )
                    break
                time.sleep(0.05)

        if failed_markers:
            shutdown_error = RuntimeError(
                "Could not signal an MCP server process group to stop."
            )
        if shutdown_error is not None:
            logging.getLogger(__name__).error("MCP reload aborted: %s", shutdown_error)
            raise shutdown_error

        if any(server["enabled"] for server in servers):
            self._ensure_loop()
        for server in servers:
            if not server["enabled"]:
                continue
            issue = self._configuration_issue(server)
            if issue:
                self._set_status(server["name"], generation, "Needs configuration", issue)
                continue
            ready = threading.Event()
            with self._lock:
                if self._shutdown_requested:
                    raise RuntimeError("The MCP manager is shutting down.")
                future = asyncio.run_coroutine_threadsafe(
                    self._serve_server(server, generation, ready),
                    self._loop,
                )
                if generation == self._generation:
                    self._tasks[server["name"]] = future
            if not ready.wait(timeout=15):
                self._set_status(
                    server["name"],
                    generation,
                    "Connection timed out",
                    "The server did not respond to list_tools within 15 seconds.",
                )
        return self.statuses()

    def statuses(self) -> list[dict[str, Any]]:
        """Return connection state without exposing configured environment values."""
        with self._lock:
            return [dict(status) for status in self._statuses.values()]

    def tool_schemas(self, include_descriptions: bool = False) -> list[dict[str, Any]]:
        """Return discovered tools using Ollama's function schema format."""
        with self._lock:
            schemas = deepcopy(self._schemas)
        for schema in schemas:
            function = schema.get("function")
            if not isinstance(function, dict):
                continue
            if not include_descriptions:
                function["description"] = "MCP tool."
            parameters = function.get("parameters")
            if isinstance(parameters, dict):
                function["parameters"] = _remove_untrusted_schema_text(
                    parameters,
                    include_descriptions=include_descriptions,
                )
        return schemas

    def tool_info(self, name: str) -> tuple[str, str] | None:
        """Resolve an Ollama-facing name to its MCP server and tool name."""
        with self._lock:
            return self._tool_map.get(name)

    def requires_approval(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
    ) -> bool:
        """Require confirmation unless a connected tool is explicitly read-only."""
        info = self.tool_info(name)
        if info is None or not is_read_only_tool(info[1]):
            return True
        return _contains_sensitive_path(arguments or {})

    def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        approved: bool = False,
        cancellation_event: threading.Event | None = None,
    ) -> str:
        """Execute a read-only MCP call or an explicitly approved action."""
        if self.requires_approval(name, arguments) and not approved:
            raise PermissionError(f"MCP tool requires explicit user approval: {name}")
        info = self.tool_info(name)
        if info is None:
            raise RuntimeError(f"MCP tool is not connected: {name}")
        server_name, remote_name = info
        with self._lock:
            session = self._connections.get(server_name)
            loop = self._loop
        if session is None or loop is None:
            raise RuntimeError(f"MCP server is not connected: {server_name}")
        future = asyncio.run_coroutine_threadsafe(
            session.call_tool(remote_name, arguments),
            loop,
        )
        deadline = time.monotonic() + 120
        try:
            while True:
                if cancellation_event is not None and cancellation_event.is_set():
                    future.cancel()
                    raise RuntimeError("MCP tool call canceled by user.")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    future.cancel()
                    raise RuntimeError(f"MCP tool call timed out: {name}")
                try:
                    result = future.result(timeout=min(0.1, remaining))
                    break
                except concurrent.futures.TimeoutError:
                    continue
        except Exception as error:
            if cancellation_event is not None and cancellation_event.is_set():
                raise RuntimeError("MCP tool call canceled by user.") from error
            if isinstance(error, RuntimeError) and str(error).endswith(
                f"timed out: {name}"
            ):
                raise
            raise RuntimeError(f"MCP tool call failed: {name}: {error}") from error
        if getattr(result, "isError", False):
            raise RuntimeError(self._format_result(result) or f"MCP tool failed: {name}")
        return self._format_result(result)

    def close(
        self, *, timeout: float | None = None, permanent: bool = False
    ) -> None:
        """Stop all connected stdio servers and the manager's event-loop thread."""
        timeout = _MCP_SHUTDOWN_TIMEOUT if timeout is None else timeout
        with self._lock:
            if self._shutdown_requested and not permanent:
                return
            if permanent:
                self._shutdown_requested = True
                markers = tuple(self._stop_markers)
            else:
                markers = ()
        with self._lock:
            self._requested_stop_markers.update(markers)
        self._signal_process_shutdown(markers)
        if not self._close_lock.acquire(timeout=min(timeout, 1)):
            logging.getLogger(__name__).warning("MCP shutdown is already in progress.")
            return
        try:
            with self._lock:
                loop = self._loop
                thread = self._loop_thread
                if self._shutdown_incomplete or loop is None or not loop.is_running():
                    return
                self._generation += 1
                tasks = list(self._tasks.values())
                self._tasks.clear()
                self._connections.clear()
                self._schemas.clear()
                self._tool_map.clear()
                self._statuses.clear()
                self._configuration = None

            for task in tasks:
                task.cancel()

            async def cancel_pending_tasks() -> None:
                current_task = asyncio.current_task()
                pending = [
                    task for task in asyncio.all_tasks()
                    if task is not current_task
                ]
                for task in pending:
                    if not task.cancelling():
                        task.cancel()
                if pending:
                    _, unfinished = await asyncio.wait(
                        pending, timeout=timeout
                    )
                    if unfinished:
                        logging.getLogger(__name__).warning(
                            "MCP shutdown timed out with %d pending tasks; "
                            "server subprocesses may still be running.",
                            len(unfinished),
                        )

            shutdown = asyncio.run_coroutine_threadsafe(cancel_pending_tasks(), loop)
            try:
                shutdown.result(timeout=timeout + 0.1)
            except concurrent.futures.TimeoutError:
                shutdown.cancel()
                logging.getLogger(__name__).warning(
                    "MCP event loop did not finish shutting down in time."
                )
            loop.call_soon_threadsafe(loop.stop)
            if thread is not None:
                thread.join(timeout=min(timeout, 1))
            with self._lock:
                if thread is not None and thread.is_alive():
                    self._shutdown_incomplete = True
                    logging.getLogger(__name__).warning(
                        "MCP event-loop thread did not stop; it will exit with LOA."
                    )
                    return
                loop.close()
                self._loop = None
                self._loop_thread = None
        finally:
            self._close_lock.release()

    def _ensure_loop(self) -> None:
        with self._lock:
            if self._shutdown_requested:
                raise RuntimeError("The MCP manager is shutting down.")
            if self._shutdown_incomplete:
                raise RuntimeError("The previous MCP event loop did not shut down.")
            if self._loop is not None and self._loop.is_running():
                return
            loop = asyncio.new_event_loop()
            thread = threading.Thread(
                target=self._run_loop,
                args=(loop,),
                name="loa-mcp",
                daemon=True,
            )
            self._loop = loop
            self._loop_thread = thread
            thread.start()

    @staticmethod
    def _signal_process_shutdown(markers: tuple[str, ...]) -> list[str]:
        failed: list[str] = []
        for marker in markers:
            try:
                Path(marker).write_text("stop", encoding="ascii")
            except OSError as error:
                failed.append(marker)
                logging.getLogger(__name__).warning(
                    "Could not signal MCP process shutdown: %s", error
                )
        return failed

    @staticmethod
    def _run_loop(loop: asyncio.AbstractEventLoop) -> None:
        asyncio.set_event_loop(loop)
        loop.run_forever()

    async def _serve_server(
        self,
        server: dict[str, Any],
        generation: int,
        ready: threading.Event,
    ) -> None:
        name = server["name"]
        with self._lock:
            if generation != self._generation or self._shutdown_requested:
                ready.set()
                return
        env = {
            **os.environ,
            **{key: value for key, value in server["env"].items() if value},
        }
        marker: str | None = None
        try:
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client

            args = server["args"]
            working_directory = None
            if _is_playwright_server(server):
                working_directory = _playwright_working_directory()
                args = _playwright_arguments(args, working_directory)
            command = server["command"]
            if os.name == "posix":
                descriptor, marker = tempfile.mkstemp(prefix="loa-mcp-")
                os.close(descriptor)
                with self._lock:
                    if generation != self._generation or self._shutdown_requested:
                        Path(marker).unlink(missing_ok=True)
                        ready.set()
                        return
                    self._stop_markers.add(marker)
                args = [
                    "-c", _MCP_PARENT_WATCHDOG, "loa-mcp", str(os.getpid()),
                    marker, command, *args,
                ]
                command = "/bin/sh"
            parameters = StdioServerParameters(
                command=command,
                args=args,
                env=env,
                cwd=working_directory,
            )
            async with stdio_client(parameters) as (read_stream, write_stream):
                if marker is not None:
                    with self._lock:
                        self._active_process_markers.add(marker)
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    response = await session.list_tools()
                    schemas: list[dict[str, Any]] = []
                    mapping: dict[str, tuple[str, str]] = {}
                    for tool in response.tools:
                        model_name = self._model_tool_name(name, tool.name)
                        input_schema = getattr(tool, "inputSchema", None)
                        if not isinstance(input_schema, dict):
                            input_schema = {"type": "object", "properties": {}}
                        if model_name in mapping:
                            raise RuntimeError(
                                f"MCP tool names collide after normalization: {tool.name}"
                            )
                        schemas.append(
                            {
                                "type": "function",
                                "function": {
                                    "name": model_name,
                                    "description": (
                                        tool.description
                                        if isinstance(getattr(tool, "description", None), str)
                                        else "MCP tool."
                                    ),
                                    "parameters": input_schema,
                                },
                            }
                        )
                        mapping[model_name] = (name, tool.name)
                    with self._lock:
                        if generation == self._generation:
                            self._connections[name] = session
                            self._schemas.extend(schemas)
                            self._tool_map.update(mapping)
                            self._statuses[name] = {
                                "name": name,
                                "enabled": True,
                                "status": "Connected",
                                "tool_count": len(schemas),
                            }
                    ready.set()
                    await asyncio.Future()
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self._set_status(name, generation, "Error", str(error) or error.__class__.__name__)
            ready.set()
        finally:
            with self._lock:
                if marker is not None:
                    self._stop_markers.discard(marker)
                    requested_stop = marker in self._requested_stop_markers
                    active_process = marker in self._active_process_markers
                    self._requested_stop_markers.discard(marker)
                    self._active_process_markers.discard(marker)
                    if not requested_stop or not active_process:
                        Path(marker).unlink(missing_ok=True)
                if generation == self._generation:
                    was_connected = (
                        self._statuses.get(name, {}).get("status") == "Connected"
                    )
                    self._connections.pop(name, None)
                    self._schemas = [
                        schema
                        for schema in self._schemas
                        if not schema["function"]["name"].startswith(f"mcp_{name}_")
                    ]
                    self._tool_map = {
                        tool_name: info
                        for tool_name, info in self._tool_map.items()
                        if info[0] != name
                    }
                    if was_connected:
                        self._statuses[name] = {
                            "name": name,
                            "enabled": True,
                            "status": "Disconnected",
                            "tool_count": 0,
                        }

    def _set_status(
        self,
        name: str,
        generation: int,
        status: str,
        error: str | None = None,
    ) -> None:
        with self._lock:
            if generation != self._generation or name not in self._statuses:
                return
            self._statuses[name] = {
                "name": name,
                "enabled": True,
                "status": status,
                "tool_count": 0,
                **({"error": error} if error else {}),
            }

    @staticmethod
    def _configuration_issue(server: dict[str, Any]) -> str | None:
        command = server["command"].strip()
        if not command:
            return "Set a server command."
        if any("<configure-" in argument for argument in server["args"]):
            return "Replace the WhatsApp server placeholder in args."
        if server["name"] == "github" and not (
            server["env"].get("GITHUB_PERSONAL_ACCESS_TOKEN")
            or os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN")
        ):
            return "Set GITHUB_PERSONAL_ACCESS_TOKEN."
        return None

    @staticmethod
    def _model_tool_name(server_name: str, tool_name: str) -> str:
        prefix = re.sub(r"[^a-zA-Z0-9_-]", "_", server_name)
        suffix = re.sub(r"[^a-zA-Z0-9_-]", "_", tool_name)
        return f"mcp_{prefix}_{suffix}"[:64]

    @staticmethod
    def _format_result(result: object) -> str:
        structured = getattr(result, "structuredContent", None)
        if isinstance(result, dict):
            structured = result.get("structuredContent", structured)
        content = (
            result.get("content", [])
            if isinstance(result, dict)
            else getattr(result, "content", [])
        )
        pieces: list[str] = []
        preserved: list[dict[str, Any]] = []
        has_images = False
        for item in content or []:
            if isinstance(item, dict):
                item_type = item.get("type")
                text = item.get("text")
            else:
                item_type = getattr(item, "type", None)
                text = getattr(item, "text", None)
            if item_type == "image":
                if isinstance(item, dict):
                    image = {
                        key: item[key]
                        for key in ("type", "data", "mimeType")
                        if key in item
                    }
                else:
                    dump = getattr(item, "model_dump", None)
                    dumped = dump(mode="json") if callable(dump) else {}
                    image = {
                        key: dumped[key]
                        for key in ("type", "data", "mimeType")
                        if key in dumped
                    }
                    image.setdefault("type", "image")
                    for key in ("data", "mimeType"):
                        value = getattr(item, key, None)
                        if key not in image and value is not None:
                            image[key] = value
                preserved.append(image)
                has_images = True
                continue
            if isinstance(text, str):
                pieces.append(text)
                preserved.append({"type": "text", "text": text})
                continue
            dump = getattr(item, "model_dump", None)
            rendered = (
                json.dumps(dump(mode="json"), ensure_ascii=False)
                if callable(dump)
                else str(item)
            )
            pieces.append(rendered)
            preserved.append({"type": "text", "text": rendered})
        if has_images:
            if structured is not None:
                structured_text = json.dumps(
                    structured, ensure_ascii=False, default=str
                )
                preserved.insert(0, {"type": "text", "text": structured_text})
            return json.dumps({"content": preserved}, ensure_ascii=False, default=str)
        if structured is not None:
            return json.dumps(structured, ensure_ascii=False, default=str)
        return "\n".join(pieces)


def compact_parameter_schema(
    value: Any,
    *,
    untrusted: bool = False,
    include_descriptions: bool = False,
) -> Any:
    """Remove schema annotations without altering property names or literal values."""
    if not isinstance(value, dict):
        return value
    annotations = {"title", "examples", "example", "$comment", "markdowndescription"}
    if untrusted:
        annotations.add("default")
        if not include_descriptions:
            annotations.add("description")
    if include_descriptions:
        annotations.discard("markdowndescription")
    schema_maps = {
        "properties", "patternProperties", "$defs", "definitions", "dependentSchemas",
        "dependencies",
    }
    schema_values = {
        "items", "contains", "not", "if", "then", "else", "additionalProperties",
        "propertyNames", "unevaluatedProperties", "unevaluatedItems", "additionalItems",
        "contentSchema",
    }
    schema_lists = {"allOf", "anyOf", "oneOf", "prefixItems"}
    result: dict[str, Any] = {}
    for key, item in value.items():
        if key.casefold() in annotations:
            continue
        if key in {"required", "properties"} and item == ([] if key == "required" else {}):
            continue
        if key in schema_maps and isinstance(item, dict):
            result[key] = {
                name: compact_parameter_schema(
                    schema,
                    untrusted=untrusted,
                    include_descriptions=include_descriptions,
                )
                for name, schema in item.items()
            }
        elif key in schema_values:
            if isinstance(item, list):
                result[key] = [
                    compact_parameter_schema(
                        schema,
                        untrusted=untrusted,
                        include_descriptions=include_descriptions,
                    )
                    for schema in item
                ]
            else:
                result[key] = compact_parameter_schema(
                    item,
                    untrusted=untrusted,
                    include_descriptions=include_descriptions,
                )
        elif key in schema_lists and isinstance(item, list):
            result[key] = [
                compact_parameter_schema(
                    schema,
                    untrusted=untrusted,
                    include_descriptions=include_descriptions,
                )
                for schema in item
            ]
        elif key == "description" and isinstance(item, str):
            result[key] = item if include_descriptions else " ".join(item.split())
        elif untrusted and key not in {"enum", "const", "required", "dependentRequired"}:
            result[key] = _strip_untrusted_annotations(
                item,
                include_descriptions=include_descriptions,
            )
        else:
            result[key] = item
    return result


def _strip_untrusted_annotations(
    value: Any,
    *,
    include_descriptions: bool = False,
) -> Any:
    if isinstance(value, dict):
        return {
            key: _strip_untrusted_annotations(
                item,
                include_descriptions=include_descriptions,
            )
            for key, item in value.items()
            if key.casefold() not in {
                "title", "examples", "example", "default", "$comment",
            }
            and (include_descriptions or key.casefold() not in {
                "description", "markdowndescription",
            })
        }
    if isinstance(value, list):
        return [
            _strip_untrusted_annotations(item, include_descriptions=include_descriptions)
            for item in value
        ]
    return value


def _remove_untrusted_schema_text(
    value: Any,
    *,
    include_descriptions: bool = False,
) -> Any:
    """Drop MCP-authored prose while preserving the schema's data keys."""
    return compact_parameter_schema(
        value,
        untrusted=True,
        include_descriptions=include_descriptions,
    )


mcp_manager = MCPManager()
atexit.register(mcp_manager.close)
