"""Persistent, named shell sessions for approved commands."""

from __future__ import annotations

import atexit
import os
import re
import shlex
import signal
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field


_SESSION_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
_MAX_BUFFER_CHARS = 100_000
_SENTINEL_PREFIX = "__LOA_DONE_"


def _descendant_pids(parent_pid: int) -> set[int]:
    try:
        result = subprocess.run(
            ["ps", "-axo", "pid=,ppid="],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return set()
    if result.returncode != 0:
        return set()
    children: dict[int, list[int]] = {}
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) != 2:
            continue
        try:
            pid, ppid = int(fields[0]), int(fields[1])
        except ValueError:
            continue
        children.setdefault(ppid, []).append(pid)
    descendants: set[int] = set()
    pending = list(children.get(parent_pid, []))
    while pending:
        pid = pending.pop()
        if pid in descendants:
            continue
        descendants.add(pid)
        pending.extend(children.get(pid, []))
    return descendants


def _process_cwd(pid: int) -> str | None:
    try:
        return os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        pass
    try:
        result = subprocess.run(
            ["lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"],
            capture_output=True,
            text=True,
            timeout=1,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return next(
        (line[1:] for line in result.stdout.splitlines() if line.startswith("n")),
        None,
    )


@dataclass
class _ShellSession:
    name: str
    process: subprocess.Popen[bytes]
    cwd: str
    lock: threading.RLock = field(default_factory=threading.RLock)
    changed: threading.Condition = field(init=False)
    output: str = ""
    output_size: int = 0
    active_command: str | None = None
    active_started: float | None = None
    active_process_baseline: set[int] = field(default_factory=set)
    last_exit_code: int | None = None
    closed: bool = False
    reader_thread: threading.Thread | None = None

    def __post_init__(self) -> None:
        self.changed = threading.Condition(self.lock)

    def append(self, text: str) -> None:
        with self.changed:
            self.output_size += len(text)
            self.output += text
            if len(self.output) > _MAX_BUFFER_CHARS:
                self.output = self.output[-_MAX_BUFFER_CHARS:]
            self.changed.notify_all()

    def read_since(self, cursor: int) -> str:
        with self.lock:
            start = max(0, cursor - (self.output_size - len(self.output)))
            return self.output[start:]


class ShellSessionManager:
    """Keep shell processes alive between separately approved commands."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._sessions: dict[str, _ShellSession] = {}

    @staticmethod
    def _validate_name(session_name: str) -> str:
        if not isinstance(session_name, str) or not _SESSION_NAME.fullmatch(session_name):
            raise ValueError(
                "Shell session names must be 1 to 64 letters, numbers, dots, "
                "underscores, or hyphens."
            )
        return session_name

    def _new_session(self, name: str) -> _ShellSession:
        shell = "/bin/zsh" if os.path.exists("/bin/zsh") else "/bin/bash"
        process = subprocess.Popen(
            [shell, "-l"] if shell.endswith("zsh") else [shell, "--login"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            bufsize=0,
        )
        session = _ShellSession(name=name, process=process, cwd=os.getcwd())
        if process.stdin is None:
            process.kill()
            raise RuntimeError("The shell session input stream is unavailable.")
        process.stdin.write(b"trap ':' INT\n")
        process.stdin.flush()
        session.reader_thread = threading.Thread(
            target=self._read_output,
            args=(session,),
            name=f"loa-shell-reader-{name}",
            daemon=True,
        )
        session.reader_thread.start()
        return session

    def _get_or_create(self, session_name: str) -> _ShellSession:
        name = self._validate_name(session_name)
        with self._lock:
            session = self._sessions.get(name)
            if session is not None and session.process.poll() is None:
                return session
            if session is not None:
                self._sessions.pop(name, None)
            session = self._new_session(name)
            self._sessions[name] = session
            return session

    def _read_output(self, session: _ShellSession) -> None:
        if session.process.stdout is None:
            return
        pending = ""
        marker_pattern = re.compile(
            r"\n" + re.escape(_SENTINEL_PREFIX)
            + r"([a-f0-9]{32})__(-?\d+)\t([^\r\n]*)\r?\n"
        )
        while True:
            try:
                chunk = os.read(session.process.stdout.fileno(), 4096)
            except OSError:
                break
            if not chunk:
                break
            text = chunk.decode("utf-8", errors="replace")
            pending += text
            while True:
                match = marker_pattern.search(pending)
                if match is None:
                    marker_start = "\n" + _SENTINEL_PREFIX
                    hold = 0
                    for length in range(min(len(marker_start), len(pending)), 0, -1):
                        if pending.endswith(marker_start[:length]):
                            hold = length
                            break
                    safe_end = len(pending) - hold
                    if safe_end:
                        session.append(pending[:safe_end])
                        pending = pending[safe_end:]
                    break
                session.append(pending[:match.start()])
                command_id, exit_code, cwd = match.groups()
                with session.changed:
                    if session.active_command == command_id:
                        session.last_exit_code = int(exit_code)
                        session.cwd = cwd
                        session.active_command = None
                        session.active_started = None
                    session.changed.notify_all()
                pending = pending[match.end():]
        if pending:
            session.append(pending)
        with session.changed:
            session.closed = True
            session.active_command = None
            session.active_started = None
            session.changed.notify_all()

    def run(
        self,
        command: str,
        session_name: str = "default",
        wait_seconds: float = 8,
        env: dict[str, str] | None = None,
        cancellation_event: threading.Event | None = None,
    ) -> dict[str, object]:
        if not isinstance(command, str) or not command.strip():
            raise ValueError("A non-empty shell command is required.")
        if (
            not isinstance(wait_seconds, (int, float))
            or isinstance(wait_seconds, bool)
            or not 0 <= wait_seconds <= 30
        ):
            raise ValueError("Shell wait_seconds must be between 0 and 30.")
        session = self._get_or_create(session_name)
        command_id = uuid.uuid4().hex
        with session.changed:
            if session.active_command is not None:
                raise ValueError(f"Shell session {session.name} already has a running command.")
            if session.closed or session.process.poll() is not None:
                raise RuntimeError(f"Shell session {session.name} is not available.")
            cursor = session.output_size
            session.active_process_baseline = _descendant_pids(session.process.pid)
            session.active_command = command_id
            session.active_started = time.monotonic()
            env_assignments: list[str] = []
            if env is not None:
                for key, value in env.items():
                    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) or not isinstance(value, str):
                        raise ValueError("Shell environment names and values must be valid text.")
                    env_assignments.append(f"{key}={shlex.quote(value)}")
            invocation_prefix = (
                " ".join(env_assignments) + " " if env_assignments else ""
            )
            command_line = (
                "trap 'return 130' INT\n"
                "__loa_run_command() { eval \"$1\"; }\n"
                f"{invocation_prefix}__loa_run_command {shlex.quote(command)}\n"
                "__loa_exit=$?\n"
                "trap ':' INT\n"
            )
            wrapper = (
                f"{command_line}"
                f"printf '\\n{_SENTINEL_PREFIX}{command_id}__%s\\t%s\\n' "
                f'"$__loa_exit" "$PWD"\n'
            )
            try:
                if session.process.stdin is None:
                    raise OSError("Shell input stream is unavailable.")
                session.process.stdin.write(wrapper.encode("utf-8"))
                session.process.stdin.flush()
            except OSError as error:
                session.active_command = None
                session.active_started = None
                raise RuntimeError(f"Could not write to shell session {session.name}: {error}") from error
            deadline = time.monotonic() + min(float(wait_seconds), 30)
            interrupted = False
            while session.active_command == command_id and not session.closed:
                if (
                    cancellation_event is not None
                    and cancellation_event.is_set()
                    and not interrupted
                ):
                    self.interrupt(session.name)
                    interrupted = True
                remaining = deadline - time.monotonic()
                if remaining <= 0 and not (
                    cancellation_event is not None and cancellation_event.is_set()
                ):
                    break
                session.changed.wait(min(remaining, 0.1) if remaining > 0 else 0.1)
            running = session.active_command == command_id
            exit_code = session.last_exit_code
            cwd = session.cwd
        return {
            "session_name": session.name,
            "status": "running" if running else "completed",
            "running": running,
            "exit_code": None if running else exit_code,
            "pwd": cwd,
            "output": session.read_since(cursor),
        }

    def inspect(self, session_name: str = "default", action: str = "status") -> dict[str, object] | list[dict[str, object]]:
        if action == "list":
            with self._lock:
                sessions = list(self._sessions.values())
            return [self._snapshot(session) for session in sessions if not session.closed]
        if action not in {"status", "read"}:
            raise ValueError("Shell inspection action must be status, read, or list.")
        name = self._validate_name(session_name)
        with self._lock:
            session = self._sessions.get(name)
        if session is None or session.closed:
            return {
                "session_name": name,
                "status": "not_found",
                "running": False,
                "pwd": None,
                "output": "",
            }
        return self._snapshot(session)

    @staticmethod
    def _snapshot(session: _ShellSession) -> dict[str, object]:
        with session.lock:
            background_processes = _descendant_pids(session.process.pid)
            running = session.active_command is not None or bool(background_processes)
            cwd = _process_cwd(session.process.pid)
            if cwd:
                session.cwd = cwd
            return {
                "session_name": session.name,
                "status": "running" if running else "idle",
                "running": running,
                "background_processes": len(background_processes),
                "pwd": session.cwd,
                "output": session.output[-4000:],
                "last_exit_code": session.last_exit_code,
            }

    def interrupt(self, session_name: str = "default") -> dict[str, object]:
        name = self._validate_name(session_name)
        with self._lock:
            session = self._sessions.get(name)
        if session is None or session.closed:
            raise ValueError(f"Shell session {name} is not active.")
        with session.lock:
            if session.active_command is None:
                return self._snapshot(session)
            try:
                children = (
                    _descendant_pids(session.process.pid)
                    - session.active_process_baseline
                )
                for pid in sorted(children, reverse=True):
                    try:
                        os.kill(pid, signal.SIGINT)
                    except ProcessLookupError:
                        pass
                if not children:
                    os.kill(session.process.pid, signal.SIGINT)
            except ProcessLookupError:
                pass
            except OSError as error:
                raise RuntimeError(
                    f"Could not interrupt shell session {name}: {error}"
                ) from error
        return self._snapshot(session)

    def close(self, session_name: str = "default") -> dict[str, object]:
        name = self._validate_name(session_name)
        with self._lock:
            session = self._sessions.get(name)
        if session is None:
            return {"session_name": name, "status": "not_found", "closed": False}
        process = session.process
        if process.poll() is None:
            try:
                if process.stdin is not None:
                    process.stdin.write(b"exit\n")
                    process.stdin.flush()
                process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                time.sleep(0.1)
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait()
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        with self._lock:
            self._sessions.pop(name, None)
        with session.changed:
            session.closed = True
            session.changed.notify_all()
        if session.reader_thread is not None:
            session.reader_thread.join(timeout=1)
        for stream in (process.stdin, process.stdout):
            if stream is not None:
                stream.close()
        return {"session_name": name, "status": "closed", "closed": True}

    def close_all(self) -> None:
        with self._lock:
            names = list(self._sessions)
        for name in names:
            self.close(name)


shell_sessions = ShellSessionManager()
atexit.register(shell_sessions.close_all)


def run_shell_command(
    command: str,
    session_name: str = "default",
    wait_seconds: float = 8,
    env: dict[str, str] | None = None,
    cancellation_event: threading.Event | None = None,
) -> dict[str, object]:
    return shell_sessions.run(
        command, session_name, wait_seconds, env, cancellation_event
    )


def inspect_shell_session(
    action: str = "status", session_name: str = "default"
) -> dict[str, object] | list[dict[str, object]]:
    return shell_sessions.inspect(session_name, action)


def interrupt_shell_session(session_name: str = "default") -> dict[str, object]:
    return shell_sessions.interrupt(session_name)


def close_shell_session(session_name: str = "default") -> dict[str, object]:
    return shell_sessions.close(session_name)
