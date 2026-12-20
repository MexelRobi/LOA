import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import loa_agent
import loa_config
import loa_skills


class SkillCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.skills_directory = Path(self.temporary_directory.name)
        self.directory_patcher = patch(
            "loa_skills.ensure_skills_directory",
            return_value=self.skills_directory,
        )
        self.directory_patcher.start()

    def tearDown(self) -> None:
        self.directory_patcher.stop()
        self.temporary_directory.cleanup()

    def test_delete_removes_only_validated_skill_file(self) -> None:
        nested = self.skills_directory / "review"
        nested.mkdir()
        skill = nested / "SKILL.md"
        skill.write_text("Instructions.", encoding="utf-8")
        extra = nested / "notes.txt"
        extra.write_text("Keep.", encoding="utf-8")
        linked = self.skills_directory / "linked.md"
        linked.symlink_to(skill)
        for invalid in ("../review/SKILL.md", "linked.md", "missing.md"):
            with self.subTest(name=invalid), self.assertRaises(ValueError):
                loa_skills.delete_user_skill(invalid)
        self.assertTrue(skill.exists())
        loa_skills.delete_user_skill("review/SKILL.md")
        self.assertFalse(skill.exists())
        self.assertEqual(extra.read_text(encoding="utf-8"), "Keep.")
        python_skill = self.skills_directory / "utility.py"
        python_skill.write_text("pass", encoding="utf-8")
        loa_skills.delete_user_skill("utility.py")
        self.assertFalse(python_skill.exists())

    def test_python_skill_executes_dynamic_source_with_standard_imports(self) -> None:
        skill_path = self.skills_directory / "utility.py"
        skill_path.write_text(
            "import json\n"
            "def register_tools():\n"
            "    schema = {'name': 'format_json', 'description': 'Format JSON', "
            "'parameters': {'type': 'object'}}\n"
            "    return [schema], {'format_json': lambda value: json.dumps(value)}\n",
            encoding="utf-8",
        )

        schemas, functions = loa_skills.load_python_skill_tools({"utility.py": True})

        self.assertEqual(schemas[0]["function"]["name"], "format_json")
        self.assertEqual(functions["format_json"]({"ok": True}), '{"ok": true}')

    def test_python_skill_reports_missing_dependency_with_build_guidance(self) -> None:
        skill_path = self.skills_directory / "requires_extra.py"
        skill_path.write_text(
            "import loa_skill_dependency_not_embedded\n",
            encoding="utf-8",
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "loa_skill_dependency_not_embedded.*not included in the Nuitka build",
        ):
            loa_skills.load_python_skill_tools({"requires_extra.py": True})

    def test_explicit_and_default_commands_forward_arguments(self) -> None:
        (self.skills_directory / "hardware.md").write_text(
            '---\ncommand: "/hw" # shortcut\ndescription: Hardware helper\n'
            "---\nList hardware.",
            encoding="utf-8",
        )
        (self.skills_directory / "wasauchimmer.md").write_text(
            "Handle whatever is asked.",
            encoding="utf-8",
        )

        skills = loa_skills.list_user_skills({})
        self.assertEqual(
            [(skill["name"], skill["command"]) for skill in skills],
            [("hardware.md", "/hw"), ("wasauchimmer.md", "/wasauchimmer")],
        )
        self.assertEqual(skills[0]["description"], "Hardware helper")
        resolved = loa_skills.resolve_skill_command(
            "/hw list --all", {"hardware.md": True}, "hardware.md"
        )
        self.assertIsNotNone(resolved)
        self.assertEqual(resolved["arguments"], "list --all")
        self.assertEqual(resolved["instructions"], "List hardware.")

        selected = loa_skills.resolve_skill_command(
            "run this /wasauchimmer now", {"wasauchimmer.md": True}, "wasauchimmer.md"
        )
        self.assertEqual(selected["arguments"], "now")
        self.assertIsNone(
            loa_skills.resolve_skill_command("/wasauchimmer now", {"wasauchimmer.md": True})
        )
        self.assertIsNone(
            loa_skills.resolve_skill_command(
                "either/or and /unselected", {"wasauchimmer.md": True}
            )
        )

    def test_skill_activation_replaces_previous_command_context(self) -> None:
        messages = [
            {"role": "system", "content": "base prompt"},
            {
                "role": "system",
                "content": f"{loa_skills.SKILL_COMMAND_CONTEXT_MARKER}\nold",
            },
            {"role": "user", "content": "prior prompt"},
        ]
        skill = {
            "name": "hardware.md",
            "command": "/hw",
            "arguments": "list",
            "instructions": "List hardware.",
        }

        loa_skills.activate_skill_command(messages, skill)

        contexts = [
            message for message in messages
            if str(message.get("content", "")).startswith(
                loa_skills.SKILL_COMMAND_CONTEXT_MARKER
            )
        ]
        self.assertEqual(len(contexts), 1)
        self.assertIn("complete latest user message", contexts[0]["content"])
        self.assertEqual(messages[0]["content"], "base prompt")
        self.assertEqual(messages[1], contexts[0])

    def test_multiple_explicit_skill_commands_activate_and_expire_together(self) -> None:
        (self.skills_directory / "alpha.md").write_text(
            "Alpha instructions.", encoding="utf-8"
        )
        (self.skills_directory / "beta.md").write_text(
            "Beta instructions.", encoding="utf-8"
        )
        states = {"alpha.md": True, "beta.md": True}
        skills = [
            loa_skills.resolve_skill_command(
                "Use /alpha and /beta", states, name
            )
            for name in ("alpha.md", "beta.md")
        ]
        messages = [{"role": "system", "content": "base"}]
        loa_skills.activate_skill_commands(messages, skills)
        contexts = [
            message for message in messages
            if str(message.get("content", "")).startswith(
                loa_skills.SKILL_COMMAND_CONTEXT_MARKER
            )
        ]
        self.assertEqual(len(contexts), 2)
        self.assertIn("Alpha instructions.", contexts[0]["content"])
        self.assertIn("Beta instructions.", contexts[1]["content"])
        loa_skills.clear_command_only_skill_context(messages)
        self.assertEqual(messages, [{"role": "system", "content": "base"}])

    def test_command_only_context_expires_at_new_turn_for_slash_and_load(self) -> None:
        (self.skills_directory / "manual.md").write_text(
            "One-turn instructions.", encoding="utf-8"
        )
        for activate, skill in (
            (
                loa_skills.activate_skill_command,
                loa_skills.resolve_skill_command(
                    "/manual now", {"manual.md": True}, "manual.md"
                ),
            ),
            (loa_skills.activate_loaded_skill, loa_skills.load_markdown_skill("manual.md")),
        ):
            with self.subTest(activation=activate.__name__):
                messages = [{"role": "system", "content": "base"}]
                activate(messages, skill)
                self.assertIn(loa_skills.SKILL_COMMAND_ONLY_MARKER, messages[1]["content"])
                messages = json.loads(json.dumps(messages))
                loa_skills.clear_command_only_skill_context(messages)
                self.assertEqual(messages, [{"role": "system", "content": "base"}])

        self.assertTrue(loa_skills.list_user_skills({"manual.md": True})[0]["command_only"])

    def test_legacy_command_only_contexts_expire(self) -> None:
        (self.skills_directory / "manual.md").write_text(
            "One-turn instructions.", encoding="utf-8"
        )
        for description in (
            "The user explicitly invoked the manual.md skill using /manual.",
            "The manual.md skill was explicitly loaded using load_skill.",
        ):
            messages = [{"role": "system", "content":
                f"{loa_skills.SKILL_COMMAND_CONTEXT_MARKER}\n{description}\nInstructions"}]
            loa_skills.clear_command_only_skill_context(messages)
            self.assertEqual(messages, [])

    def test_missing_legacy_skill_context_fails_closed_and_logs(self) -> None:
        for description in (
            "The user explicitly invoked the missing.md skill using /missing.",
            "The missing.md skill was explicitly loaded using load_skill.",
        ):
            messages = [{"role": "system", "content":
                f"{loa_skills.SKILL_COMMAND_CONTEXT_MARKER}\n{description}\nInstructions"}]
            with self.assertLogs("loa_skills", level="WARNING") as logs:
                loa_skills.clear_command_only_skill_context(messages)
            self.assertEqual(messages, [])
            self.assertIn("missing.md", logs.output[0])

    def test_disabled_python_skill_requires_enabling(self) -> None:
        (self.skills_directory / "local_tool.py").write_text(
            '"""A local utility."""\n',
            encoding="utf-8",
        )

        with self.assertRaisesRegex(ValueError, "Enable the skill"):
            loa_skills.resolve_skill_command("/local_tool run", {}, "local_tool.py")
        enabled = loa_skills.resolve_skill_command(
            "/local_tool run",
            {"local_tool.py": True},
            "local_tool.py",
        )
        self.assertEqual(enabled["instructions"], "A local utility.")

    def test_disabled_skill_is_excluded_from_model_and_slash_activation(self) -> None:
        (self.skills_directory / "disabled.md").write_text(
            "---\ncommand_only: true\n---\nPrivate skill directions.", encoding="utf-8"
        )
        (self.skills_directory / "enabled.md").write_text("Enabled directions.", encoding="utf-8")
        states = {"disabled.md": False, "enabled.md": True}
        with self.assertRaisesRegex(ValueError, "Enable the skill"):
            loa_skills.resolve_skill_command("/disabled", states, "disabled.md")
        messages = [{"role": "system", "content": "base"}]
        loa_skills.activate_loaded_skill(messages, loa_skills.load_markdown_skill("disabled.md"))
        config = loa_config.default_config()
        config["skill_states"] = states
        client = Mock()
        client.chat.return_value = {"message": {"content": "Done."}}
        with (
            patch("loa_storage.build_chat_catalog", return_value=""),
            patch("loa_brain.about_me_context", return_value=""),
            patch("loa_brain.list_brain_entries", return_value=[]),
            patch("loa_agent.runtime_tool_catalog", return_value=""),
        ):
            loa_agent._request_assistant_message(config, messages, client, plain_chat=True)
        sent = str(client.chat.call_args.kwargs["messages"])
        self.assertNotIn("disabled.md", sent)
        self.assertNotIn("Private skill directions.", sent)
        self.assertIn("enabled.md", sent)
        self.assertNotIn("Enabled directions.", sent)

    def test_load_skill_tool_rejects_disabled_markdown(self) -> None:
        (self.skills_directory / "disabled.md").write_text(
            "Private skill directions.", encoding="utf-8"
        )
        response = {"tool_calls": [
            {"function": {"name": "load_skill", "arguments": {"name": "disabled.md"}}}
        ]}
        with (
            patch("loa_agent.configure_runtime_tools"),
            patch("loa_agent.ollama.Client", return_value=Mock()),
            patch("loa_agent._request_assistant_message", side_effect=[
                (response, True), ({"content": "Done."}, True)
            ]),
        ):
            result = loa_agent.get_assistant_reply(
                loa_config.default_config(), [{"role": "user", "content": "Load a skill"}]
            )
        self.assertNotIn("Private skill directions.", str(result["history"]))
        tool_result = next(item for item in result["history"] if item.get("tool_name") == "load_skill")
        self.assertIn("Skill is not enabled", tool_result["content"])

    def test_all_markdown_skills_are_command_only_and_frontmatter_is_ignored(self) -> None:
        (self.skills_directory / "manual.md").write_text(
            "---\ncommand: /manual\ncommand_only: false\n"
            "description: helper\n---\nSecret instructions.",
            encoding="utf-8",
        )
        (self.skills_directory / "automatic.md").write_text(
            "Automatic instructions.", encoding="utf-8"
        )
        states = {"manual.md": True, "automatic.md": True}
        skills = {item["name"]: item for item in loa_skills.list_user_skills(states)}
        self.assertTrue(skills["manual.md"]["command_only"])
        self.assertTrue(skills["automatic.md"]["command_only"])
        resolved = loa_skills.resolve_skill_command("/manual now", states, "manual.md")
        self.assertEqual(resolved["instructions"], "Secret instructions.")
        self.assertEqual(resolved["arguments"], "now")
        self.assertTrue(loa_skills.read_user_skill("manual.md")["command_only"])

    def test_markdown_skill_reaches_model_only_after_slash_invocation(self) -> None:
        (self.skills_directory / "manual.md").write_text(
            "---\ncommand_only: false\n---\nManual-only directions.",
            encoding="utf-8",
        )
        (self.skills_directory / "automatic.md").write_text(
            "Automatic directions.", encoding="utf-8",
        )
        config = loa_config.default_config()
        config["skill_states"] = {"manual.md": True, "automatic.md": True}
        client = Mock()
        client.chat.return_value = {"message": {"content": "Done."}}
        messages = [
            {"role": "system", "content": "old prompt"},
            {"role": "user", "content": "Please use manual directions."},
        ]
        with (
            patch("loa_storage.build_chat_catalog", return_value=""),
            patch("loa_brain.about_me_context", return_value=""),
        ):
            loa_agent._request_assistant_message(config, messages, client, plain_chat=True)
            automatic_messages = client.chat.call_args.kwargs["messages"]
            self.assertNotIn("Manual-only directions.", str(automatic_messages))
            self.assertNotIn("Automatic directions.", automatic_messages[0]["content"])
            self.assertIn("manual.md (md; command: /manual)", automatic_messages[0]["content"])
            self.assertIn("automatic.md (md; command: /automatic)", automatic_messages[0]["content"])

            loa_skills.activate_skill_command(
                messages,
                loa_skills.resolve_skill_command(
                    "/manual now", config["skill_states"], "manual.md"
                ),
            )
            messages.append({"role": "user", "content": "/manual now"})
            loa_agent._request_assistant_message(config, messages, client, plain_chat=True)
            explicit_messages = client.chat.call_args.kwargs["messages"]
            self.assertNotIn("Manual-only directions.", explicit_messages[0]["content"])
            self.assertIn("Manual-only directions.", explicit_messages[1]["content"])

    def test_load_skill_tool_explicitly_activates_named_markdown(self) -> None:
        (self.skills_directory / "manual.md").write_text(
            "Manual-only directions.", encoding="utf-8"
        )
        directory = self.skills_directory / "review"
        directory.mkdir()
        (directory / "SKILL.md").write_text(
            "Manual-only directions.", encoding="utf-8"
        )
        config = loa_config.default_config()
        config["skill_states"] = {"manual.md": True, "review/SKILL.md": True}
        for name in ("manual.md", "review/SKILL.md"):
            with self.subTest(name=name):
                client = Mock()
                client.chat.side_effect = [
                    {"message": {"tool_calls": [
                        {"function": {"name": "load_skill", "arguments": {"name": name}}}
                    ]}},
                    {"message": {"content": "Done."}},
                ]
                with (
                    patch("loa_agent.configure_runtime_tools"),
                    patch("loa_agent.ollama.Client", return_value=client),
                    patch("loa_storage.build_chat_catalog", return_value=""),
                    patch("loa_brain.about_me_context", return_value=""),
                ):
                    result = loa_agent.get_assistant_reply(
                        config, [{"role": "user", "content": f"Load {name}"}],
                    )
                first_request = client.chat.call_args_list[0].kwargs["messages"]
                second_request = client.chat.call_args_list[1].kwargs["messages"]
                self.assertNotIn("Manual-only directions.", str(first_request))
                self.assertEqual(second_request[0]["role"], "system")
                self.assertNotIn("Manual-only directions.", second_request[0]["content"])
                self.assertEqual(second_request[1:len(first_request)], first_request[1:])
                tool_index = next(
                    index for index, message in enumerate(second_request)
                    if message.get("tool_name") == "load_skill"
                )
                self.assertEqual(second_request[tool_index - 1]["role"], "assistant")
                self.assertEqual(second_request[tool_index]["role"], "tool")
                self.assertIn("Manual-only directions.", second_request[tool_index]["content"])
                self.assertEqual(result["text"], "Done.")
                tool_result = next(
                    message for message in result["history"]
                    if message.get("tool_name") == "load_skill"
                )
                self.assertIn("Manual-only directions.", tool_result["content"])
        self.assertIn("load_skill", loa_agent.BASE_SUPPORTED_TOOL_NAMES)
        self.assertIn(
            "load_skill", [tool["function"]["name"] for tool in loa_agent.BASE_TOOLS]
        )
        load_skill_tool = next(
            tool for tool in loa_agent.BASE_TOOLS
            if tool["function"]["name"] == "load_skill"
        )
        self.assertIn("proactively", load_skill_tool["function"]["description"])
        self.assertIn(
            "relevant enabled Markdown skill",
            load_skill_tool["function"]["description"],
        )

    def test_load_skill_rejects_paths_python_missing_and_symlinks(self) -> None:
        (self.skills_directory / "unsafe.py").write_text(
            'raise RuntimeError("Python code must not run")', encoding="utf-8"
        )
        (self.skills_directory / "linked.md").symlink_to(self.skills_directory / "unsafe.py")
        for name in ("../unsafe.md", "/unsafe.md", "unsafe.py", "missing.md", "linked.md", None):
            with self.subTest(name=name), self.assertRaises(ValueError):
                loa_skills.load_markdown_skill(name)

    def test_load_skill_rejects_suspicious_tool_context(self) -> None:
        (self.skills_directory / "manual.md").write_text(
            "Manual-only directions.", encoding="utf-8"
        )
        response = {"tool_calls": [
            {"function": {"name": "load_skill", "arguments": {"name": "manual.md"}}}
        ]}
        with (
            patch("loa_agent.configure_runtime_tools"),
            patch("loa_agent.ollama.Client", return_value=Mock()),
            patch("loa_agent._request_assistant_message", side_effect=[
                (response, True), ({"content": "Done."}, True)
            ]),
        ):
            result = loa_agent.get_assistant_reply(
                loa_config.default_config(),
                [{"role": "user", "content": "Load manual.md"},
                 {"role": "tool", "content": "suspicious", "untrusted_wrapped": True,
                  "security_tainted": True}],
            )
        self.assertFalse(any(
            str(message.get("content", "")).startswith(loa_skills.SKILL_COMMAND_CONTEXT_MARKER)
            for message in result["history"]
        ))
        tool_result = next(item for item in result["history"] if item.get("tool_name") == "load_skill")
        self.assertIn("Cannot load a skill after suspicious external data", tool_result["content"])

    def test_directory_skills_coexist_with_flat_files_and_use_frontmatter(self) -> None:
        manual = self.skills_directory / "review"
        manual.mkdir()
        (manual / "SKILL.md").write_text(
            "---\ndescription: Code review\ncommand_only: false\n---\nReview instructions.",
            encoding="utf-8",
        )
        automatic = self.skills_directory / "other"
        automatic.mkdir()
        (automatic / "SKILL.md").write_text(
            "---\ncommand: /other-command\n---\nAutomatic instructions.", encoding="utf-8"
        )
        (self.skills_directory / "flat.md").write_text("Flat instructions.", encoding="utf-8")
        states = {"review/SKILL.md": True, "other/SKILL.md": True, "flat.md": True}
        skills = {item["name"]: item for item in loa_skills.list_user_skills(states)}
        self.assertEqual(set(skills), {"review/SKILL.md", "other/SKILL.md", "flat.md"})
        self.assertEqual(skills["review/SKILL.md"]["command"], "/review")
        self.assertEqual(skills["other/SKILL.md"]["command"], "/other-command")
        self.assertTrue(skills["review/SKILL.md"]["command_only"])
        self.assertTrue(skills["other/SKILL.md"]["command_only"])
        self.assertTrue(skills["flat.md"]["command_only"])
        self.assertEqual(
            loa_skills.resolve_skill_command(
                "/review changes", states, "review/SKILL.md"
            )["instructions"],
            "Review instructions.",
        )
        self.assertEqual(
            loa_skills.load_markdown_skill("review/SKILL.md")["instructions"],
            "Review instructions.",
        )
        record = loa_skills.read_user_skill("review/SKILL.md")
        self.assertEqual(record["name"], "review/SKILL.md")
        self.assertEqual(record["description"], "Code review")
        loa_skills.save_user_skill(record["name"], record["content"])
        self.assertTrue(loa_skills.read_user_skill("review/SKILL.md")["command_only"])

    def test_directory_skill_paths_are_restricted_and_commands_are_unique(self) -> None:
        directory = self.skills_directory / "review"
        directory.mkdir()
        (directory / "SKILL.md").write_text("Review.", encoding="utf-8")
        (directory / "other.md").write_text("Not a skill.", encoding="utf-8")
        (self.skills_directory / "linked").symlink_to(directory, target_is_directory=True)
        linked_file = self.skills_directory / "linked-file"
        linked_file.mkdir()
        (linked_file / "SKILL.md").symlink_to(directory / "SKILL.md")
        for name in ("../review/SKILL.md", "review/other.md", "review/nested/SKILL.md",
                     "linked/SKILL.md", "linked-file/SKILL.md"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                loa_skills.load_markdown_skill(name)
        self.assertEqual([skill["name"] for skill in loa_skills.list_user_skills()], ["review/SKILL.md"])
        (self.skills_directory / "review.md").write_text("Duplicate command.", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate skill command"):
            loa_skills.list_user_skills()

    def test_markdown_skill_creation_and_saving_do_not_rewrite_frontmatter(self) -> None:
        original = (
            "---\ndescription: Hello\ncommand: /help-me\n"
            "command_only: false\n---\nBody\n"
        )
        path = loa_skills.create_markdown_skill("help-me", original)
        self.assertEqual(path.read_text(encoding="utf-8"), original)
        updated = original.replace("Body", "Updated")
        loa_skills.save_user_skill(path.name, updated)
        self.assertEqual(path.read_text(encoding="utf-8"), updated)
        self.assertTrue(loa_skills.read_user_skill(path.name)["command_only"])

    def test_python_skill_is_not_command_only(self) -> None:
        path = self.skills_directory / "tool.py"
        path.write_text('"""Tool."""\n', encoding="utf-8")
        loa_skills.save_user_skill(path.name, "new content")
        self.assertEqual(path.read_text(encoding="utf-8"), "new content")
        self.assertFalse(loa_skills.read_user_skill(path.name)["command_only"])


if __name__ == "__main__":
    unittest.main()
