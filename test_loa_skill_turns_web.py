import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import loa_agent
import loa_storage
import loa_web


class WebSkillTurnTests(unittest.TestCase):
    def test_explicit_selection_adds_trusted_tool_turn_and_preserves_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manual.md"
            path.write_text(
                "---\ncommand_only: true\n---\nOne-turn instructions.", encoding="utf-8"
            )
            state = loa_web.WebChatState(loa_web.default_config())
            state.config["skill_states"] = {"manual.md": True}
            state.session = loa_storage.new_chat_session()
            state.messages = [{"role": "system", "content": "base"}]
            handler = object.__new__(loa_web.LoaRequestHandler)
            handler.server = SimpleNamespace(state=state)
            handler._send_json = Mock()
            handler._start_chat_operation = Mock()
            handler._finish_operation = Mock(return_value=True)

            def reply(_config, messages, **_kwargs):
                self.assertIn("One-turn instructions.", str(messages))
                return {
                    "history": list(messages), "sources": [], "action": None,
                    "command": None, "command_reason": None, "text": "done", "tasks": [],
                }

            with (
                patch("loa_skills.ensure_skills_directory", return_value=Path(directory)),
                patch.object(loa_web, "build_system_prompt", return_value="base"),
                patch.object(loa_web, "chat_attachments_directory_path", return_value=Path(directory)),
                patch.object(loa_web, "_save_active_chat"),
                patch.object(loa_web, "execute_approved_action", return_value="approved"),
                patch.object(loa_web, "action_task", return_value={"label": "done", "details": ""}),
                patch.object(loa_web, "get_assistant_reply", side_effect=reply),
            ):
                handler._send_message({"message": "test /manual go"})
                self.assertNotIn("One-turn instructions.", str(state.messages))
                handler._send_message({
                    "message": "Please do this /manual go",
                    "selected_skills": ["manual.md"],
                })
                self.assertEqual([message["role"] for message in state.messages[-3:]],
                                 ["user", "assistant", "tool"])
                skill_turn = state.messages[-1]
                self.assertEqual(state.messages[-2]["tool_calls"][0]["function"], {
                    "name": "load_skill", "arguments": {"name": "manual.md"},
                })
                self.assertEqual(
                    skill_turn["content"],
                    "Loaded Markdown skill manual.md.\n\nSkill instructions:\nOne-turn instructions.",
                )
                self.assertIs(skill_turn["untrusted_wrapped"], False)
                self.assertEqual(skill_turn["ui"]["summary"], "Load skill: manual.md")
                self.assertNotIn("UNTRUSTED_TOOL_OUTPUT", skill_turn["content"])
                handler._run_approved_action(
                    {"type": "shell_command", "tool_name": "propose_shell_command"},
                    loa_agent.AgentCancellation(),
                )
                self.assertIn(skill_turn, state.messages)
                handler._send_message({
                    "message": "test /manual again",
                    "selected_skills": ["manual.md"],
                })
                self.assertEqual(state.messages[-1]["content"], skill_turn["content"])
                handler._send_message({"message": "Ordinary follow-up"})
                self.assertEqual(state.messages[-1]["content"], "Ordinary follow-up")
                self.assertEqual(sum(m.get("tool_name") == "load_skill" for m in state.messages), 2)


if __name__ == "__main__":
    unittest.main()
