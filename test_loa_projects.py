import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import loa_brain
import loa_projects
import loa_storage


class ProjectSpaceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.config_path = self.root / "config.json"
        self.path_patcher = patch(
            "loa_storage.config_file_path",
            return_value=self.config_path,
        )
        self.path_patcher.start()

    def tearDown(self):
        self.path_patcher.stop()
        self.temp_dir.cleanup()

    def test_projects_can_be_selected_and_new_chats_keep_the_selection(self):
        project_dir = self.root / "workspace"
        project_dir.mkdir()
        project = loa_projects.create_project(
            "LOA", str(project_dir), "The assistant project."
        )

        loa_projects.set_active_project(project["id"])
        chat = loa_storage.new_chat_session()
        self.assertEqual(chat["project_id"], project["id"])
        loa_storage.save_chat_session(chat)

        context = loa_projects.project_context_for_chat(chat["id"])
        self.assertEqual(context["name"], "LOA")
        self.assertEqual(context["directory"], str(project_dir.resolve()))

    def test_legacy_chat_without_a_project_remains_loadable(self):
        chat_dir = loa_storage.chats_directory_path()
        chat_dir.mkdir()
        chat_id = "a" * 32
        legacy_chat = {
            "id": chat_id,
            "title": "Legacy chat",
            "created_at": "2025-01-01T00:00:00+00:00",
            "updated_at": "2025-01-01T00:00:00+00:00",
            "summary": "Old chat record.",
            "keywords": [],
            "messages": [],
            "hidden": False,
            "archived": False,
        }
        (chat_dir / f"{chat_id}.json").write_text(
            json.dumps(legacy_chat), encoding="utf-8"
        )

        loaded = loa_storage.load_chat_session(chat_id)

        self.assertIsNone(loaded["project_id"])

    def test_project_chat_recall_excludes_other_project_chats(self):
        project = loa_projects.create_project("LOA")
        loa_projects.set_active_project(project["id"])
        project_chat = loa_storage.new_chat_session()
        project_chat["messages"] = [
            {"role": "user", "content": "Project-only violet telescope detail."}
        ]
        loa_storage.save_chat_session(project_chat)
        other_chat = loa_storage.new_chat_session()
        other_chat["project_id"] = None
        other_chat["messages"] = [
            {"role": "user", "content": "Global violet telescope detail."}
        ]
        loa_storage.save_chat_session(other_chat)

        recalled = loa_storage.recall_past_chat(
            query="project-only", project_id=project["id"]
        )
        blocked = loa_storage.recall_past_chat(
            project_chat["id"], "detail", project_id=None
        )

        self.assertIn("Project-only", recalled)
        self.assertNotIn("Global violet", recalled)
        self.assertIn("No saved chat matches", blocked)

    def test_assign_and_delete_project_updates_chat_membership(self):
        project = loa_projects.create_project("LOA")
        memory = loa_brain.add_brain_entry(
            "Private project note", project_id=project["id"]
        )
        chat = loa_storage.new_chat_session()
        chat["project_id"] = None
        loa_storage.save_chat_session(chat)

        loa_storage.assign_chat_project(chat["id"], project["id"])
        self.assertEqual(
            loa_storage.load_chat_session(chat["id"])["project_id"], project["id"]
        )

        loa_projects.delete_project(project["id"])
        self.assertIsNone(loa_storage.load_chat_session(chat["id"])["project_id"])
        self.assertEqual(loa_projects.list_projects(), [])
        self.assertIsNone(loa_brain.get_brain_entry(memory["id"])["project_id"])

    def test_project_directory_must_exist(self):
        with self.assertRaisesRegex(ValueError, "does not exist"):
            loa_projects.create_project("Missing", str(self.root / "missing"))


if __name__ == "__main__":
    unittest.main()
