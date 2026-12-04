import json
import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import loa_config
import loa_skills
import loa_storage
import loa_ui


class SkillTurnTests(unittest.TestCase):
    def test_suggestions_only_include_enabled_command_only_skills(self):
        skills = [
            {"command": "/manual", "enabled": True, "command_only": True},
            {"command": "/disabled", "enabled": False, "command_only": True},
            {"command": "/automatic", "enabled": True, "command_only": False},
        ]
        with (
            patch.object(loa_ui, "configure_runtime_tools"),
            patch.object(loa_ui, "build_system_prompt", return_value="base"),
            patch.object(loa_ui, "list_user_skills", return_value=skills),
        ):
            screen = loa_ui.ChatScreen(loa_config.default_config(), loa_storage.new_chat_session())
        self.assertEqual(screen.skill_commands, ["/manual"])

    def test_new_messages_clear_command_only_but_approval_continues_same_turn(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manual.md"
            path.write_text("---\ncommand_only: true\n---\nOne-turn instructions.", encoding="utf-8")
            with (
                patch("loa_skills.ensure_skills_directory", return_value=Path(directory)),
                patch.object(loa_ui, "configure_runtime_tools"),
                patch.object(loa_ui, "build_system_prompt", return_value="base"),
            ):
                config = loa_config.default_config()
                config["skill_states"] = {"manual.md": True}
                screen = loa_ui.ChatScreen(config, loa_storage.new_chat_session())
                with (
                    patch.object(screen, "query_one", return_value=Mock()),
                    patch.object(screen, "_write"),
                    patch.object(screen, "_save_chat"),
                    patch.object(screen, "_set_busy"),
                    patch.object(screen, "_start_assistant_request"),
                    patch.object(screen, "_add_collapsible"),
                    patch.object(loa_ui, "action_task", return_value={"label": "done", "details": ""}),
                ):
                    screen._handle_input("/manual go")
                    self.assertIn("One-turn instructions.", screen.messages[1]["content"])
                    screen.pending_action = {"type": "shell_command", "tool_name": "propose_shell_command"}
                    screen._finish_action("approved output", screen.operation_id)
                    self.assertIn("One-turn instructions.", screen.messages[1]["content"])
                    screen._handle_input("/manual again")
                    self.assertIn("One-turn instructions.", screen.messages[1]["content"])
                    screen._handle_input("Ordinary follow-up")
                    self.assertNotIn("One-turn instructions.", str(screen.messages))
                    loa_skills.activate_loaded_skill(screen.messages, loa_skills.load_markdown_skill("manual.md"))
                    screen._handle_input("Another ordinary follow-up")
                    self.assertNotIn("One-turn instructions.", str(screen.messages))


class FixedIdentitySettingsTests(unittest.IsolatedAsyncioTestCase):
    async def test_cron_event_job_can_be_edited_and_saved(self):
        job = {
            "id": "cron-job-1",
            "name": "Folder monitor",
            "schedule": "",
            "payload": "Review changed documents",
            "one_time": False,
            "run_once": False,
            "completed": False,
            "action_type": "prompt",
            "auto_approve": True,
            "trigger_type": "folder_change",
            "trigger_config": {
                "path": "~/Documents",
                "pattern": "*.pdf",
                "operations": ["create", "delete"],
            },
            "cooldown_seconds": 60,
            "enabled": True,
        }
        config = loa_config.default_config()
        with (
            patch.object(loa_ui.mcp_manager, "ensure_configured"),
            patch.object(loa_ui.cron_scheduler, "set_executor"),
            patch.object(loa_ui, "list_chat_sessions", return_value=[]),
            patch.object(loa_ui, "list_user_skills", return_value=[]),
            patch.object(loa_ui, "load_about_me", return_value={}),
            patch.object(loa_ui, "list_brain_entries", return_value=[]),
            patch.object(loa_ui, "list_cron_jobs", return_value=[job]),
            patch.object(loa_ui, "inspect_shell_session", return_value=[]),
            patch.object(loa_ui, "update_cron_job") as update_job,
        ):
            app = loa_ui.LoaApp(config)
            async with app.run_test(size=(160, 50)) as pilot:
                await pilot.click("#home_settings")
                settings = app.screen
                settings.query_one("#settings-tabs").active = "cron-settings"
                settings.query_one("#cron_jobs").index = 0
                settings.query_one("#cron_edit").press()
                await pilot.pause()

                self.assertEqual(settings.editing_cron_job_id, job["id"])
                self.assertEqual(settings.query_one("#cron_name").value, job["name"])
                self.assertEqual(
                    settings.query_one("#cron_trigger_type").value, "folder_change"
                )
                self.assertEqual(
                    json.loads(settings.query_one("#cron_trigger_config").value),
                    job["trigger_config"],
                )
                self.assertEqual(
                    str(settings.query_one("#cron_create").label), "Save changes"
                )

                settings.query_one("#cron_create").press()
                await pilot.pause()
                self.assertIn("Update job", str(app.screen.query_one("#confirmation_message").render()))
                app.screen.query_one("#confirm_yes").press()
                await pilot.pause()

                update_job.assert_called_once()
                self.assertEqual(update_job.call_args.args[0], job["id"])
                self.assertEqual(update_job.call_args.kwargs["trigger_config"], job["trigger_config"])
                self.assertIsNone(settings.editing_cron_job_id)

    async def test_initial_setup_saves_model_with_fixed_identity(self):
        with (
            patch.object(loa_ui.mcp_manager, "ensure_configured"),
            patch.object(loa_ui.cron_scheduler, "set_executor"),
            patch.object(loa_ui, "list_user_skills", return_value=[]),
            patch.object(loa_ui, "load_about_me", return_value={}),
            patch.object(loa_ui, "list_brain_entries", return_value=[]),
            patch.object(loa_ui, "list_cron_jobs", return_value=[]),
            patch.object(loa_ui, "list_chat_sessions", return_value=[]),
            patch.object(loa_ui, "reload_skill_modules"),
            patch.object(loa_ui, "configure_runtime_tools", return_value=[]),
            patch.object(loa_ui, "save_config") as save,
        ):
            app = loa_ui.LoaApp()
            async with app.run_test(size=(160, 50)) as pilot:
                self.assertEqual(len(app.screen.query("#ai_name")), 0)
                self.assertEqual(len(app.screen.query("#system_prompt")), 0)
                app.screen.query_one("#model_id").value = "custom-model"
                await pilot.click("#save_settings")
                saved = save.call_args.args[0]
                self.assertEqual(saved["name"], loa_config.DEFAULT_NAME)
                self.assertEqual(saved["prompt"], loa_config.DEFAULT_PROMPT)
                self.assertEqual(saved["model"], "custom-model")
                self.assertIsInstance(app.screen, loa_ui.StartScreen)

    async def test_menu_icon_setting_applies_on_wide_terminal(self):
        config = loa_config.default_config()
        config["menu_icons"] = True
        with (
            patch.object(loa_ui.cron_scheduler, "set_executor"),
            patch.object(loa_ui, "list_chat_sessions", return_value=[]),
        ):
            app = loa_ui.LoaApp(config)
            async with app.run_test(size=(160, 50)):
                self.assertEqual(str(app.screen.query_one("#home_settings").label), "[S]")
                self.assertEqual(app.screen.query_one("#home_settings").tooltip, "Settings")

    async def test_delete_buttons_are_icon_only(self):
        config = loa_config.default_config()
        with (
            patch.object(loa_ui.mcp_manager, "ensure_configured"),
            patch.object(loa_ui.cron_scheduler, "set_executor"),
            patch.object(loa_ui, "list_chat_sessions", return_value=[]),
            patch.object(loa_ui, "list_user_skills", return_value=[]),
            patch.object(loa_ui, "load_about_me", return_value={}),
            patch.object(loa_ui, "list_brain_entries", return_value=[]),
            patch.object(loa_ui, "list_cron_jobs", return_value=[]),
        ):
            app = loa_ui.LoaApp(config)
            async with app.run_test(size=(160, 50)) as pilot:
                await pilot.click("#home_settings")
                for button_id, tooltip in (
                    ("#brain_delete", "Delete selected"),
                    ("#cron_delete", "Delete selected"),
                    ("#delete_skill", "Delete selected skill"),
                ):
                    button = app.screen.query_one(button_id)
                    self.assertEqual(str(button.label), "[X]")
                    self.assertEqual(button.tooltip, tooltip)
                await pilot.click("#cancel_settings")
                app.push_screen(loa_ui.ChatManagerScreen())
                await pilot.pause()
                button = app.screen.query_one("#delete_chat")
                self.assertEqual(str(button.label), "[X]")
                self.assertEqual(button.tooltip, "Delete")

    async def test_delete_skill_confirms_and_removes_state(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / "manual.md"
            skill.write_text("Instructions.", encoding="utf-8")
            config = loa_config.default_config()
            config["skill_states"] = {"manual.md": True}
            with (
                patch("loa_skills.ensure_skills_directory", return_value=root),
                patch.object(loa_storage, "config_file_path", return_value=root / "config.json"),
                patch.object(loa_ui.mcp_manager, "ensure_configured"),
                patch.object(loa_ui.cron_scheduler, "set_executor"),
                patch.object(loa_ui, "load_about_me", return_value={}),
                patch.object(loa_ui, "list_brain_entries", return_value=[]),
                patch.object(loa_ui, "list_cron_jobs", return_value=[]),
                patch.object(loa_ui, "list_chat_sessions", return_value=[]),
                patch.object(loa_ui, "configure_runtime_tools"),
            ):
                app = loa_ui.LoaApp(config)
                async with app.run_test(size=(160, 50)) as pilot:
                    await pilot.click("#home_settings")
                    settings = app.screen
                    settings.query_one("#edit_skill_select").value = "manual.md"
                    settings.query_one("#delete_skill").press()
                    await pilot.pause()
                    self.assertIsInstance(app.screen, loa_ui.ConfirmationScreen)
                    await pilot.click("#confirm_no")
                    self.assertTrue(skill.exists())
                    settings.query_one("#delete_skill").press()
                    await pilot.pause()
                    await pilot.click("#confirm_yes")
                    await pilot.pause()
                    self.assertFalse(skill.exists())
                    self.assertNotIn("manual.md", config["skill_states"])
                    self.assertNotIn("manual.md", settings.query_one("#skill_states").text)
                    self.assertEqual(len(settings.query("#skill-toggle-0")), 0)

    async def test_skill_editor_saves_command_only_and_updates_badge(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manual.md"
            path.write_text("Instructions.\n", encoding="utf-8")
            skill_directory = Path(directory) / "review"
            skill_directory.mkdir()
            nested_path = skill_directory / "SKILL.md"
            nested_path.write_text("Review.\n", encoding="utf-8")
            with (
                patch("loa_skills.ensure_skills_directory", return_value=Path(directory)),
                patch.object(loa_ui.mcp_manager, "ensure_configured"),
                patch.object(loa_ui.cron_scheduler, "set_executor"),
                patch.object(loa_ui, "load_about_me", return_value={}),
                patch.object(loa_ui, "list_brain_entries", return_value=[]),
                patch.object(loa_ui, "list_cron_jobs", return_value=[]),
                patch.object(loa_ui, "configure_runtime_tools", return_value=[]),
            ):
                app = loa_ui.LoaApp()
                async with app.run_test(size=(160, 50)) as pilot:
                    screen = app.screen
                    self.assertEqual(str(screen.query_one("#edit_skill_command_only").label), "Command only")
                    self.assertEqual(str(screen.query_one("#new_skill_command_only").label), "Command only")
                    screen.query_one("#edit_skill_select").value = "manual.md"
                    screen.query_one("#load_skill").press()
                    await pilot.pause()
                    self.assertEqual(screen.query_one("#edit_skill_content").text, "Instructions.\n")
                    screen.query_one("#edit_skill_command_only").value = True
                    screen.query_one("#save_skill").press()
                    await pilot.pause()
                    self.assertIn("command_only: true", path.read_text(encoding="utf-8"))
                    self.assertIn("Saved manual.md", str(screen.query_one("#settings_error").render()))
                    self.assertIn("command-only", str(screen.query_one("#skill-toggle-0").label))
                    self.assertTrue(screen.query_one("#edit_skill_command_only").value)
                    screen.query_one("#edit_skill_select").value = "review/SKILL.md"
                    screen.query_one("#load_skill").press()
                    await pilot.pause()
                    self.assertEqual(screen.query_one("#edit_skill_content").text, "Review.\n")
                    screen.query_one("#edit_skill_command_only").value = True
                    screen.query_one("#save_skill").press()
                    await pilot.pause()
                    self.assertIn("command_only: true", nested_path.read_text(encoding="utf-8"))
                    self.assertIn("command-only", str(screen.query_one("#skill-toggle-1").label))
