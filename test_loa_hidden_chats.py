import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import loa_storage
import loa_agent
import loa_config
import loa_ui
import loa_web
from unittest.mock import Mock


class HiddenChatTestCase(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        patcher = patch.object(
            loa_storage, "config_file_path", return_value=Path(self.directory.name) / "config.json"
        )
        patcher.start()
        self.addCleanup(patcher.stop)


class HiddenChatStorageTests(HiddenChatTestCase):
    def test_query_searches_all_chats_while_latest_selects_latest(self):
        older = loa_storage.new_chat_session()
        older["title"] = "Architecture planning"
        older["messages"] = [
            {"role": "user", "content": "We selected the cobalt database."}
        ]
        loa_storage.save_chat_session(older)
        newer = loa_storage.new_chat_session()
        newer["title"] = "Garden planning"
        newer["messages"] = [{"role": "user", "content": "Plant roses."}]
        loa_storage.save_chat_session(newer)
        with patch.object(loa_storage, "_timestamp", return_value="2099-01-01T00:00:00+00:00"):
            loa_storage.save_chat_session(newer)

        index = loa_storage._read_chat_index()
        next(item for item in index if item["id"] == older["id"])["keywords"].append("meridian")
        loa_storage._write_chat_index(index)
        self.assertIn("Architecture planning", loa_storage.recall_past_chat(query="cobalt database"))
        self.assertIn("Architecture planning", loa_storage.recall_past_chat(query="architecture"))
        self.assertIn("Architecture planning", loa_storage.recall_past_chat(query="meridian"))
        self.assertIn("Garden planning", loa_storage.recall_past_chat("latest"))
        self.assertIn("Garden planning", loa_storage.recall_past_chat("latest", "cobalt"))
        self.assertIn("No saved chat matches query", loa_storage.recall_past_chat(query="nonexistent"))
        self.assertIn("Garden planning", loa_storage.recall_past_chat())

        older["archived"] = True
        loa_storage.save_chat_session(older)
        self.assertIn("No saved chat matches query", loa_storage.recall_past_chat(query="cobalt database"))

    def test_agent_query_only_recall_searches_saved_chats(self):
        chat = loa_storage.new_chat_session()
        chat["messages"] = [{"role": "user", "content": "The project uses cobalt storage."}]
        loa_storage.save_chat_session(chat)
        tool_response = {"tool_calls": [{"function": {
            "name": "recall_past_chat", "arguments": {"query": "cobalt storage"},
        }}]}
        with (
            patch("loa_agent.configure_runtime_tools"),
            patch("loa_agent.ollama.Client", return_value=Mock()),
            patch("loa_agent._request_assistant_message", side_effect=[
                (tool_response, True), ({"content": "Found it."}, True),
            ]),
        ):
            reply = loa_agent.get_assistant_reply(
                loa_config.default_config(),
                [{"role": "user", "content": "What did we use for storage?"}],
                active_chat_id="a" * 32,
            )
        result = next(item for item in reply["history"] if item.get("tool_name") == "recall_past_chat")
        self.assertIn("cobalt storage", result["content"])

    def test_query_finds_short_unicode_terms_inside_long_messages(self):
        chat = loa_storage.new_chat_session()
        chat["messages"] = [
            {"role": "user", "content": "x" * 3000 + " café search project"},
        ]
        loa_storage.save_chat_session(chat)
        for query in ("café", "search"):
            result = loa_storage.recall_past_chat(query=query)
            self.assertIn(query, result)
            self.assertLessEqual(len(result), 1200)

    def test_latest_breaks_timestamp_ties_using_last_saved_file(self):
        first = loa_storage.new_chat_session()
        second = loa_storage.new_chat_session()
        first["messages"] = [{"role": "user", "content": "First chat."}]
        second["messages"] = [{"role": "user", "content": "Second chat."}]
        with patch.object(loa_storage, "_timestamp", return_value="2026-01-01T00:00:00+00:00"):
            loa_storage.save_chat_session(first)
            loa_storage.save_chat_session(second)
        first_path = loa_storage.chats_directory_path() / f"{first['id']}.json"
        second_path = loa_storage.chats_directory_path() / f"{second['id']}.json"
        os.utime(first_path, (100, 100))
        os.utime(second_path, (200, 200))
        self.assertIn("Second chat", loa_storage.recall_past_chat("latest"))

    def test_approved_recall_preserves_current_chat_selector(self):
        chat = loa_storage.new_chat_session()
        chat["messages"] = [{"role": "user", "content": "We chose amber storage."}]
        loa_storage.save_chat_session(chat)
        history = [{"role": "assistant", "tool_calls": [{"function": {
            "name": "recall_past_chat",
            "arguments": {"chat_id": "current", "query": "amber storage"},
        }}]}]
        action = loa_agent.restore_pending_action(history, chat["id"])
        self.assertIn("amber storage", loa_agent.execute_approved_action(action))

    def test_active_chat_can_be_recalled_without_becoming_a_past_chat(self):
        chat = loa_storage.new_chat_session()
        chat["title"] = "Active conversation"
        chat["messages"] = [
            {"role": "user", "content": "The launch code is amber lantern."},
            {"role": "assistant", "content": "I will keep that in mind."},
        ]
        loa_storage.save_chat_session(chat)

        catalog = loa_storage.build_chat_catalog(active_chat_id=chat["id"])
        self.assertIn("chat_id='current'", catalog)
        self.assertIn(chat["id"], catalog)
        self.assertIn(
            "amber lantern",
            loa_storage.recall_past_chat(
                "current",
                "launch code",
                exclude_chat_id=chat["id"],
                current_chat_id=chat["id"],
            ),
        )
        self.assertIn(
            "No saved chat matches",
            loa_storage.recall_past_chat(
                "latest",
                exclude_chat_id=chat["id"],
                current_chat_id=chat["id"],
            ),
        )
        for selector in (None, chat["id"], "Active conversation"):
            self.assertIn(
                "amber lantern",
                loa_storage.recall_past_chat(
                    selector, "launch code",
                    exclude_chat_id=chat["id"], current_chat_id=chat["id"],
                ),
            )

        chat["hidden"] = True
        loa_storage.save_chat_session(chat)
        self.assertNotIn(
            "amber lantern",
            loa_storage.recall_past_chat(
                "current",
                "launch code",
                exclude_chat_id=chat["id"],
                current_chat_id=chat["id"],
            ),
        )

    def test_pin_and_hidden_chat_persist_without_recall_leaks(self):
        with self.assertRaises(ValueError):
            loa_storage.set_hidden_chat_pin("12")
        with patch.object(loa_storage.secrets, "token_bytes", return_value=bytes.fromhex("1234" * 8)):
            loa_storage.set_hidden_chat_pin("1234")
        self.assertFalse(loa_storage.verify_hidden_chat_pin("1235"))
        self.assertTrue(loa_storage.verify_hidden_chat_pin("1234"))
        with self.assertRaises(ValueError):
            loa_storage.set_hidden_chat_pin("5678")
        pin_path = Path(self.directory.name) / "hidden_chat_pin.json"
        pin_data = json.loads(pin_path.read_text())
        self.assertEqual(set(pin_data), {"salt", "verifier"})
        self.assertEqual(len(bytes.fromhex(pin_data["salt"])), 16)
        self.assertEqual(len(bytes.fromhex(pin_data["verifier"])), 64)
        self.assertNotIn("1234", pin_data.values())
        self.assertEqual(pin_path.stat().st_mode & 0o777, 0o600)

        chat = loa_storage.new_chat_session()
        chat["messages"] = [{"role": "user", "content": "Secret project details"}]
        chat["hidden"] = True
        loa_storage.save_chat_session(chat)
        self.assertEqual(loa_storage.list_chat_sessions(), [])
        self.assertEqual(loa_storage.list_chat_sessions(hidden=True)[0]["id"], chat["id"])
        self.assertNotIn("Secret", loa_storage.build_chat_catalog())
        self.assertNotIn("Secret", loa_storage.recall_past_chat(chat["id"]))
        self.assertNotIn("Secret", loa_storage.recall_past_chat("latest"))
        self.assertIsNone(loa_storage.find_saved_chat_id(chat["id"]))

        chat["hidden"] = False
        loa_storage.save_chat_session(chat)
        self.assertEqual(loa_storage.list_chat_sessions()[0]["id"], chat["id"])
        self.assertIn("Secret", loa_storage.recall_past_chat(chat["id"]))

    def test_old_chat_defaults_to_visible(self):
        chat = loa_storage.new_chat_session()
        loa_storage.save_chat_session(chat)
        path = loa_storage.chats_directory_path() / f"{chat['id']}.json"
        data = json.loads(path.read_text())
        del data["hidden"]
        del data["archived"]
        path.write_text(json.dumps(data))
        self.assertFalse(loa_storage.list_chat_sessions()[0]["hidden"])
        self.assertFalse(loa_storage.list_chat_sessions()[0]["archived"])

    def test_archived_chats_are_excluded_from_all_recall_selectors(self):
        chat = loa_storage.new_chat_session()
        chat["title"] = "Private archive"
        chat["messages"] = [{"role": "user", "content": "Archived secret project"}]
        chat["archived"] = True
        loa_storage.save_chat_session(chat)
        self.assertEqual(loa_storage.list_chat_sessions(), [])
        self.assertEqual(loa_storage.list_chat_sessions(archived=True)[0]["id"], chat["id"])
        self.assertNotIn("Private archive", loa_storage.build_chat_catalog())
        for selector in (chat["id"], "latest", "first", "Private archive"):
            self.assertNotIn("Archived secret", loa_storage.recall_past_chat(selector))
        self.assertIsNone(loa_storage.find_saved_chat_id(chat["id"]))
        chat["archived"] = False
        loa_storage.save_chat_session(chat)
        self.assertIn("Archived secret", loa_storage.recall_past_chat(chat["id"]))


class HiddenChatWebTests(HiddenChatTestCase):
    def test_web_pin_and_session_isolation(self):
        state = loa_web.WebChatState(loa_web.default_config())
        state.sessions.update(first=time.monotonic() + 60, second=time.monotonic() + 60)
        server = loa_web.LoaHTTPServer(("127.0.0.1", 0), loa_web.LoaRequestHandler, state)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        self.addCleanup(connection.close)

        def request(path, payload=None, session="first"):
            headers = {"Cookie": f"loa_session={session}"}
            if payload is not None:
                headers["Content-Type"] = "application/json"
            connection.request("GET" if payload is None else "POST", path,
                               None if payload is None else json.dumps(payload), headers)
            response = connection.getresponse()
            return response.status, json.loads(response.read())

        chat = loa_storage.new_chat_session()
        chat["messages"] = [{"role": "user", "content": "Secret project details"}]
        loa_storage.save_chat_session(chat)
        chat_id = chat["id"]
        self.assertEqual(request("/api/chats", {"action": "set_pin", "pin": "1234",
                                               "confirm_pin": "9999"})[0], 400)
        self.assertEqual(request("/api/chats", {"action": "set_pin", "pin": "1234",
                                               "confirm_pin": "1234"})[0], 200)
        self.assertEqual(request("/api/chats", {"action": "hide", "chat_id": chat_id})[0], 200)
        self.assertEqual(request("/api/chats")[1]["chats"], [])
        self.assertEqual(request("/api/chats?hidden=1")[0], 403)
        self.assertEqual(request("/api/chats", {"action": "open", "chat_id": chat_id})[0], 400)
        self.assertEqual(request("/api/chats", {"action": "unlock", "pin": "0000"})[0], 401)
        self.assertEqual(request("/api/chats", {"action": "unlock", "pin": "1234"})[0], 200)
        self.assertEqual(request("/api/chats?hidden=1")[1]["chats"][0]["id"], chat_id)
        with patch.object(loa_web, "build_system_prompt", return_value="system") as prompt:
            status, result = request("/api/chats", {"action": "open", "chat_id": chat_id})
            self.assertEqual(status, 200)
            self.assertFalse(result["read_only"])
            self.assertIn("Secret", str(result["transcript"]))
            prompt.assert_called_once()
        self.assertIn("Secret", str(request("/api/history")[1]["transcript"]))
        self.assertEqual(request("/api/history", session="second")[1]["transcript"], [])
        self.assertEqual(request("/api/chats?hidden=1", session="second")[0], 403)
        self.assertEqual(request("/api/chats", {"action": "rename", "chat_id": chat_id,
                                                "title": "Leaked"}, session="second")[0], 400)
        state._runtime_ready.set()
        reply_finished = threading.Event()

        def reply(_config, messages, **_kwargs):
            reply_finished.set()
            return {
                "history": [*messages, {"role": "assistant", "content": "Private reply"}],
                "text": "Private reply",
                "sources": [],
                "action": None,
                "command": None,
                "command_reason": None,
                "tasks": [],
            }

        with patch.object(loa_web, "get_assistant_reply", side_effect=reply):
            status, result = request(
                "/api/chat", {"chat_id": chat_id, "message": "Continue privately"}
            )
            self.assertEqual(status, 200)
            self.assertTrue(reply_finished.wait(2))
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                status, snapshot = request(f"/api/sessions/{chat_id}")
                if not snapshot["running"]:
                    break
                time.sleep(0.01)
            self.assertEqual(status, 200)
            self.assertFalse(snapshot["read_only"])
            self.assertEqual(snapshot["transcript"][-1]["content"], "Private reply")
        self.assertEqual(request("/api/chats", {"action": "home"})[0], 200)
        self.assertEqual(request("/api/chats?hidden=1")[0], 403)
        self.assertEqual(request("/api/chats", {"action": "unlock", "pin": "1234"})[0], 200)
        self.assertEqual(request("/api/chats", {"action": "unhide", "chat_id": chat_id})[0], 200)
        self.assertEqual(request("/api/chats")[1]["chats"][0]["id"], chat_id)
        for _ in range(5):
            self.assertEqual(request("/api/chats", {"action": "unlock", "pin": "0000"})[0], 401)
        self.assertEqual(request("/api/chats", {"action": "unlock", "pin": "1234"})[0], 429)

    def test_archive_view_and_restore_without_activating_chat(self):
        state = loa_web.WebChatState(loa_web.default_config())
        state.sessions["first"] = time.monotonic() + 60
        state._runtime_ready.set()
        server = loa_web.LoaHTTPServer(("127.0.0.1", 0), loa_web.LoaRequestHandler, state)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        self.addCleanup(connection.close)

        def request(path, payload=None):
            headers = {"Cookie": "loa_session=first"}
            if payload is not None:
                headers["Content-Type"] = "application/json"
            connection.request("GET" if payload is None else "POST", path,
                               None if payload is None else json.dumps(payload), headers)
            response = connection.getresponse()
            return response.status, json.loads(response.read())

        chat = loa_storage.new_chat_session()
        chat["messages"] = [{"role": "user", "content": "Archived private text"}]
        loa_storage.save_chat_session(chat)
        chat_id = chat["id"]
        with patch.object(loa_web, "build_system_prompt", return_value="system") as prompt:
            self.assertEqual(request("/api/chats", {"action": "open", "chat_id": chat_id})[0], 200)
            self.assertEqual(request("/api/chats", {"action": "archive", "chat_id": chat_id})[0], 200)
            self.assertIsNone(state.session)
            self.assertEqual(request("/api/chats")[1]["chats"], [])
            self.assertEqual(request("/api/chats?archived=1")[1]["chats"][0]["id"], chat_id)
            prompt.reset_mock()
            status, result = request("/api/chats", {"action": "open", "chat_id": chat_id})
            self.assertEqual(status, 200)
            self.assertTrue(result["read_only"])
            self.assertIn("Archived private text", str(result["transcript"]))
            prompt.assert_not_called()
            self.assertIsNone(state.session)
            self.assertEqual(request("/api/chat", {"chat_id": chat_id, "message": "continue"})[0], 409)
            self.assertEqual(request("/api/approve", {"chat_id": chat_id})[0], 409)
            self.assertEqual(request("/api/chats", {"action": "unarchive", "chat_id": chat_id})[0], 200)
            self.assertEqual(request("/api/chats?archived=1")[1]["chats"], [])
            self.assertEqual(request("/api/chats", {"action": "open", "chat_id": chat_id})[0], 200)
            self.assertEqual(state.session["id"], chat_id)


class HiddenChatTerminalTests(unittest.IsolatedAsyncioTestCase):
    async def test_terminal_delete_requires_confirmation_but_archive_does_not(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(loa_storage, "config_file_path", return_value=Path(directory) / "config.json"), \
             patch.object(loa_ui, "build_system_prompt", return_value="system"):
            chat = loa_storage.new_chat_session()
            loa_storage.save_chat_session(chat)
            app = loa_ui.LoaApp(loa_web.default_config())
            async with app.run_test(size=(160, 50)) as pilot:
                await pilot.click("#home_continue_chat")
                await pilot.click("#open_chats")
                await pilot.click("#delete_chat")
                self.assertIsInstance(app.screen, loa_ui.ConfirmationScreen)
                await pilot.click("#confirm_no")
                self.assertEqual(loa_storage.list_chat_sessions()[0]["id"], chat["id"])
                await pilot.click("#archive_chat")
                self.assertIsInstance(app.screen, loa_ui.ChatManagerScreen)
                self.assertEqual(loa_storage.list_chat_sessions(archived=True)[0]["id"], chat["id"])
                await pilot.click("#close_chat_manager")
                await pilot.click("#home_archived_chats")
                await pilot.click("#delete_chat")
                await pilot.click("#confirm_yes")
                self.assertEqual(loa_storage.list_chat_sessions(archived=True), [])

    async def test_terminal_home_menu_fits_and_remains_accessible_when_narrow(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(loa_storage, "config_file_path", return_value=Path(directory) / "config.json"):
            app = loa_ui.LoaApp(loa_web.default_config())
            async with app.run_test(size=(80, 30)) as pilot:
                button = app.screen.query_one("#home_archived_chats", loa_ui.Button)
                self.assertEqual(str(button.label), "[A]")
                self.assertLessEqual(button.region.right, 80)
                await pilot.click("#home_archived_chats")
                self.assertIsInstance(app.screen, loa_ui.ChatManagerScreen)

    async def test_terminal_hide_unlock_and_open(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(loa_storage, "config_file_path", return_value=Path(directory) / "config.json"), \
             patch.object(loa_ui, "build_system_prompt", return_value="system"):
            chat = loa_storage.new_chat_session()
            loa_storage.save_chat_session(chat)
            other_chat = loa_storage.new_chat_session()
            loa_storage.save_chat_session(other_chat)
            app = loa_ui.LoaApp(loa_web.default_config())
            async with app.run_test(size=(160, 50)) as pilot:
                await pilot.click("#home_continue_chat")
                await pilot.click("#open_chats")
                hidden_id = app.screen.visible_sessions[0]["id"]
                await pilot.click("#toggle_hidden_chat")
                app.screen.query_one("#hidden_pin").value = "1234"
                app.screen.query_one("#hidden_pin_confirm").value = "1234"
                await pilot.click("#hidden_pin_submit")
                await pilot.pause()
                remaining = loa_storage.list_chat_sessions()
                self.assertEqual(len(remaining), 1)
                self.assertNotEqual(remaining[0]["id"], hidden_id)
                await pilot.click("#close_chat_manager")
                home = app.screen
                home.refresh_sessions()
                home.refresh_sessions()
                self.assertEqual(
                    sum(button.display for button in home.query(".home-chat-choice")), 1
                )
                await pilot.click("#home_chat_0")
                self.assertEqual(app.screen.session["id"], remaining[0]["id"])
                await pilot.click("#home")
                await pilot.click("#home_hidden_chats")
                app.screen.query_one("#hidden_pin").value = "1234"
                await pilot.click("#hidden_pin_submit")
                await pilot.pause()
                self.assertIsInstance(app.screen, loa_ui.ChatManagerScreen)
                self.assertEqual(app.screen.sessions[0]["id"], hidden_id)
                await pilot.click("#open_chat")
                self.assertIsInstance(app.screen, loa_ui.ChatScreen)
                self.assertEqual(app.screen.session["id"], hidden_id)
                chat_screen = app.screen
                with patch.object(loa_ui.ChatScreen, "_start_assistant_request"):
                    chat_screen.query_one("#chat_input", loa_ui.Input).value = "Continue privately"
                    await pilot.click("#send_message")
                self.assertEqual(chat_screen.messages[-1]["content"], "Continue privately")
                self.assertTrue(chat_screen.session["hidden"])

    async def test_terminal_archive_view_and_restore(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(loa_storage, "config_file_path", return_value=Path(directory) / "config.json"), \
             patch.object(loa_ui, "build_system_prompt", return_value="system"):
            chat = loa_storage.new_chat_session()
            chat["messages"] = [{"role": "user", "content": "Archived terminal message"}]
            loa_storage.save_chat_session(chat)
            app = loa_ui.LoaApp(loa_web.default_config())
            async with app.run_test(size=(160, 50)) as pilot:
                await pilot.click("#home_continue_chat")
                await pilot.click("#open_chats")
                await pilot.click("#archive_chat")
                self.assertEqual(loa_storage.list_chat_sessions(), [])
                await pilot.click("#close_chat_manager")
                await pilot.click("#home_archived_chats")
                await pilot.click("#open_chat")
                self.assertIsInstance(app.screen, loa_ui.ReadOnlyChatScreen)
                self.assertEqual(app.screen.session["id"], chat["id"])
                await pilot.click("#close_read_only")
                await pilot.click("#archive_chat")
                self.assertEqual(loa_storage.list_chat_sessions()[0]["id"], chat["id"])


if __name__ == "__main__":
    unittest.main()
