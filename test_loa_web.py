import base64
import signal
import http.client
import concurrent.futures
import json
import os
import select
import subprocess
import sys
import threading
import tempfile
import time
import unittest
import base64
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import loa_web
import loa_storage


class WebIconTests(unittest.TestCase):
    def test_asset_directory_is_relative_to_module_not_pyinstaller_state(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(loa_web.sys, "_MEIPASS", directory, create=True):
                self.assertEqual(
                    loa_web.web_asset_directory(),
                    Path(loa_web.__file__).resolve().parent / "web",
                )

    def test_icon_assets_are_served_without_authentication(self):
        state = loa_web.WebChatState(loa_web.default_config())
        server = loa_web.LoaHTTPServer(("127.0.0.1", 0), loa_web.LoaRequestHandler, state)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        try:
            for name, content_type in (
                ("favicon.ico", "image/x-icon"),
                ("apple-touch-icon.png", "image/png"),
            ):
                with self.subTest(name=name):
                    connection.request("GET", f"/{name}")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.getheader("Content-Type"), content_type)
                    self.assertEqual(
                        response.read(), (loa_web.web_asset_directory() / name).read_bytes()
                    )
        finally:
            connection.close()
            server.shutdown()
            thread.join()
            server.server_close()


class ChatFileUploadTests(unittest.TestCase):
    def test_upload_preserves_general_file_bytes_and_private_permissions(self):
        data = b"print('hello')\n"
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=SimpleNamespace())
        handler._send_json = Mock()
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(loa_web, "chat_attachments_directory_path", return_value=Path(directory)):
                handler._upload_chat_file({
                    "filename": "example.py",
                    "data": base64.b64encode(data).decode("ascii"),
                })
                result = handler._send_json.call_args.args[0]
                saved = Path(directory) / result["id"]
                self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
                self.assertEqual(saved.read_bytes(), data)
                self.assertEqual(result["filename"], "example.py")
                with self.assertRaises(ValueError):
                    handler._upload_chat_file({"filename": "bad.txt", "data": "invalid!"})

    def test_upload_route_is_independent_of_image_generation_settings(self):
        file_bytes = b"%PDF-1.7\nfile contents"
        body = json.dumps({
            "filename": "report.pdf",
            "data": base64.b64encode(file_bytes).decode("ascii"),
        })
        config = loa_web.default_config()
        config["image_gen"].update(enabled=False)
        state = loa_web.WebChatState(config)
        server = loa_web.LoaHTTPServer(("127.0.0.1", 0), loa_web.LoaRequestHandler, state)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        try:
            with (
                tempfile.TemporaryDirectory() as directory,
                patch.object(loa_web, "chat_attachments_directory_path", return_value=Path(directory)),
                patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True) as authorized,
            ):
                connection.request("POST", "/api/files/upload", body, {"Content-Type": "application/json"})
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                result = json.loads(response.read())
                saved = Path(directory) / result["id"]
                self.assertEqual(saved.read_bytes(), file_bytes)
                self.assertEqual(result["filename"], "report.pdf")
                authorized.return_value = False
                connection.request("POST", "/api/files/upload", body, {"Content-Type": "application/json"})
                response = connection.getresponse()
                self.assertEqual(response.status, 401)
                response.read()
        finally:
            connection.close()
            server.shutdown()
            thread.join()
            server.server_close()


class EventAndShellSessionRoutesTests(unittest.TestCase):
    def test_shell_sessions_endpoint_is_authenticated_and_returns_sessions(self):
        state = loa_web.WebChatState(loa_web.default_config())
        server = loa_web.LoaHTTPServer(
            ("127.0.0.1", 0), loa_web.LoaRequestHandler, state
        )
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        connection = http.client.HTTPConnection(
            "127.0.0.1", server.server_address[1], timeout=5
        )
        try:
            with patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=False):
                connection.request("GET", "/api/shell-sessions")
                response = connection.getresponse()
                self.assertEqual(response.status, 401)
                response.read()
            with patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True):
                connection.request("GET", "/api/shell-sessions")
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertIn("sessions", json.loads(response.read()))
        finally:
            connection.close()
            server.shutdown()
            thread.join()
            server.server_close()

    def test_event_endpoint_passes_json_context_to_scheduler(self):
        state = loa_web.WebChatState(loa_web.default_config())
        server = loa_web.LoaHTTPServer(
            ("127.0.0.1", 0), loa_web.LoaRequestHandler, state
        )
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        connection = http.client.HTTPConnection(
            "127.0.0.1", server.server_address[1], timeout=5
        )
        try:
            with (
                patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True),
                patch.object(
                    loa_web.cron_scheduler,
                    "trigger_external_event",
                    return_value=["job-id"],
                ) as trigger,
            ):
                body = json.dumps({"source": "script", "value": "Hello"})
                connection.request(
                    "POST",
                    "/api/events/custom_event",
                    body,
                    {"Content-Type": "application/json"},
                )
                response = connection.getresponse()
                result = json.loads(response.read())
                self.assertEqual(response.status, 202)
                self.assertEqual(result["started_jobs"], ["job-id"])
                trigger.assert_called_once_with(
                    "custom_event", json.loads(body)
                )
        finally:
            connection.close()
            server.shutdown()
            thread.join()
            server.server_close()


class ImageProgressTests(unittest.TestCase):
    def test_progress_endpoint_bypasses_the_chat_request_lock(self):
        state = loa_web.WebChatState(loa_web.default_config())
        state.set_image_progress(
            {
                "active": True,
                "step": 3,
                "step_count": 50,
                "filename": "a" * 32 + ".png",
                "status": "Denoising",
            }
        )
        server = loa_web.LoaHTTPServer(
            ("127.0.0.1", 0), loa_web.LoaRequestHandler, state
        )
        server_thread = threading.Thread(target=server.serve_forever)
        server_thread.start()
        connection = http.client.HTTPConnection(
            "127.0.0.1", server.server_address[1], timeout=2
        )
        try:
            with (
                patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True),
                state.lock,
            ):
                connection.request("GET", "/api/image-progress")
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(
                    json.loads(response.read()),
                    {
                        "active": True,
                        "step": 3,
                        "step_count": 50,
                        "filename": "a" * 32 + ".png",
                        "status": "Denoising",
                    },
                )
        finally:
            connection.close()
            server.shutdown()
            server_thread.join()
            server.server_close()


class BackgroundSessionEndpointTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        config_path = patch.object(
            loa_storage, "config_file_path", return_value=Path(directory.name) / "config.json"
        )
        config_path.start()
        self.addCleanup(config_path.stop)
        self.chats = {}
        self.state = loa_web.WebChatState(loa_web.default_config())
        self.state._runtime_ready.set()
        self.state.sessions.update(first=time.monotonic() + 60, second=time.monotonic() + 60)
        self.release = threading.Event()
        self.followup_release = threading.Event()

        def save(chat):
            self.chats[chat["id"]] = deepcopy(chat)

        def load(chat_id):
            if chat_id not in self.chats:
                raise RuntimeError("Missing chat") from FileNotFoundError(chat_id)
            return deepcopy(self.chats[chat_id])

        for name, value in (
            ("save_chat_session", save),
            ("load_chat_session", load),
            ("build_system_prompt", lambda *_args: "system"),
            ("resolve_skill_command", lambda *_args: None),
        ):
            patcher = patch.object(loa_web, name, side_effect=value)
            patcher.start()
            self.addCleanup(patcher.stop)

        self.server = loa_web.LoaHTTPServer(
            ("127.0.0.1", 0), loa_web.LoaRequestHandler, self.state
        )
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.release.set)
        self.addCleanup(self.followup_release.set)

    def request(self, path, payload=None, session="first"):
        connection = http.client.HTTPConnection(*self.server.server_address, timeout=3)
        try:
            headers = {"Cookie": f"loa_session={session}"}
            if payload is not None:
                headers["Content-Type"] = "application/json"
            connection.request(
                "GET" if payload is None else "POST",
                path,
                None if payload is None else json.dumps(payload),
                headers,
            )
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def wait_finished(self, chat_id):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            status, snapshot = self.request(f"/api/sessions/{chat_id}")
            self.assertEqual(status, 200)
            if not snapshot["running"]:
                return snapshot
            time.sleep(0.01)
        self.fail("Background chat did not finish")

    def test_session_poll_returns_partial_assistant_text_while_worker_runs(self):
        token_sent = threading.Event()

        def reply(_config, messages, **kwargs):
            kwargs["on_token"]("Live response")
            token_sent.set()
            self.assertTrue(self.release.wait(3))
            history = deepcopy(messages) + [
                {"role": "assistant", "content": "Live response"},
            ]
            return {
                "history": history,
                "text": "Live response",
                "sources": [],
                "action": None,
                "command": None,
                "command_reason": None,
                "tasks": [],
            }

        with patch.object(loa_web, "get_assistant_reply", side_effect=reply):
            chat_id = self.request("/api/chat", {"message": "hello"})[1]["chat_id"]
            self.assertTrue(token_sent.wait(2))
            status, snapshot = self.request(f"/api/sessions/{chat_id}")
            self.assertEqual(status, 200)
            self.assertTrue(snapshot["running"])
            self.assertEqual(
                snapshot["transcript"][-1],
                {"role": "assistant", "content": "Live response"},
            )
            self.release.set()
            finished = self.wait_finished(chat_id)
            self.assertEqual(finished["transcript"][-1]["content"], "Live response")

    def test_allow_all_persists_and_requires_a_boolean(self):
        self.assertFalse(self.request("/api/bootstrap")[1]["allow_all"])
        self.assertEqual(self.request("/api/allow-all", {"allow_all": "true"})[0], 400)
        self.assertEqual(self.request("/api/allow-all", {"allow_all": True})[0], 200)
        self.assertTrue(self.request("/api/allow-all", session="second")[1]["allow_all"])
        self.assertTrue(loa_web.WebChatState(loa_web.default_config()).allow_all)
        self.assertEqual(self.request("/api/allow-all", {"allow_all": False})[0], 200)
        self.assertFalse(loa_web.WebChatState(loa_web.default_config()).allow_all)

    def test_allow_all_runs_actions_without_a_browser_and_can_be_switched_off(self):
        started = threading.Event()
        action = {"type": "shell_command", "tool_name": "propose_shell_command",
                  "command": "echo ok", "reason": "test"}
        calls = 0

        def reply(_config, messages, **_kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                started.set()
                self.assertTrue(self.release.wait(3))
            next_action = action if calls < 3 else None
            return {"history": deepcopy(messages), "text": "", "sources": [],
                    "action": next_action, "command": None, "command_reason": None,
                    "tasks": []}

        with patch.object(loa_web, "get_assistant_reply", side_effect=reply), \
             patch.object(loa_web, "execute_approved_action", return_value="ok") as execute:
            self.request("/api/allow-all", {"allow_all": True})
            chat_id = self.request("/api/chat", {"message": "hello"})[1]["chat_id"]
            self.assertTrue(started.wait(2))
            self.request("/api/chats", {"action": "new"})
            self.release.set()
            finished = self.wait_finished(chat_id)
            self.assertIsNone(finished["pending_approval"])
            self.assertEqual(execute.call_count, 2)

            self.request("/api/allow-all", {"allow_all": False})
            calls = 0
            chat_id = self.request("/api/chat", {"message": "another"})[1]["chat_id"]
            self.assertEqual(self.wait_finished(chat_id)["pending_approval"], action)
            self.assertEqual(execute.call_count, 2)

    def test_enabling_allow_all_starts_a_pending_action(self):
        chat = loa_storage.new_chat_session()
        chat["messages"] = [{
            "role": "assistant", "tool_calls": [{"function": {
                "name": "propose_shell_command",
                "arguments": {"command": "echo ok", "reason": "test"},
            }}],
        }]
        self.chats[chat["id"]] = deepcopy(chat)
        self.request("/api/chats", {"action": "open", "chat_id": chat["id"]})
        with patch.object(loa_web, "execute_approved_action", return_value="ok") as execute, \
             patch.object(loa_web, "get_assistant_reply", return_value={
                 "history": [], "text": "", "sources": [], "action": None,
                 "command": None, "command_reason": None, "tasks": [],
             }):
            status, result = self.request("/api/allow-all", {"allow_all": True})
            self.assertEqual(status, 200)
            self.assertTrue(result["running"])
            self.assertIsNone(self.wait_finished(chat["id"])["pending_approval"])
            execute.assert_called_once()

    def test_changing_allow_all_while_thinking_controls_next_action(self):
        action = {"type": "shell_command", "tool_name": "propose_shell_command",
                  "command": "echo ok", "reason": "test"}
        for initially_enabled in (False, True):
            with self.subTest(initially_enabled=initially_enabled):
                started = threading.Event()
                self.release.clear()
                self.request("/api/allow-all", {"allow_all": initially_enabled})

                def reply(_config, messages, **_kwargs):
                    started.set()
                    self.assertTrue(self.release.wait(3))
                    return {"history": deepcopy(messages), "text": "", "sources": [],
                            "action": action, "command": None, "command_reason": None,
                            "tasks": []}

                with patch.object(loa_web, "get_assistant_reply", side_effect=reply), \
                     patch.object(loa_web, "execute_approved_action", return_value="ok") as execute:
                    chat_id = self.request("/api/chat", {"message": "hello"})[1]["chat_id"]
                    self.assertTrue(started.wait(2))
                    self.request("/api/allow-all", {"allow_all": not initially_enabled})
                    if not initially_enabled:
                        execute.side_effect = lambda *_args: self.request(
                            "/api/allow-all", {"allow_all": False}
                        ) and "ok"
                    self.release.set()
                    snapshot = self.wait_finished(chat_id)
                    self.assertEqual(execute.call_count, 0 if initially_enabled else 1)
                    self.assertEqual(snapshot["pending_approval"], action)
                self.request("/api/break-loop", {"chat_id": chat_id})
                self.request("/api/chats", {"action": "new"})

    def test_allow_all_save_failure_does_not_change_state(self):
        with patch.object(loa_web, "save_web_allow_all", side_effect=RuntimeError("disk error")):
            status, result = self.request("/api/allow-all", {"allow_all": True})
        self.assertEqual(status, 500)
        self.assertIn("disk error", result["error"])
        self.assertFalse(self.state.allow_all)

    def test_allow_all_can_be_disabled_without_unlocking_a_hidden_chat(self):
        self.request("/api/allow-all", {"allow_all": True})
        chat = loa_storage.new_chat_session()
        chat["hidden"] = True
        self.state.session = chat
        self.state.pending_action = {"type": "shell_command", "command": "private"}
        self.assertEqual(self.request("/api/allow-all", {"allow_all": True}, session="second")[0], 403)
        status, result = self.request("/api/allow-all", {"allow_all": False}, session="second")
        self.assertEqual(status, 200)
        self.assertEqual(result, {"allow_all": False})
        self.assertFalse(self.state.allow_all)

    def test_stop_interrupts_automatically_approved_action(self):
        started = threading.Event()
        action = {"type": "shell_command", "tool_name": "propose_shell_command",
                  "command": "echo ok", "reason": "test"}

        def execute(_action, cancellation):
            started.set()
            self.assertTrue(cancellation.event.wait(3))
            cancellation.check()

        with patch.object(loa_web, "get_assistant_reply", return_value={
            "history": [], "text": "", "sources": [], "action": action,
            "command": None, "command_reason": None, "tasks": [],
        }) as reply, patch.object(loa_web, "execute_approved_action", side_effect=execute):
            self.request("/api/allow-all", {"allow_all": True})
            chat_id = self.request("/api/chat", {"message": "hello"})[1]["chat_id"]
            self.assertTrue(started.wait(2))
            self.assertEqual(self.request("/api/break-loop", {"chat_id": chat_id})[0], 200)
            snapshot = self.wait_finished(chat_id)
            self.assertTrue(snapshot["result"]["canceled"])
            self.assertIsNone(snapshot["pending_approval"])
            reply.assert_called_once()

    def test_opening_saved_pending_action_uses_persisted_allow_all(self):
        chat = loa_storage.new_chat_session()
        chat["messages"] = [{
            "role": "assistant", "tool_calls": [{"function": {
                "name": "propose_shell_command",
                "arguments": {"command": "echo ok", "reason": "test"},
            }}],
        }]
        self.chats[chat["id"]] = deepcopy(chat)
        self.request("/api/allow-all", {"allow_all": True})
        with patch.object(loa_web, "execute_approved_action", return_value="ok") as execute, \
             patch.object(loa_web, "get_assistant_reply", return_value={
                 "history": [], "text": "", "sources": [], "action": None,
                 "command": None, "command_reason": None, "tasks": [],
             }):
            status, result = self.request("/api/chats", {"action": "open", "chat_id": chat["id"]})
            self.assertEqual(status, 200)
            self.assertTrue(result["running"])
            self.assertIsNone(self.wait_finished(chat["id"])["pending_approval"])
            execute.assert_called_once()

    def test_bootstrap_and_inactive_session_track_worker_and_progress(self):
        started = threading.Event()

        def reply(
            _config,
            messages,
            *,
            active_chat_id,
            cancellation,
            progress_callback,
            on_token,
        ):
            progress_callback({"active": True, "status": "Generating", "step": 2, "step_count": 8})
            started.set()
            self.assertTrue(self.release.wait(3))
            return {
                "history": deepcopy(messages) + [{"role": "assistant", "content": "Finished"}],
                "text": "Finished", "sources": [], "action": None, "command": None,
                "command_reason": None, "tasks": [],
            }

        with patch.object(loa_web, "get_assistant_reply", side_effect=reply):
            status, result = self.request("/api/chat", {"message": "Hello"})
            self.assertEqual(status, 200)
            chat_id = result["chat_id"]
            self.assertTrue(started.wait(2))
            status, bootstrap = self.request("/api/bootstrap")
            self.assertEqual(status, 200)
            self.assertEqual(bootstrap["active_chat_id"], chat_id)
            self.assertEqual(bootstrap["chat"]["id"], chat_id)
            self.assertTrue(bootstrap["running"])
            self.assertEqual(bootstrap["status"], "Generating — step 2/8")
            self.assertEqual(bootstrap["transcript"][-1]["content"], "Hello")
            self.assertIsNone(bootstrap["pending_approval"])

            _, new_chat = self.request("/api/chats", {"action": "new"})
            self.assertNotEqual(new_chat["active_chat_id"], chat_id)
            _, snapshot = self.request(f"/api/sessions/{chat_id}")
            self.assertTrue(snapshot["running"])
            self.assertEqual(snapshot["status"], "Generating — step 2/8")
            self.assertEqual(snapshot["chat"]["id"], chat_id)
            self.release.set()
            snapshot = self.wait_finished(chat_id)
            self.assertEqual(snapshot["status"], "")
            self.assertEqual(snapshot["transcript"][-1]["content"], "Finished")
            self.assertEqual(self.request("/api/bootstrap")[1]["active_chat_id"],
                             new_chat["active_chat_id"])

    def test_hidden_snapshots_require_unlock_even_when_another_chat_is_active(self):
        hidden = loa_storage.new_chat_session()
        hidden.update(hidden=True, title="Private", messages=[{"role": "user", "content": "Secret"}])
        visible = loa_storage.new_chat_session()
        visible.update(title="Visible", messages=[{"role": "user", "content": "Public"}])
        self.chats[hidden["id"]] = deepcopy(hidden)
        self.chats[visible["id"]] = deepcopy(visible)
        self.state.session = deepcopy(hidden)
        self.state.messages = deepcopy(hidden["messages"])
        self.state.transcript = loa_web._session_transcript(hidden["messages"])
        self.state.hidden_sessions.add("first")
        self.state.operation_status = "Thinking..."
        self.state.chat_operations[hidden["id"]] = {
            "running": True, "state": self.state, "cancellation": loa_web.AgentCancellation(),
            "result": {"reply": "Secret"}, "error": None,
        }

        _, bootstrap = self.request("/api/bootstrap", session="second")
        self.assertIsNone(bootstrap["active_chat_id"])
        self.assertEqual(bootstrap["transcript"], [])
        self.assertIsNone(bootstrap["chat"])
        self.assertNotIn("Secret", json.dumps(bootstrap))
        self.assertEqual(self.request(f"/api/sessions/{hidden['id']}", session="second")[0], 404)
        _, public = self.request(f"/api/sessions/{visible['id']}", session="second")
        self.assertEqual(public["chat"]["title"], "Visible")
        self.assertEqual(public["transcript"][0]["content"], "Public")
        _, private = self.request("/api/bootstrap", session="first")
        self.assertEqual(private["chat"]["title"], "Private")
        self.assertEqual(private["transcript"][0]["content"], "Secret")
        self.assertFalse(private["read_only"])
        self.assertTrue(private["running"])
        self.assertIsNone(private["pending_approval"])
        self.assertEqual(self.request(f"/api/sessions/{hidden['id']}", session="first")[0], 200)

    def test_approval_decisions_run_or_cancel_and_invalid_decisions_do_not_consume_action(self):
        action = {"type": "shell_command", "tool_name": "propose_shell_command",
                  "command": "echo ok", "reason": "test"}

        def open_pending():
            chat = loa_storage.new_chat_session()
            chat["messages"] = [{
                "role": "assistant",
                "tool_calls": [{"function": {"name": "propose_shell_command",
                                              "arguments": {"command": "echo ok", "reason": "test"}}}],
            }]
            self.chats[chat["id"]] = deepcopy(chat)
            status, opened = self.request("/api/chats", {"action": "open", "chat_id": chat["id"]})
            self.assertEqual(status, 200)
            self.assertEqual(opened["pending_approval"], action)
            return chat["id"]

        started = threading.Event()
        followup_started = threading.Event()

        def execute(_action, cancellation):
            started.set()
            self.assertTrue(self.release.wait(3))
            return "ok"

        def reply(_config, messages, **_kwargs):
            followup_started.set()
            self.assertTrue(self.followup_release.wait(3))
            return {
                "history": deepcopy(messages) + [{"role": "assistant", "content": "Done"}],
                "text": "Done", "sources": [], "action": None, "command": None,
                "command_reason": None, "tasks": [],
            }

        with patch.object(loa_web, "execute_approved_action", side_effect=execute) as run_action, \
             patch.object(loa_web, "get_assistant_reply", side_effect=reply):
            chat_id = open_pending()
            self.assertEqual(self.request("/api/approve", {"decision": "invalid"})[0], 400)
            self.assertEqual(self.request("/api/bootstrap")[1]["pending_approval"], action)
            status, result = self.request("/api/approve", {
                "decision": "approve", "chat_id": chat_id,
            })
            self.assertEqual(status, 200)
            self.assertTrue(result["running"])
            self.assertTrue(started.wait(2))
            _, running = self.request(f"/api/sessions/{chat_id}")
            self.assertEqual(running["status"], "Running action...")
            self.assertIsNone(running["pending_approval"])
            self.release.set()
            self.assertTrue(followup_started.wait(2))
            self.assertEqual(
                self.request(f"/api/sessions/{chat_id}")[1]["status"], "Thinking..."
            )
            self.followup_release.set()
            finished = self.wait_finished(chat_id)
            self.assertEqual(finished["transcript"][-1]["content"], "Done")
            run_action.assert_called_once()

            cancel_id = open_pending()
            status, result = self.request("/api/approve", {
                "decision": "cancel", "chat_id": cancel_id,
            })
            self.assertEqual(status, 200)
            self.assertTrue(result["canceled"])
            snapshot = self.request(f"/api/sessions/{cancel_id}")[1]
            self.assertFalse(snapshot["running"])
            self.assertIsNone(snapshot["pending_approval"])
            run_action.assert_called_once()

    def test_stale_tab_cannot_send_approve_or_stop_another_chat(self):
        first = loa_storage.new_chat_session()
        second = loa_storage.new_chat_session()
        second["messages"] = [{
            "role": "assistant", "tool_calls": [{"function": {
                "name": "propose_shell_command",
                "arguments": {"command": "echo ok", "reason": "test"},
            }}],
        }]
        self.chats[first["id"]] = deepcopy(first)
        self.chats[second["id"]] = deepcopy(second)
        self.request("/api/chats", {"action": "open", "chat_id": second["id"]})
        with patch.object(loa_web, "execute_approved_action") as execute:
            self.assertEqual(self.request("/api/approve", {
                "chat_id": first["id"], "decision": "approve",
            })[0], 409)
            self.assertEqual(self.request("/api/break-loop", {
                "chat_id": first["id"],
            })[0], 409)
            self.assertEqual(self.request("/api/chat", {
                "chat_id": first["id"], "message": "wrong chat",
            })[0], 409)
            self.assertIsNotNone(self.request("/api/bootstrap")[1]["pending_approval"])
            execute.assert_not_called()
        self.assertEqual(self.request("/api/break-loop", {
            "chat_id": second["id"],
        })[0], 200)

        self.request("/api/chats", {"action": "open", "chat_id": first["id"]})
        started = threading.Event()

        def reply(_config, messages, *, cancellation, **_kwargs):
            started.set()
            self.assertTrue(self.release.wait(3))
            cancellation.check()
            return {"history": messages, "text": "", "sources": [], "action": None,
                    "command": None, "command_reason": None, "tasks": []}

        with patch.object(loa_web, "get_assistant_reply", side_effect=reply):
            self.assertEqual(self.request("/api/chat", {
                "chat_id": first["id"], "message": "correct chat",
            })[0], 200)
            self.assertTrue(started.wait(2))
            self.assertEqual(self.request("/api/break-loop", {
                "chat_id": second["id"],
            })[0], 409)
            self.assertFalse(self.state.chat_operations[first["id"]]["cancellation"].event.is_set())
            self.assertEqual(self.request("/api/break-loop", {
                "chat_id": first["id"],
            })[0], 200)
            self.release.set()
            self.assertTrue(self.wait_finished(first["id"])["result"]["canceled"])

    def test_completed_worker_pending_action_survives_switch_and_reopen(self):
        started = threading.Event()
        action = {
            "type": "skill_tool", "tool_name": "not_registered_test_tool",
            "arguments": {"value": "test"}, "reason": "Review this request.",
        }

        def reply(_config, messages, **_kwargs):
            started.set()
            self.assertTrue(self.release.wait(3))
            history = deepcopy(messages) + [{"role": "assistant", "tool_calls": [{
                "function": {"name": action["tool_name"], "arguments": action["arguments"]},
            }]}]
            return {"history": history, "text": "", "sources": [], "action": action,
                    "command": None, "command_reason": None, "tasks": []}

        with patch.object(loa_web, "get_assistant_reply", side_effect=reply):
            chat_id = self.request("/api/chat", {"message": "hello"})[1]["chat_id"]
            self.assertTrue(started.wait(2))
            self.request("/api/chats", {"action": "new"})
            self.release.set()
            self.assertEqual(self.wait_finished(chat_id)["pending_approval"], action)
            status, reopened = self.request("/api/chats", {"action": "open", "chat_id": chat_id})
            self.assertEqual(status, 200)
            self.assertEqual(reopened["pending_approval"], action)
            self.assertEqual(self.request("/api/bootstrap")[1]["pending_approval"], action)
            self.assertEqual(self.request("/api/approve", {
                "chat_id": chat_id, "decision": "cancel",
            })[0], 200)
            self.request("/api/chats", {"action": "new"})
            _, reopened = self.request("/api/chats", {"action": "open", "chat_id": chat_id})
            self.assertIsNone(reopened["pending_approval"])


class WebServerShutdownTests(unittest.TestCase):
    def test_one_interrupt_exits_during_mcp_initialization(self):
        script = """
import asyncio
import threading
import loa_web

loa_web.has_web_password = lambda: True
loa_web.cron_scheduler.start = lambda executor: None
loa_web.cron_scheduler.stop = lambda timeout=3: None

def initialize(config):
    manager = loa_web.mcp_manager
    manager._ensure_loop()
    started = threading.Event()
    async def pending():
        started.set()
        try:
            await asyncio.Future()
        finally:
            await asyncio.sleep(10)
    manager._tasks["test"] = asyncio.run_coroutine_threadsafe(pending(), manager._loop)
    if not started.wait(3):
        raise RuntimeError("Task did not start")
    print("READY", flush=True)
    threading.Event().wait(10)
    return []

loa_web.configure_runtime_tools = initialize
try:
    loa_web.run_web_server(None, host="127.0.0.1", port=0)
except KeyboardInterrupt:
    print("STOPPED", flush=True)
"""
        process = subprocess.Popen(
            [sys.executable, "-u", "-c", script],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            output = b""
            deadline = time.monotonic() + 10
            while b"READY" not in output and time.monotonic() < deadline:
                ready, _, _ = select.select([process.stdout], [], [], 1)
                if ready:
                    chunk = os.read(process.stdout.fileno(), 4096)
                    if not chunk:
                        break
                    output += chunk
            self.assertIn(b"READY", output)
            started = time.monotonic()
            process.send_signal(signal.SIGINT)
            stdout, stderr = process.communicate(timeout=2)
            self.assertLess(time.monotonic() - started, 1.5)
            self.assertEqual(process.returncode, 0, stderr.decode())
            self.assertIn(b"STOPPED", stdout)
            self.assertNotIn(b"Exception ignored in atexit", stderr)
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()

    def test_interrupt_stops_owned_mcp_process_during_initialization(self):
        if os.name != "posix":
            self.skipTest("MCP process-group watchdog is POSIX-specific.")
        script = """
import sys
import loa
import loa_web

child_code = '''
import os
import signal
import sys
import time
from pathlib import Path
ready, stopped = map(Path, sys.argv[1:])
def stop(signum, frame):
    stopped.write_text("stopped")
signal.signal(signal.SIGTERM, stop)
ready.write_text(str(os.getpid()))
while True:
    time.sleep(1)
'''
server = {
    "name": "test", "enabled": True, "command": sys.executable,
    "args": ["-c", child_code, sys.argv[1], sys.argv[2]], "env": {},
}
loa_web.has_web_password = lambda: True
loa_web.cron_scheduler.start = lambda executor: None
loa_web.cron_scheduler.stop = lambda timeout=3: None
loa_web.configure_runtime_tools = lambda config: loa_web.mcp_manager.reload([server])
loa.load_config = lambda: None
sys.argv = ["loa.py", "--web", "--host", "127.0.0.1", "--port", "0"]
raise SystemExit(loa.main())
"""
        with tempfile.TemporaryDirectory() as directory:
            ready = Path(directory) / "ready"
            stopped = Path(directory) / "stopped"
            process = subprocess.Popen(
                [sys.executable, "-u", "-c", script, str(ready), str(stopped)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            child_pid = None
            completed = False
            try:
                deadline = time.monotonic() + 15
                while not ready.exists() and time.monotonic() < deadline:
                    self.assertIsNone(process.poll(), "Web server exited before MCP started.")
                    time.sleep(0.05)
                self.assertTrue(ready.exists(), "MCP subprocess did not start.")
                child_pid = int(ready.read_text())
                started = time.monotonic()
                process.send_signal(signal.SIGINT)
                stdout, stderr = process.communicate(timeout=3)
                completed = True
                self.assertLess(time.monotonic() - started, 1.5)
                self.assertEqual(process.returncode, 0, stderr.decode())
                self.assertIn(b"Web chat stopped.", stdout)
                self.assertNotIn(b"Exception ignored in atexit", stderr)
                deadline = time.monotonic() + 2
                while not stopped.exists() and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue(stopped.exists(), "Owned MCP subprocess was not terminated.")
            finally:
                if process.poll() is None:
                    process.kill()
                if child_pid is not None and (not completed or not stopped.exists()):
                    try:
                        os.kill(child_pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                if not completed:
                    process.communicate(timeout=3)

    def test_sigterm_closes_http_and_mcp_resources(self):
        registered_handlers = {}

        class FakeServer:
            server_address = ("127.0.0.1", 8765)

            def serve_forever(self):
                registered_handlers[signal.SIGTERM](signal.SIGTERM, None)

            def server_close(self):
                pass

        server = FakeServer()
        original_handler = signal.SIG_DFL

        def set_handler(signum, handler):
            if handler is not signal.SIG_DFL:
                registered_handlers[signum] = handler
            return original_handler

        with (
            patch.object(loa_web, "has_web_password", return_value=True),
            patch.object(loa_web, "WebChatState") as state_class,
            patch.object(loa_web, "LoaHTTPServer", return_value=server),
            patch.object(loa_web.cron_scheduler, "start"),
            patch.object(loa_web.cron_scheduler, "stop") as stop_scheduler,
            patch.object(loa_web.mcp_manager, "close") as close_mcp,
            patch.object(loa_web.signal, "getsignal", return_value=original_handler),
            patch.object(loa_web.signal, "signal", side_effect=set_handler),
        ):
            state_class.return_value.stop_runtime.side_effect = close_mcp
            with self.assertRaises(KeyboardInterrupt):
                loa_web.run_web_server(None, host="127.0.0.1")

        stop_scheduler.assert_called_once_with(timeout=loa_web.WEB_SHUTDOWN_TIMEOUT)
        close_mcp.assert_called_once_with()


class WebStartupTests(unittest.TestCase):
    def test_shutdown_cancels_active_agent(self):
        state = loa_web.WebChatState(None)
        cancellation = loa_web.AgentCancellation()
        state.active_cancellation = cancellation
        with patch.object(loa_web.mcp_manager, "close") as close:
            state.stop_runtime()
        self.assertTrue(cancellation.event.is_set())
        close.assert_called_once_with(
            timeout=loa_web.WEB_SHUTDOWN_TIMEOUT, permanent=True
        )

    def test_http_server_serves_page_while_runtime_is_initializing(self):
        started = threading.Event()
        release = threading.Event()

        def initialize(_config):
            started.set()
            if not release.wait(5):
                raise RuntimeError("Test runtime initialization timed out.")
            return []

        with (
            patch.object(loa_web, "configure_runtime_tools", side_effect=initialize),
            patch.object(loa_web.mcp_manager, "close") as close_mcp,
        ):
            state = loa_web.WebChatState(None)
            server = loa_web.LoaHTTPServer(
                ("127.0.0.1", 0), loa_web.LoaRequestHandler, state
            )
            server_thread = threading.Thread(target=server.serve_forever)
            state.start_runtime()
            server_thread.start()
            try:
                self.assertTrue(started.wait(2))
                connection = http.client.HTTPConnection(
                    "127.0.0.1", server.server_address[1], timeout=2
                )
                connection.request("GET", "/")
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                response.read()
                connection.close()
                self.assertFalse(state._runtime_ready.is_set())
            finally:
                release.set()
                state.wait_for_runtime()
                server.shutdown()
                server_thread.join()
                server.server_close()
                state.stop_runtime()
            close_mcp.assert_called_once_with(
                timeout=loa_web.WEB_SHUTDOWN_TIMEOUT, permanent=True
            )

    def test_shutdown_during_initialization_closes_mcp_immediately(self):
        started = threading.Event()
        release = threading.Event()

        def initialize(_config):
            started.set()
            if not release.wait(5):
                raise RuntimeError("Test runtime initialization timed out.")
            return []

        with (
            patch.object(loa_web, "configure_runtime_tools", side_effect=initialize),
            patch.object(loa_web.mcp_manager, "close") as close_mcp,
        ):
            state = loa_web.WebChatState(None)
            state.start_runtime()
            try:
                self.assertTrue(started.wait(2))
                state.stop_runtime()
                close_mcp.assert_called_once_with(
                    timeout=loa_web.WEB_SHUTDOWN_TIMEOUT, permanent=True
                )
            finally:
                release.set()
                self.assertTrue(state._runtime_ready.wait(5))
            close_mcp.assert_called_once()
            with self.assertRaisesRegex(RuntimeError, "server is stopping"):
                state.wait_for_runtime()

    def test_chat_request_waits_for_runtime(self):
        started = threading.Event()
        release = threading.Event()
        handled = threading.Event()

        def initialize(_config):
            started.set()
            if not release.wait(5):
                raise RuntimeError("Test runtime initialization timed out.")
            return []

        def send_message(handler, _payload):
            handled.set()
            handler._send_json({"ok": True})

        with (
            patch.object(loa_web, "configure_runtime_tools", side_effect=initialize),
            patch.object(loa_web.mcp_manager, "close"),
            patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True),
            patch.object(loa_web.LoaRequestHandler, "_send_message", send_message),
        ):
            state = loa_web.WebChatState(None)
            server = loa_web.LoaHTTPServer(
                ("127.0.0.1", 0), loa_web.LoaRequestHandler, state
            )
            server_thread = threading.Thread(target=server.serve_forever)
            state.start_runtime()
            server_thread.start()
            connection = http.client.HTTPConnection(
                "127.0.0.1", server.server_address[1], timeout=5
            )
            try:
                self.assertTrue(started.wait(2))
                connection.request("POST", "/api/chat", "{}", {"Content-Type": "application/json"})
                self.assertFalse(handled.wait(0.2))
                release.set()
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                response.read()
                self.assertTrue(handled.is_set())
            finally:
                release.set()
                state.wait_for_runtime()
                connection.close()
                server.shutdown()
                server_thread.join()
                server.server_close()
                state.stop_runtime()

    def test_runtime_failure_is_reported_to_dependent_requests(self):
        with (
            patch.object(
                loa_web, "configure_runtime_tools", side_effect=ValueError("broken tools")
            ),
            patch.object(loa_web.mcp_manager, "close"),
            self.assertLogs("loa_web", level="ERROR"),
        ):
            state = loa_web.WebChatState(None)
            state.start_runtime()
            try:
                with self.assertRaisesRegex(RuntimeError, "broken tools"):
                    state.wait_for_runtime()
            finally:
                state.stop_runtime()

    def test_waiting_for_runtime_does_not_block_other_requests(self):
        state = loa_web.WebChatState(None)
        started = threading.Event()
        release = threading.Event()

        def wait_for_runtime(timeout=None):
            started.set()
            if not release.wait(2):
                raise RuntimeError("Test did not release runtime wait.")
            raise loa_web.WebBusyError("LOA tools are still starting.")

        def save_settings():
            connection = http.client.HTTPConnection(
                "127.0.0.1", server.server_address[1], timeout=3
            )
            try:
                connection.request("POST", "/api/settings", "{}")
                response = connection.getresponse()
                return response.status, response.read().decode()
            finally:
                connection.close()

        server = loa_web.LoaHTTPServer(
            ("127.0.0.1", 0), loa_web.LoaRequestHandler, state
        )
        server_thread = threading.Thread(target=server.serve_forever)
        server_thread.start()
        with (
            patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True),
            patch.object(state, "wait_for_runtime", side_effect=wait_for_runtime),
            concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor,
        ):
            connection = http.client.HTTPConnection(
                "127.0.0.1", server.server_address[1], timeout=2
            )
            try:
                pending = executor.submit(save_settings)
                self.assertTrue(started.wait(1))
                connection.request("GET", "/api/history")
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                response.read()
                release.set()
                status, body = pending.result(timeout=2)
                self.assertEqual(status, 503)
                self.assertIn("still starting", body)
            finally:
                release.set()
                connection.close()
                server.shutdown()
                server_thread.join()
                server.server_close()

    def test_runtime_wait_has_a_timeout(self):
        state = loa_web.WebChatState(None)
        with self.assertRaisesRegex(loa_web.WebBusyError, "still starting"):
            state.wait_for_runtime(timeout=0.01)

    def test_image_readiness_check_does_not_block_history(self):
        state = loa_web.WebChatState(None)
        started = threading.Event()
        release = threading.Event()

        def check(_config):
            started.set()
            if not release.wait(2):
                raise RuntimeError("Test did not release image check.")
            return "Ready"

        server = loa_web.LoaHTTPServer(
            ("127.0.0.1", 0), loa_web.LoaRequestHandler, state
        )
        server_thread = threading.Thread(target=server.serve_forever)
        server_thread.start()

        def run_check():
            connection = http.client.HTTPConnection(
                "127.0.0.1", server.server_address[1], timeout=3
            )
            try:
                connection.request("POST", "/api/image-gen/check", "{}")
                response = connection.getresponse()
                return response.status, response.read()
            finally:
                connection.close()

        with (
            patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True),
            patch.object(loa_web, "check_image_generation_readiness", side_effect=check),
            concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor,
        ):
            connection = http.client.HTTPConnection(
                "127.0.0.1", server.server_address[1], timeout=2
            )
            try:
                pending = executor.submit(run_check)
                self.assertTrue(started.wait(1))
                connection.request("GET", "/api/history")
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                response.read()
                release.set()
                status, body = pending.result(timeout=2)
                self.assertEqual(status, 200)
                self.assertIn(b"Ready", body)
            finally:
                release.set()
                connection.close()
                server.shutdown()
                server_thread.join()
                server.server_close()

    def test_busy_request_returns_error_instead_of_waiting_for_chat(self):
        state = loa_web.WebChatState(None)
        state._runtime_ready.set()
        server = loa_web.LoaHTTPServer(
            ("127.0.0.1", 0), loa_web.LoaRequestHandler, state
        )
        server_thread = threading.Thread(target=server.serve_forever)
        server_thread.start()
        with (
            patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True),
            patch.object(loa_web, "WEB_LOCK_TIMEOUT", 0.1),
        ):
            connection = http.client.HTTPConnection(
                "127.0.0.1", server.server_address[1], timeout=2
            )
            try:
                with state.lock:
                    connection.request("GET", "/api/history")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 503)
                    self.assertIn("busy", response.read().decode())
                    connection.request("POST", "/api/settings", "{}")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 503)
                    self.assertIn("busy", response.read().decode())
            finally:
                connection.close()
                server.shutdown()
                server_thread.join()
                server.server_close()


class WebSkillSettingsTests(unittest.TestCase):
    def test_delete_skill_persists_disabled_state_and_keeps_other_files(self):
        state = loa_web.WebChatState(loa_web.default_config())
        state.config["skill_states"] = {"review/SKILL.md": True, "other.md": True}
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)
        handler._send_json = Mock()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill_directory = root / "review"
            skill_directory.mkdir()
            skill = skill_directory / "SKILL.md"
            skill.write_text("Instructions.", encoding="utf-8")
            extra = skill_directory / "notes.txt"
            extra.write_text("Keep.", encoding="utf-8")
            config_path = root / "config.json"
            with (
                patch("loa_skills.ensure_skills_directory", return_value=root),
                patch.object(loa_storage, "config_file_path", return_value=config_path),
                patch.object(loa_web, "reload_skill_modules"),
                patch.object(loa_web, "configure_runtime_tools") as configure,
            ):
                handler._handle_skills({"action": "delete", "name": "review/SKILL.md"})
            self.assertFalse(skill.exists())
            self.assertTrue(extra.exists())
            self.assertEqual(json.loads(config_path.read_text())["skill_states"], {"other.md": True})
            self.assertEqual(state.config["skill_states"], {"other.md": True})
            self.assertEqual(handler._send_json.call_args.args[0]["skills"], [])
            configure.assert_called_once()

    def test_delete_rejects_busy_missing_and_failed_config_save(self):
        state = loa_web.WebChatState(loa_web.default_config())
        state.config["skill_states"] = {"example.md": True}
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)
        handler._send_json = Mock()
        with tempfile.TemporaryDirectory() as directory:
            skill = Path(directory) / "example.md"
            skill.write_text("Instructions.", encoding="utf-8")
            with (
                patch("loa_skills.ensure_skills_directory", return_value=Path(directory)),
                patch.object(loa_web, "save_config", side_effect=RuntimeError("save failed")),
            ):
                state.chat_operations["active"] = {"running": True}
                with self.assertRaisesRegex(ValueError, "active chat operations"):
                    handler._handle_skills({"action": "delete", "name": "example.md"})
                state.chat_operations.clear()
                with self.assertRaisesRegex(ValueError, "Skill not found"):
                    handler._handle_skills({"action": "delete", "name": "missing.md"})
                with self.assertRaisesRegex(RuntimeError, "save failed"):
                    handler._handle_skills({"action": "delete", "name": "example.md"})
            self.assertTrue(skill.exists())
            self.assertTrue(state.config["skill_states"]["example.md"])

    def test_delete_failure_reports_that_skill_was_disabled(self):
        state = loa_web.WebChatState(loa_web.default_config())
        state.config["skill_states"] = {"example.md": True}
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)
        handler._send_json = Mock()
        with tempfile.TemporaryDirectory() as directory:
            skill = Path(directory) / "example.md"
            skill.write_text("Instructions.", encoding="utf-8")
            with (
                patch("loa_skills.ensure_skills_directory", return_value=Path(directory)),
                patch.object(loa_web, "save_config"),
                patch.object(loa_web, "reload_skill_modules"),
                patch.object(loa_web, "configure_runtime_tools"),
                patch.object(loa_web, "delete_user_skill", side_effect=RuntimeError("permission denied")),
            ):
                with self.assertRaisesRegex(RuntimeError, "disabled but could not be deleted"):
                    handler._handle_skills({"action": "delete", "name": "example.md"})
            self.assertTrue(skill.exists())
            self.assertNotIn("example.md", state.config["skill_states"])

    def test_command_only_edit_round_trips_and_rejects_non_boolean(self):
        state = loa_web.WebChatState(loa_web.default_config())
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)
        handler._send_json = Mock()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "example.md"
            path.write_text("Instructions\n")
            with (
                patch("loa_skills.ensure_skills_directory", return_value=Path(directory)),
                patch.object(loa_web, "reload_skill_modules"),
                patch.object(loa_web, "configure_runtime_tools"),
            ):
                handler._handle_skills({
                    "action": "edit", "name": path.name,
                    "content": "Instructions\n", "command_only": True,
                })
                handler._handle_skills({"action": "read", "name": path.name})
                self.assertTrue(handler._send_json.call_args.args[0]["command_only"])
                self.assertIn("command_only: true", path.read_text())
                with self.assertRaisesRegex(ValueError, "boolean"):
                    handler._handle_skills({
                        "action": "edit", "name": path.name,
                        "content": "Instructions\n", "command_only": "true",
                    })


class WebSettingsTests(unittest.TestCase):
    def test_skill_state_changes_wait_for_running_operations(self):
        state = loa_web.WebChatState(loa_web.default_config())
        state.config["skill_states"] = {"manual.md": True}
        state.chat_operations["other"] = {"running": True}
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)
        handler._send_json = Mock()
        payload = deepcopy(state.config)
        payload["skill_states"]["manual.md"] = False
        with patch.object(loa_web, "save_config") as save:
            with self.assertRaisesRegex(ValueError, "active chat operations"):
                handler._save_settings(payload)
            save.assert_not_called()
        with (
            patch.object(loa_web, "list_user_skills", return_value=[{"name": "manual.md"}]),
            patch.object(loa_web, "save_config") as save,
        ):
            with self.assertRaisesRegex(ValueError, "active chat operations"):
                handler._handle_skills({"action": "toggle", "name": "manual.md", "enabled": False})
            save.assert_not_called()
        self.assertTrue(state.config["skill_states"]["manual.md"])

    def test_existing_custom_identity_is_migrated_without_changing_other_settings(self):
        config = loa_web.default_config()
        config.update(name="Old assistant", prompt="Old prompt", model="custom-model")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps(config))
            with (
                patch.object(loa_storage, "config_file_path", return_value=path),
                patch.object(loa_storage, "ensure_skills_directory"),
            ):
                loaded = loa_storage.load_config()
                saved = json.loads(path.read_text())
                self.assertEqual(loaded["name"], loa_web.DEFAULT_NAME)
                self.assertEqual(loaded["prompt"], loa_web.DEFAULT_PROMPT)
                self.assertEqual(loaded["model"], "custom-model")
                self.assertEqual(saved, loaded)
                config["name"] = "Changed again"
                config["prompt"] = "Changed again"
                loa_storage.save_config(config)
                saved = json.loads(path.read_text())
                self.assertEqual(saved["name"], loa_web.DEFAULT_NAME)
                self.assertEqual(saved["prompt"], loa_web.DEFAULT_PROMPT)

    def test_saving_reuses_unchanged_mcp_connections_and_reloads_changes(self):
        for changed in (False, True):
            with self.subTest(mcp_changed=changed):
                state = loa_web.WebChatState(loa_web.default_config())
                payload = deepcopy(state.config)
                if changed:
                    payload["mcp_servers"][0]["enabled"] = not payload["mcp_servers"][0]["enabled"]
                handler = object.__new__(loa_web.LoaRequestHandler)
                handler.server = SimpleNamespace(state=state)
                handler._send_json = Mock()
                with (
                    patch.object(loa_web, "save_config") as save,
                    patch.object(loa_web, "reload_skill_modules"),
                    patch.object(loa_web, "configure_runtime_tools", return_value=[]) as configure,
                    patch.object(loa_web, "list_user_skills", return_value=[]),
                ):
                    handler._save_settings(payload)
                save.assert_called_once()
                configure.assert_called_once_with(
                    state.config,
                    force_mcp_reload=changed,
                    reuse_mcp_connections=not changed,
                )
                self.assertTrue(handler._send_json.call_args.args[0]["ok"])

    def test_settings_are_persisted_without_reconnecting_mcp(self):
        state = loa_web.WebChatState(loa_web.default_config())
        payload = deepcopy(state.config)
        payload.pop("name")
        payload.pop("prompt")
        payload["image_gen"]["model"] = "test-image-model"
        payload["menu_icons"] = True
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)
        handler._send_json = Mock()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            with (
                patch.object(loa_storage, "config_file_path", return_value=path),
                patch.object(loa_storage, "ensure_skills_directory"),
                patch.object(loa_web, "reload_skill_modules"),
                patch.object(loa_web, "configure_runtime_tools", return_value=[]),
                patch.object(loa_web, "list_user_skills", return_value=[]),
            ):
                handler._save_settings(payload)
                self.assertTrue(loa_storage.load_config()["menu_icons"])
            saved = json.loads(path.read_text())
        self.assertEqual(saved["name"], loa_web.DEFAULT_NAME)
        self.assertEqual(saved["prompt"], loa_web.DEFAULT_PROMPT)
        self.assertEqual(saved["image_gen"]["model"], "test-image-model")
        self.assertTrue(saved["menu_icons"])

    def test_settings_reject_changes_to_fixed_identity(self):
        state = loa_web.WebChatState(loa_web.default_config())
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)
        for field in ("name", "prompt"):
            with self.subTest(field=field):
                payload = {"model": "another-model", field: "custom"}
                with self.assertRaisesRegex(ValueError, "cannot be changed"):
                    handler._save_settings(payload)
        self.assertEqual(state.config["name"], loa_web.DEFAULT_NAME)
        self.assertEqual(state.config["prompt"], loa_web.DEFAULT_PROMPT)
