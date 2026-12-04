import time
import unittest

from loa_shell import ShellSessionManager


class ShellSessionTests(unittest.TestCase):
    def setUp(self):
        self.manager = ShellSessionManager()

    def tearDown(self):
        self.manager.close_all()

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

        self.manager.interrupt("server")
        deadline = time.monotonic() + 2
        while self.manager.inspect("server")["running"] and time.monotonic() < deadline:
            time.sleep(0.02)

        self.assertFalse(self.manager.inspect("server")["running"])
        follow_up = self.manager.run("printf alive", "server", 2)
        self.assertEqual(follow_up["status"], "completed")
        self.assertIn("alive", follow_up["output"])

    def test_background_child_survives_follow_up_commands(self):
        started = self.manager.run("sleep 30 &", "background", 2)
        self.assertEqual(started["status"], "completed")
        self.assertTrue(self.manager.inspect("background")["running"])

        follow_up = self.manager.run("printf ready", "background", 2)
        self.assertEqual(follow_up["status"], "completed")
        self.assertIn("ready", follow_up["output"])
        self.assertTrue(self.manager.inspect("background")["running"])

    def test_wait_duration_is_bounded(self):
        with self.assertRaisesRegex(ValueError, "wait_seconds"):
            self.manager.run("echo no", "default", 31)


if __name__ == "__main__":
    unittest.main()
