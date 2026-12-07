import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

import loa_brain
import loa_agent
import loa_config


class BrainSearchTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "brain.sqlite3"
        self.path_patcher = patch(
            "loa_brain.brain_database_path",
            return_value=self.database_path,
        )
        self.path_patcher.start()

    def tearDown(self):
        self.path_patcher.stop()
        self.temp_dir.cleanup()

    def test_database_connection_closes_after_context_exit(self):
        with loa_brain._managed_connection() as connection:
            connection.execute("SELECT 1")

        with self.assertRaisesRegex(sqlite3.ProgrammingError, "closed database"):
            connection.execute("SELECT 1")

    def test_empty_and_whitespace_queries_list_recent_entries(self):
        first = loa_brain.add_brain_entry("First saved fact")
        second = loa_brain.add_brain_entry("Second saved fact")

        for query in ("", "   \t"):
            with self.subTest(query=repr(query)):
                entries = loa_brain.list_brain_entries(query)
                self.assertEqual(
                    [entry["id"] for entry in entries],
                    [second["id"], first["id"]],
                )

    def test_brain_tool_lookup_skips_empty_and_stopword_only_queries(self):
        loa_brain.add_brain_entry("A saved fact about local settings")

        self.assertEqual(loa_brain.search_brain(""), [])
        self.assertEqual(loa_brain.search_brain("   "), [])
        self.assertEqual(loa_brain.search_brain("the and"), [])

    def test_forget_requires_approval_and_removes_entry_and_fts_row(self):
        entry = loa_brain.add_brain_entry("Prefers amber lanterns", "preference")
        response = {"tool_calls": [{"function": {
            "name": "forget_brain", "arguments": {"entry_id": entry["id"]},
        }}]}
        with (
            patch("loa_agent.configure_runtime_tools"),
            patch("loa_agent.ollama.Client", return_value=Mock()),
            patch("loa_agent._request_assistant_message", return_value=(response, True)),
        ):
            reply = loa_agent.get_assistant_reply(
                loa_config.default_config(),
                [{"role": "user", "content": "Forget my amber lantern preference."}],
            )
        action = reply["action"]
        self.assertEqual(action["type"], "brain_forget")
        self.assertIn(entry["content"], loa_agent.action_details(action))
        self.assertEqual(loa_brain.get_brain_entry(entry["id"])["content"], entry["content"])
        self.assertEqual(loa_agent.restore_pending_action(reply["history"]), action)
        loa_agent.execute_approved_action(action)
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            for table, column in (("brain_entries", "id"), ("brain_search", "entry_id")):
                self.assertEqual(connection.execute(
                    f"SELECT count(*) FROM {table} WHERE {column} = ?", (entry["id"],)
                ).fetchone()[0], 0)
        self.assertEqual(loa_brain.search_brain("amber lanterns"), [])

    def test_list_and_search_return_ids_for_forgetting(self):
        entry = loa_brain.add_brain_entry("Prefers amber lanterns", "preference")
        for name, arguments in (("list_brain", {}), ("recall_brain", {"query": "amber"})):
            result = loa_agent._execute_approved_read_tool(name, arguments)
            self.assertIn(entry["id"], result)
            self.assertIn(entry["content"], result)

    def test_forget_rejects_changed_or_missing_memory(self):
        entry = loa_brain.add_brain_entry("Original fact")
        action = loa_agent._forget_brain_action({"entry_id": entry["id"]})
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute(
                "UPDATE brain_entries SET content = ? WHERE id = ?", ("Changed fact", entry["id"])
            )
        with self.assertRaisesRegex(ValueError, "changed"):
            loa_agent.execute_approved_action(action)
        self.assertEqual(loa_brain.get_brain_entry(entry["id"])["content"], "Changed fact")
        with self.assertRaisesRegex(ValueError, "not found"):
            loa_agent._forget_brain_action({"entry_id": "a" * 32})

    def test_scheduled_forget_is_not_auto_approved(self):
        entry = loa_brain.add_brain_entry("Scheduled fact")
        action = loa_agent._forget_brain_action({"entry_id": entry["id"]})
        with patch("loa_agent.get_assistant_reply", return_value={"action": action}):
            with patch("loa_agent.build_system_prompt", return_value="system"):
                result = loa_agent.run_scheduled_prompt(
                    loa_config.default_config(),
                    {"payload": "Forget the fact", "auto_approve": True},
                )
        self.assertIn("not executed", result)
        self.assertEqual(loa_brain.get_brain_entry(entry["id"])["content"], "Scheduled fact")


if __name__ == "__main__":
    unittest.main()
