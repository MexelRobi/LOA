import os
import shlex
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from loa_shell import (
    MAX_SHELL_SESSIONS,
    ShellSessionManager,
    _descendant_pids,
    _process_group_alive,
    normalize_wait_seconds,
)


class ShellSessionTests(unittest.TestCase):
    def setUp(self):
        self.manager = ShellSessionManager()

    def tearDown(self):
        self.manager.close_all()

    def test_split_utf8_sequence_and_incomplete_final_sequence(self):
        output = []
        session = SimpleNamespace(
            process=SimpleNamespace(stdout=SimpleNamespace(fileno=lambda: 7)),
            append=output.append, changed=threading.Condition(),
        )
        with patch("loa_shell.os.read", side_effect=[b"A\xe2", b"\x82", b"\xacB\xf0", b""]):
            self.manager._read_output(session)
        self.assertEqual("".join(output), "A\u20acB\ufffd")

    def assert_process_stopped(self, pid):
        deadline = time.monotonic() + 2
        while True:
            state = subprocess.run(
                ["ps", "-o", "stat=", "-p", str(pid)],
                capture_output=True, text=True, check=False,
            ).stdout.strip()
            if not state or state.startswith("Z"):
                return
            if time.monotonic() >= deadline:
                self.fail(f"Process {pid} is still running: {state}")
            time.sleep(0.02)

    def test_session_preserves_directory_and_environment(self):
        first = self.manager.run(
            "cd /tmp; export LOA_TEST_VALUE=persisted; pwd",
            "build",
            3,
        )
        second = self.manager.run(
            'printf "%s\\n" "$LOA_TEST_VALUE"; pwd',
            "build",
            3,
        )

        self.assertEqual(first["status"], "completed")
        self.assertEqual(first["pwd"], "/tmp")
        self.assertIn("persisted", second["output"])
        self.assertEqual(second["pwd"], "/tmp")

        event = self.manager.run(
            'printf "%s\\n" "$LOA_EVENT_DATA"',
            "build",
            3,
            {"LOA_EVENT_DATA": '{"event":"new_file"}'},
        )
        after_event = self.manager.run(
            'printf "%s\\n" "${LOA_EVENT_DATA-unset}"',
            "build",
            3,
        )
        self.assertIn('{"event":"new_file"}', event["output"])
        self.assertIn("unset", after_event["output"])

    def test_timeout_keeps_command_running_and_interrupt_keeps_session_alive(self):
        result = self.manager.run("sleep 30", "server", 0.1)
        self.assertEqual(result["status"], "running")

        deadline = time.monotonic() + 3
        while not _descendant_pids(self.manager.inspect("server")["pid"]) and time.monotonic() < deadline:
            time.sleep(0.02)
        self.manager.interrupt("server")
        deadline = time.monotonic() + 5
        while self.manager.inspect("server")["running"] and time.monotonic() < deadline:
            time.sleep(0.02)

        self.assertFalse(self.manager.inspect("server")["running"])
        follow_up = self.manager.run("printf alive", "server", 2)
        self.assertEqual(follow_up["status"], "completed")
        self.assertIn("alive", follow_up["output"])

    def test_send_input_reaches_running_interactive_command(self):
        result = self.manager.run("sleep 30", "interactive", 0.1)
        self.assertEqual(result["status"], "running")

        sent = self.manager.send_input("interactive", "hello")
        self.assertIn("running", (sent["status"], sent["running"]))
        self.assertTrue(self.manager.interrupt("interactive")["running"])

    def test_steer_interrupts_only_matching_foreground_command_and_skips_rest(self):
        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, "old-plan")
            script = (
                "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                "print('ready', flush=True); time.sleep(30)"
            )
            command = (
                f"{shlex.quote(sys.executable)} -c {shlex.quote(script)}; "
                f"printf old > {shlex.quote(target)}"
            )
            self.manager.run("sleep 30 &", "steer", 2)
            baseline = _descendant_pids(self.manager.inspect("steer")["pid"])
            results = []
            worker = threading.Thread(target=lambda: results.append(
                self.manager.run(command, "steer", 30)
            ))
            worker.start()
            try:
                deadline = time.monotonic() + 3
                command_id = None
                while time.monotonic() < deadline:
                    command_id = self.manager.active_command_id("steer", command)
                    if command_id and "ready" in self.manager.inspect("steer")["output"]:
                        break
                    time.sleep(0.02)
                self.assertIsNotNone(command_id)
                self.assertFalse(self.manager.interrupt_active_command("steer", "wrong-id"))
                foreground = _descendant_pids(self.manager.inspect("steer")["pid"]) - baseline
                self.assertTrue(foreground)
                with patch("loa_shell.os.kill", wraps=os.kill) as kill:
                    self.assertTrue(self.manager.interrupt_active_command("steer", command_id))
                self.assertTrue(any(call.args[1] == signal.SIGTERM for call in kill.call_args_list))
                self.assertTrue(any(call.args[1] == signal.SIGKILL for call in kill.call_args_list))
                worker.join(3)
                self.assertFalse(worker.is_alive())
                self.assertTrue(results[0]["interrupted_by_steer"])
                self.assertFalse(os.path.exists(target))
                for pid in foreground:
                    self.assert_process_stopped(pid)
                self.assertTrue(baseline & _descendant_pids(self.manager.inspect("steer")["pid"]))
                self.assertIn("alive", self.manager.run("printf alive", "steer", 2)["output"])
            finally:
                if worker.is_alive():
                    self.manager.terminate("steer")
                    worker.join(3)

    def test_stale_steering_token_cannot_interrupt_a_later_command(self):
        started = []
        self.manager.run("printf first", "steer", 2, on_started=lambda _name, token: started.append(token))
        self.manager.run("sleep 30", "steer", 0.1, on_started=lambda _name, token: started.append(token))
        self.assertNotEqual(started[0], started[1])
        self.assertFalse(self.manager.interrupt_active_command("steer", started[0]))
        self.assertTrue(self.manager.inspect("steer")["running"])
        self.assertTrue(self.manager.interrupt_active_command("steer", started[1]))

    def test_background_child_survives_follow_up_commands(self):
        started = self.manager.run("sleep 30 &", "background", 2)
        self.assertEqual(started["status"], "completed")
        self.assertTrue(self.manager.inspect("background")["running"])

        follow_up = self.manager.run("printf ready", "background", 2)
        self.assertEqual(follow_up["status"], "completed")
        self.assertIn("ready", follow_up["output"])
        self.assertTrue(self.manager.inspect("background")["running"])
        child_pids = _descendant_pids(self.manager.inspect("background")["pid"])
        self.assertTrue(child_pids)
        self.assertEqual(self.manager.terminate("background")["status"], "exited")
        for pid in child_pids:
            self.assert_process_stopped(pid)

    def test_wait_duration_above_limit_is_clamped(self):
        result = self.manager.run("printf ok", "default", 31)
        self.assertEqual(result["status"], "completed")

    def test_wait_duration_is_coerced_and_clamped(self):
        self.assertEqual(normalize_wait_seconds(60), 30)
        self.assertEqual(normalize_wait_seconds(5.5), 6)
        self.assertEqual(normalize_wait_seconds("10.0"), 10)

        result = self.manager.run("printf ok", wait_seconds="60")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["output"], "ok")

    def test_group_permission_error_only_ignores_zombies(self):
        with (
            patch("loa_shell.os.killpg", side_effect=PermissionError("denied")),
            patch("loa_shell.subprocess.run") as ps,
        ):
            ps.return_value.stdout = "42 Z\n42 Z+\n"
            self.assertFalse(_process_group_alive(42))
            ps.return_value.stdout = "42 S\n"
            with self.assertRaisesRegex(RuntimeError, "denied"):
                _process_group_alive(42)

    def test_inspection_retains_commands_and_exited_session_until_deleted(self):
        self.manager.run("printf 'out'; printf 'err' >&2", "history", 2)
        snapshot = self.manager.inspect("history")
        self.assertEqual(snapshot["status"], "idle")
        self.assertGreater(snapshot["pid"], 0)
        self.assertEqual(snapshot["commands"], ["printf 'out'; printf 'err' >&2"])
        self.assertIn("outerr", snapshot["output"])
        with self.assertRaisesRegex(ValueError, "Terminate"):
            self.manager.delete("history")
        self.manager.run("exit", "history", 2)
        self.assertEqual(self.manager.inspect("history")["status"], "exited")
        self.assertEqual(len(self.manager.inspect(action="list")), 1)
        with self.assertRaisesRegex(ValueError, "delete"):
            self.manager.run("echo no", "history", 1)
        self.manager.delete("history")
        self.assertEqual(self.manager.inspect("history")["status"], "not_found")
        self.assertEqual(self.manager.run("printf reused", "history", 2)["output"], "reused")

    def test_session_limit_closes_oldest_idle_session_and_its_resources(self):
        self.manager.run("printf first", "named-0", 2)
        oldest = self.manager._sessions["named-0"]
        for index in range(1, MAX_SHELL_SESSIONS + 1):
            self.manager.run("printf ready", f"named-{index}", 2)

        self.assertNotIn("named-0", self.manager._sessions)
        self.assertIsNotNone(oldest.process.poll())
        self.assertTrue(oldest.process.stdin.closed)
        self.assertTrue(oldest.process.stdout.closed)
        self.assertFalse(oldest.reader_thread.is_alive())
        self.assertIn(f"named-{MAX_SHELL_SESSIONS}", self.manager._sessions)
        self.assertEqual(
            sum(name != "default" for name in self.manager._sessions),
            MAX_SHELL_SESSIONS,
        )

    def test_expired_idle_session_is_reaped_with_its_pipes_closed(self):
        self.manager.run("printf ready", "expired", 2)
        expired = self.manager._sessions["expired"]

        with patch("loa_shell.IDLE_SESSION_TTL_SECONDS", 0):
            self.manager.inspect("expired")

        self.assertNotIn("expired", self.manager._sessions)
        self.assertIsNotNone(expired.process.poll())
        self.assertTrue(expired.process.stdin.closed)
        self.assertTrue(expired.process.stdout.closed)
        self.assertFalse(expired.reader_thread.is_alive())

    def test_termination_kills_process_group_with_fallback_and_retains_output(self):
        script = (
            "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
            "print('ready', flush=True); time.sleep(30)"
        )
        command = f"{shlex.quote(sys.executable)} -c {shlex.quote(script)}"
        self.manager.run(command, "worker", 0.1)
        deadline = time.monotonic() + 3
        while "ready" not in self.manager.inspect("worker")["output"] and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertIn("ready", self.manager.inspect("worker")["output"])
        child_pids = _descendant_pids(self.manager.inspect("worker")["pid"])
        self.assertTrue(child_pids)
        with patch("loa_shell.os.killpg", wraps=os.killpg) as killpg:
            result = self.manager.terminate("worker")
        self.assertEqual(result["status"], "exited")
        self.assertTrue(result["terminated"])
        self.assertIn("ready", result["output"])
        self.assertTrue(any(call.args[1] == signal.SIGKILL for call in killpg.call_args_list))
        for pid in child_pids:
            self.assert_process_stopped(pid)
        self.assertEqual(self.manager.delete("worker")["status"], "deleted")


if __name__ == "__main__":
    unittest.main()
