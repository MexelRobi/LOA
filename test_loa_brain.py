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

    def test_legacy_database_migrates_without_losing_entries_or_search(self):
        entry_id = "a" * 32
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute(
                """CREATE TABLE brain_entries (
                    id TEXT PRIMARY KEY, content TEXT NOT NULL, category TEXT NOT NULL,
                    tokens TEXT NOT NULL, created_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                """CREATE VIRTUAL TABLE brain_search
                   USING fts5(entry_id UNINDEXED, content, tokens, category,
                              tokenize='unicode61')"""
            )
            connection.execute(
                "INSERT INTO brain_entries VALUES (?, ?, ?, ?, ?)",
                (entry_id, "Legacy violet observatory fact", "fact",
                 '[{"token":"violet","weight":1}]', "2024-01-01T00:00:00+00:00"),
            )
            connection.execute(
                "INSERT INTO brain_search VALUES (?, ?, ?, ?)",
                (entry_id, "Legacy violet observatory fact", "violet", "fact"),
            )

        entry = loa_brain.get_brain_entry(entry_id)
        self.assertEqual(entry["content"], "Legacy violet observatory fact")
        self.assertIsNone(entry["source"])
        self.assertIsNone(entry["source_metadata"])
        self.assertIsNone(entry["source_type"])
        self.assertEqual([item["id"] for item in loa_brain.search_brain("violet")], [entry_id])
        self.assertEqual(
            [item["id"] for item in loa_brain.list_brain_entries()],
            [entry_id],
        )

    def test_source_metadata_and_project_scope_persist_with_global_entries(self):
        global_entry = loa_brain.add_brain_entry("Global quartz memory")
        project_entry = loa_brain.add_brain_entry(
            "Project quartz memory",
            source="chat",
            source_metadata={"method": "local_extraction"},
            source_type="chat",
            source_chat_id="chat-123",
            project_id="project-a",
        )
        other_project_entry = loa_brain.add_brain_entry(
            "Other quartz memory", project_id="project-b"
        )

        persisted = loa_brain.get_brain_entry(project_entry["id"])
        self.assertEqual(persisted["source"], "chat")
        self.assertEqual(persisted["source_metadata"], {"method": "local_extraction"})
        self.assertEqual(persisted["source_type"], "chat")
        self.assertEqual(persisted["source_chat_id"], "chat-123")
        self.assertEqual(persisted["project_id"], "project-a")
        self.assertTrue(all(
            global_entry[key] is None
            for key in ("source", "source_metadata", "source_type", "source_chat_id", "project_id")
        ))

        scoped_ids = {
            entry["id"] for entry in loa_brain.list_brain_entries(project_id="project-a")
        }
        self.assertEqual(scoped_ids, {global_entry["id"], project_entry["id"]})
        search_ids = {
            entry["id"]
            for entry in loa_brain.search_brain("quartz", project_id="project-a")
        }
        self.assertEqual(search_ids, {global_entry["id"], project_entry["id"]})
        self.assertNotIn(other_project_entry["id"], scoped_ids)

    def test_related_links_explain_shared_weighted_terms_and_respect_project(self):
        global_entry = loa_brain.add_brain_entry("Orchid lunar telescope")
        same_project = loa_brain.add_brain_entry(
            "Orchid lunar garden", project_id="project-a"
        )
        other_project = loa_brain.add_brain_entry(
            "Orchid lunar observatory", project_id="project-b"
        )

        links = loa_brain.list_brain_links(same_project["id"])
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["source_entry_id"], same_project["id"])
        self.assertEqual(links[0]["target_entry_id"], global_entry["id"])
        self.assertEqual(links[0]["relationship"], "related")
        self.assertEqual(
            links[0]["link_metadata"],
            {
                "method": "weighted_token_overlap",
                "shared_terms": ["lunar", "orchid"],
                "score": 2,
            },
        )
        other_links = loa_brain.list_brain_links(other_project["id"])
        self.assertEqual(len(other_links), 1)
        self.assertEqual(other_links[0]["target_entry_id"], global_entry["id"])
        self.assertNotEqual(other_links[0]["target_entry_id"], same_project["id"])

    def test_brain_search_expands_one_hop_with_explanation(self):
        source = loa_brain.add_brain_entry("Comet schedule lemon")
        related = loa_brain.add_brain_entry("Comet project planning")

        results = loa_brain.search_brain("schedule")

        self.assertEqual(results[0]["id"], source["id"])
        linked = next(entry for entry in results if entry["id"] == related["id"])
        self.assertEqual(linked["related_via"][0]["entry_id"], source["id"])
        self.assertEqual(
            linked["related_via"][0]["link_metadata"]["shared_terms"],
            ["comet"],
        )

    def test_explicit_links_can_be_listed_removed_and_are_deleted_with_entries(self):
        first = loa_brain.add_brain_entry("Amber comet")
        second = loa_brain.add_brain_entry("Cobalt meadow")
        third = loa_brain.add_brain_entry("Ivory harbor")
        edge = loa_brain.add_brain_link(
            first["id"], second["id"], "supports",
            link_metadata={"reason": "same decision"},
        )
        loa_brain.add_brain_link(second["id"], third["id"], "contrasts")

        self.assertEqual(edge["link_metadata"], {"reason": "same decision"})
        self.assertEqual(len(loa_brain.list_brain_links(first["id"])), 1)
        self.assertEqual(len(loa_brain.list_brain_links(second["id"])), 2)
        loa_brain.remove_brain_link(first["id"], second["id"], "supports")
        self.assertEqual(loa_brain.list_brain_links(first["id"]), [])

        loa_brain.delete_brain_entry(second["id"])
        self.assertEqual(loa_brain.list_brain_links(third["id"]), [])

    def test_legacy_entry_apis_still_work_with_optional_metadata(self):
        entry = loa_brain.add_brain_entry("Legacy caller stores a memory", "fact")

        self.assertEqual(loa_brain.get_brain_entry(entry["id"])["content"], entry["content"])
        self.assertEqual(loa_brain.search_brain("legacy caller")[0]["id"], entry["id"])
        self.assertEqual(loa_brain.list_brain_entries()[0]["id"], entry["id"])
        loa_brain.delete_brain_entry(entry["id"])
        self.assertEqual(loa_brain.search_brain("legacy caller"), [])

    def test_update_brain_entry_refreshes_content_category_tokens_and_search(self):
        entry = loa_brain.add_brain_entry("Original violet telescope fact")
        with patch("loa_projects.get_project", return_value={"id": "project-a"}):
            updated = loa_brain.update_brain_entry(
                entry["id"],
                content="Updated amber observatory preference",
                category="Preference",
                project_id="project-a",
            )

        self.assertEqual(updated["content"], "Updated amber observatory preference")
        self.assertEqual(updated["category"], "preference")
        self.assertEqual(updated["project_id"], "project-a")
        self.assertIn("amber", {item["token"] for item in updated["tokens"]})
        self.assertEqual(loa_brain.get_brain_entry(entry["id"]), updated)
        self.assertEqual(loa_brain.search_brain("violet telescope"), [])
        self.assertEqual(loa_brain.search_brain("amber observatory")[0]["id"], entry["id"])

    def test_update_brain_entry_rejects_empty_fields_and_unknown_projects(self):
        entry = loa_brain.add_brain_entry("A valid saved fact")
        with self.assertRaisesRegex(ValueError, "1 to 4,000"):
            loa_brain.update_brain_entry(entry["id"], content="  ")
        with self.assertRaisesRegex(ValueError, "1 to 40"):
            loa_brain.update_brain_entry(entry["id"], category=" ")
        with patch(
            "loa_projects.get_project",
            side_effect=ValueError("Project unknown was not found."),
        ):
            with self.assertRaisesRegex(ValueError, "not found"):
                loa_brain.update_brain_entry(entry["id"], project_id="unknown")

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
