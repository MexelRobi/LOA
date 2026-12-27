"""Persistent, named shell sessions for approved commands."""

from __future__ import annotations

import atexit
import codecs
import math
import os
import re
import shlex
import signal
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable


_SESSION_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
_MAX_BUFFER_CHARS = 100_000
_SENTINEL_PREFIX = "__LOA_DONE_"
MAX_SHELL_SESSIONS = 12
IDLE_SESSION_TTL_SECONDS = 900


def normalize_wait_seconds(value: object) -> int:
    if isinstance(value, bool):
        raise ValueError("Shell wait_seconds must be numeric.")
    try:
        seconds = float(value)
        if not math.isfinite(seconds):
            raise ValueError
        return max(0, min(30, int(round(seconds))))
    except (OverflowError, TypeError, ValueError) as error:
        raise ValueError("Shell wait_seconds must be numeric.") from error


def _descendant_pids(
    parent_pid: int, *, excluded_roots: set[int] | None = None, strict: bool = False
) -> set[int]:
    try:
        result = subprocess.run(
            ["ps", "-axo", "pid=,ppid="],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        if strict:
            raise RuntimeError(f"Could not inspect shell processes: {error}") from error
        return set()
    if result.returncode != 0:
        if strict:
            raise RuntimeError("Could not inspect shell processes.")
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
    excluded = excluded_roots or set()
    while pending:
        pid = pending.pop()
        if pid in descendants or pid in excluded:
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


def _process_group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError as error:
        # macOS can report EPERM for a group containing only zombies.
        try:
            result = subprocess.run(
                ["ps", "-axo", "pgid=,stat="],
                capture_output=True,
                text=True,
                timeout=2,
                check=True,
            )
        except (OSError, subprocess.SubprocessError) as ps_error:
            raise RuntimeError(f"Could not inspect process group {pgid}: {ps_error}") from ps_error
        states = [
            fields[1]
            for line in result.stdout.splitlines()
            if len(fields := line.split()) == 2 and fields[0] == str(pgid)
        ]
        if all(state.startswith("Z") for state in states):
            return False
        raise RuntimeError(f"Could not inspect process group {pgid}: {error}") from error
    except OSError as error:
        raise RuntimeError(f"Could not inspect process group {pgid}: {error}") from error


@dataclass
class _ShellSession:
    name: str
    process: subprocess.Popen[bytes]
    cwd: str
    created_at: float = field(default_factory=time.monotonic)
    last_activity: float = field(default_factory=time.monotonic)
    lock: threading.RLock = field(default_factory=threading.RLock)
    changed: threading.Condition = field(init=False)
    output: str = ""
    output_size: int = 0
    active_command: str | None = None
    active_command_text: str | None = None
    steered_command: str | None = None
    active_started: float | None = None
    active_process_baseline: set[int] = field(default_factory=set)
    last_exit_code: int | None = None
    commands: list[str] = field(default_factory=list)
    terminating: bool = False
    terminated: bool = False
    closed: bool = False
    cleanup_pending: bool = False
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
        self._pruning = False

    @staticmethod
    def _close_pipes(session: _ShellSession) -> None:
        try:
            if session.process.stdin is not None:
                session.process.stdin.close()
        finally:
            try:
                if session.process.stdout is not None:
                    session.process.stdout.close()
            finally:
                if session.process.stderr is not None:
                    session.process.stderr.close()

    def _prune_idle_sessions(self) -> None:
        with self._lock:
            if self._pruning:
                return
            self._pruning = True
            now = time.monotonic()
            expired = []
            for session in self._sessions.values():
                with session.lock:
                    idle = (
                        session.active_command is None
                        and not session.terminating
                        and not session.cleanup_pending
                    )
                    if idle and now - session.last_activity >= IDLE_SESSION_TTL_SECONDS:
                        session.cleanup_pending = True
                        expired.append(session.name)
        try:
            for name in expired:
                try:
                    self.close(name)
                except Exception:
                    with self._lock:
                        session = self._sessions.get(name)
                        if session is not None:
                            with session.lock:
                                session.cleanup_pending = False
                    raise
        finally:
            with self._lock:
                for name in expired:
                    session = self._sessions.get(name)
                    if session is not None:
                        with session.lock:
                            session.cleanup_pending = False
            with self._lock:
                self._pruning = False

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
        self._prune_idle_sessions()
        with self._lock:
            session = self._sessions.get(name)
            if session is not None:
                if (
                    session.process.poll() is None
                    and not session.terminating
                    and not session.cleanup_pending
                ):
                    return session
                raise ValueError(f"Shell session {name} has exited or is terminating; delete it before reusing its name.")
            if name != "default":
                named_sessions = [
                    candidate
                    for candidate_name, candidate in self._sessions.items()
                    if candidate_name != "default" and candidate.process.poll() is None
                ]
                while len(named_sessions) >= MAX_SHELL_SESSIONS:
                    idle_sessions = []
                    for candidate in named_sessions:
                        with candidate.lock:
                            if (
                                candidate.active_command is None
                                and not candidate.terminating
                                and not candidate.cleanup_pending
                            ):
                                idle_sessions.append(candidate)
                    if not idle_sessions:
                        raise ValueError(
                            f"Maximum of {MAX_SHELL_SESSIONS} persistent shell sessions reached; "
                            "all sessions are running commands."
                        )
                    oldest = min(idle_sessions, key=lambda candidate: candidate.created_at)
                    with oldest.lock:
                        oldest.cleanup_pending = True
                    try:
                        self.close(oldest.name)
                    except Exception:
                        with oldest.lock:
                            oldest.cleanup_pending = False
                        raise
                    named_sessions = [
                        candidate
                        for candidate_name, candidate in self._sessions.items()
                        if candidate_name != "default" and candidate.process.poll() is None
                    ]
            session = self._new_session(name)
            self._sessions[name] = session
            return session

    def _read_output(self, session: _ShellSession) -> None:
        if session.process.stdout is None:
            return
        pending = ""
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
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
            text = decoder.decode(chunk)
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
                        session.active_command_text = None
                        session.active_started = None
                        session.last_activity = time.monotonic()
                    session.changed.notify_all()
                pending = pending[match.end():]
        pending += decoder.decode(b"", final=True)
        if pending:
            session.append(pending)
        with session.changed:
            session.closed = True
            session.active_command = None
            session.active_command_text = None
            session.active_started = None
            session.changed.notify_all()

    def run(
        self,
        command: str,
        session_name: str = "default",
        wait_seconds: float | int | str = 8,
        env: dict[str, str] | None = None,
        cancellation_event: threading.Event | None = None,
        on_started: Callable[[str, str], None] | None = None,
    ) -> dict[str, object]:
        if not isinstance(command, str) or not command.strip():
            raise ValueError("A non-empty shell command is required.")
        wait_seconds = normalize_wait_seconds(wait_seconds)
        session = self._get_or_create(session_name)
        command_id = uuid.uuid4().hex
        with session.changed:
            if session.cleanup_pending:
                raise ValueError(f"Shell session {session.name} is being cleaned up.")
            if session.active_command is not None:
                raise ValueError(f"Shell session {session.name} already has a running command.")
            if session.closed or session.process.poll() is not None:
                raise RuntimeError(f"Shell session {session.name} is not available.")
            if session.terminating:
                raise ValueError(f"Shell session {session.name} is terminating.")
            cursor = session.output_size
            env_assignments: list[str] = []
            if env is not None:
                for key, value in env.items():
                    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) or not isinstance(value, str):
                        raise ValueError("Shell environment names and values must be valid text.")
                    env_assignments.append(f"{key}={shlex.quote(value)}")
            session.active_process_baseline = _descendant_pids(session.process.pid, strict=True)
            session.active_command = command_id
            session.active_command_text = command
            session.steered_command = None
            session.active_started = time.monotonic()
            session.last_activity = session.active_started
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
                session.commands.append(command)
                if on_started is not None:
                    on_started(session.name, command_id)
            except OSError as error:
                session.active_command = None
                session.active_command_text = None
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
            steered = session.steered_command == command_id
        return {
            "session_name": session.name,
            "status": "running" if running else "completed",
            "running": running,
            "exit_code": None if running else exit_code,
            "pwd": cwd,
            "output": session.read_since(cursor),
            "interrupted_by_steer": steered,
        }

    def active_command_id(self, session_name: str, command: str) -> str | None:
        self._prune_idle_sessions()
        name = self._validate_name(session_name)
        with self._lock:
            session = self._sessions.get(name)
        if session is None:
            return None
        with session.lock:
            if session.active_command_text != command or session.closed:
                return None
            return session.active_command

    def interrupt_active_command(self, session_name: str, command_id: str) -> bool:
        """Stop only the identified foreground command, preserving the shell session."""
        self._prune_idle_sessions()
        name = self._validate_name(session_name)
        with self._lock:
            session = self._sessions.get(name)
        if session is None:
            return False
        with session.changed:
            if session.closed or session.process.poll() is not None or session.active_command != command_id:
                return False
            children = _descendant_pids(
                session.process.pid, excluded_roots=session.active_process_baseline, strict=True
            )
            try:
                try:
                    os.kill(session.process.pid, signal.SIGINT)
                except ProcessLookupError:
                    return False
                session.steered_command = command_id
                for pid in children:
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                deadline = time.monotonic() + 1
                while session.active_command == command_id and not session.closed:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    session.changed.wait(min(remaining, 0.05))
                if session.active_command == command_id and not session.closed:
                    children = _descendant_pids(
                        session.process.pid, excluded_roots=session.active_process_baseline, strict=True
                    )
                    for pid in children:
                        try:
                            os.kill(pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    deadline = time.monotonic() + 1
                    while session.active_command == command_id and not session.closed:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise RuntimeError(f"Could not stop the active command in shell session {name}.")
                        session.changed.wait(min(remaining, 0.05))
                return True
            except OSError as error:
                raise RuntimeError(f"Could not interrupt the active command in shell session {name}: {error}") from error

    def inspect(self, session_name: str = "default", action: str = "status") -> dict[str, object] | list[dict[str, object]]:
        self._prune_idle_sessions()
        if action == "list":
            with self._lock:
                sessions = list(self._sessions.values())
            return [self._snapshot(session) for session in sessions]
        if action not in {"status", "read"}:
            raise ValueError("Shell inspection action must be status, read, or list.")
        name = self._validate_name(session_name)
        with self._lock:
            session = self._sessions.get(name)
        if session is None:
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
            exited = session.process.poll() is not None or session.closed
            background_processes = _descendant_pids(session.process.pid) if not exited else set()
            running = not exited and (session.active_command is not None or bool(background_processes))
            cwd = _process_cwd(session.process.pid) if not exited else None
            if cwd:
                session.cwd = cwd
            return {
                "session_name": session.name,
                "status": "exited" if exited else ("running" if running else "idle"),
                "running": running,
                "pid": session.process.pid,
                "commands": list(session.commands),
                "terminated": session.terminated,
                "background_processes": len(background_processes),
                "pwd": session.cwd,
                "output": session.output[-4000:],
                "last_exit_code": session.last_exit_code,
            }

    def send_input(self, session_name: str = "default", input_text: str = "") -> dict[str, object]:
        """Write input to a persistent shell and return its current status."""
        name = self._validate_name(session_name)
        if not isinstance(input_text, str):
            raise ValueError("Shell input must be text.")
        if "\x00" in input_text:
            raise ValueError("Shell input cannot contain null bytes.")
        self._prune_idle_sessions()
        with self._lock:
            session = self._sessions.get(name)
        if session is None or session.closed:
            raise ValueError(f"Shell session {name} is not active.")
        with session.lock:
            if session.closed or session.terminating or session.process.poll() is not None:
                raise ValueError(f"Shell session {name} is not active.")
            if session.process.stdin is None:
                raise RuntimeError(f"Shell session {name} input stream is unavailable.")
            payload = input_text if input_text.endswith("\n") else input_text + "\n"
            try:
                session.process.stdin.write(payload.encode("utf-8"))
                session.process.stdin.flush()
                session.last_activity = time.monotonic()
            except (BrokenPipeError, OSError) as error:
                raise RuntimeError(f"Could not send input to shell session {name}: {error}") from error
        return self._snapshot(session)

    def interrupt(self, session_name: str = "default") -> dict[str, object]:
        self._prune_idle_sessions()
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

    def terminate(self, session_name: str = "default") -> dict[str, object]:
        self._prune_idle_sessions()
        name = self._validate_name(session_name)
        with self._lock:
            session = self._sessions.get(name)
            if session is None:
                raise ValueError(f"Shell session {name} was not found.")
            with session.lock:
                if session.terminating:
                    raise ValueError(f"Shell session {name} is already terminating.")
                if session.terminated:
                    return self._snapshot(session)
                session.terminating = True
        process = session.process
        try:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            except PermissionError:
                if _process_group_alive(process.pid):
                    raise
            deadline = time.monotonic() + 1
            while time.monotonic() < deadline:
                if not _process_group_alive(process.pid):
                    break
                time.sleep(0.02)
            else:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    if _process_group_alive(process.pid):
                        raise
            process.wait(timeout=2)
            if session.reader_thread is not None:
                session.reader_thread.join(timeout=1)
            with session.changed:
                session.terminated = True
                session.closed = True
                session.changed.notify_all()
            return self._snapshot(session)
        except (OSError, subprocess.SubprocessError) as error:
            raise RuntimeError(f"Could not terminate shell session {name}: {error}") from error
        finally:
            with session.lock:
                session.terminating = False

    def delete(self, session_name: str = "default") -> dict[str, object]:
        self._prune_idle_sessions()
        name = self._validate_name(session_name)
        with self._lock:
            session = self._sessions.get(name)
            if session is None:
                raise ValueError(f"Shell session {name} was not found.")
            with session.lock:
                if session.terminating or session.process.poll() is None:
                    raise ValueError(f"Terminate shell session {name} before deleting it.")
                if not session.terminated and _process_group_alive(session.process.pid):
                    raise ValueError(f"Terminate shell session {name} before deleting it.")
                self._sessions.pop(name)
        try:
            if session.reader_thread is not None:
                session.reader_thread.join(timeout=1)
        finally:
            self._close_pipes(session)
        return {"session_name": name, "status": "deleted", "deleted": True}

    def close(self, session_name: str = "default") -> dict[str, object]:
        self._prune_idle_sessions()
        name = self._validate_name(session_name)
        with self._lock:
            session = self._sessions.get(name)
            if session is None:
                return {"session_name": name, "status": "not_found", "closed": False}
        try:
            self.terminate(name)
            self.delete(name)
        finally:
            self._close_pipes(session)
        return {"session_name": name, "status": "closed", "closed": True}

    def close_all(self) -> None:
        with self._lock:
            names = list(self._sessions)
        errors: list[tuple[str, Exception]] = []
        for name in names:
            try:
                self.close(name)
            except Exception as error:
                errors.append((name, error))
        if errors:
            details = "; ".join(f"{name}: {error}" for name, error in errors)
            raise RuntimeError(f"Could not close all shell sessions: {details}") from errors[0][1]


shell_sessions = ShellSessionManager()
atexit.register(shell_sessions.close_all)


def run_shell_command(
    command: str,
    session_name: str = "default",
    wait_seconds: float | int | str = 8,
    env: dict[str, str] | None = None,
    cancellation_event: threading.Event | None = None,
    on_started: Callable[[str, str], None] | None = None,
) -> dict[str, object]:
    return shell_sessions.run(
        command, session_name, wait_seconds, env, cancellation_event, on_started
    )


def inspect_shell_session(
    action: str = "status", session_name: str = "default"
) -> dict[str, object] | list[dict[str, object]]:
    return shell_sessions.inspect(session_name, action)


def send_shell_input(session_name: str = "default", input_text: str = "") -> dict[str, object]:
    return shell_sessions.send_input(session_name, input_text)


def interrupt_shell_session(session_name: str = "default") -> dict[str, object]:
    return shell_sessions.interrupt(session_name)


def close_shell_session(session_name: str = "default") -> dict[str, object]:
    return shell_sessions.close(session_name)
