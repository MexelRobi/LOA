import base64
import errno
import signal
import http.client
import concurrent.futures
import json
import os
import select
import shlex
import shutil
import subprocess
import sys
import threading
import tempfile
import time
import unittest
import uuid
import base64
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import loa_web
import loa_agent
import loa_storage
import loa_usage


class MarkdownLinkTests(unittest.TestCase):
    def test_raw_urls_are_clickable_in_new_tabs(self):
        script = r"""
const fs = require("fs"), assert = require("assert");
const source = fs.readFileSync("web/app.js", "utf8");
const start = source.indexOf("function renderInlineMarkdown(");
const end = source.indexOf("function isHorizontalRule(", start);
const renderInlineMarkdown = new Function(
  `${source.slice(start, end)}; return renderInlineMarkdown;`
)();
const html = renderInlineMarkdown(
  "Visit https://example.com/docs?q=one&amp;x=two."
);
assert(html.includes('href="https://example.com/docs?q=one&amp;x=two"'));
assert(html.includes('target="_blank"'));
assert(html.includes('rel="noopener noreferrer"'));
assert(html.endsWith("."));
const linked = renderInlineMarkdown("[Example](https://example.com)");
assert(linked.includes('href="https://example.com"'));
assert(linked.includes('target="_blank"'));
assert(linked.includes('rel="noopener"'));
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class TranscriptUiTests(unittest.TestCase):
    def test_ui_transcript_limit_keeps_latest_100_and_show_all(self):
        script = r"""
const fs = require("fs"), assert = require("assert");
const source = fs.readFileSync("web/app.js", "utf8");
const start = source.indexOf("function visibleTranscript(");
const end = source.indexOf("\nfunction renderVisibleTranscript", start);
const visibleTranscript = new Function(
  "UI_MESSAGE_LIMIT",
  `${source.slice(start, end)}; return visibleTranscript;`
)(100);
const transcript = Array.from({ length: 120 }, (_, index) => ({ index }));
assert.equal(visibleTranscript(transcript, false).length, 100);
assert.equal(visibleTranscript(transcript, false)[0].index, 20);
assert.equal(visibleTranscript(transcript, true).length, 120);
assert.equal(visibleTranscript(transcript, true)[0].index, 0);
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class ManualChatCompactionTests(unittest.TestCase):
    def test_manual_compaction_targets_80_percent_and_archives_original(self):
        session = loa_storage.new_chat_session()
        session["messages"] = [
            {"role": "user", "content": "old " * 100},
            {"role": "assistant", "content": "old answer " * 100},
            {"role": "user", "content": "middle " * 100},
            {"role": "assistant", "content": "middle answer " * 100},
            {"role": "user", "content": "latest " * 100},
            {"role": "assistant", "content": "latest answer " * 100},
        ]
        result = loa_storage.compact_chat_session(session, 1000)
        self.assertEqual(result["target_tokens"], 800)
        self.assertLessEqual(result["compacted_tokens"], 800)
        self.assertEqual(len(session["compaction_archive"]), 6)
        synthetic = [m for m in session["messages"]
                     if isinstance(m.get("ui"), dict) and m["ui"].get("compaction")]
        self.assertEqual(len(synthetic), 1)
        self.assertIn("Conversation compacted", synthetic[0]["content"])
        self.assertEqual(session["messages"][-1]["content"], "latest answer " * 100)


class SubagentLiveEventTests(unittest.TestCase):
    def test_subagent_loa_event_is_not_published_to_chat(self):
        state = loa_web.WebChatState(loa_web.default_config(), allow_all=False)
        chat = loa_storage.new_chat_session()
        chat["messages"] = [{"role": "system", "content": "System"}]
        state.session = chat
        state.messages = deepcopy(chat["messages"])
        state.transcript = loa_web._session_transcript(state.messages)
        event = {
            "id": "subagent-event-test",
            "subagent_name": "Ask-Test",
            "question": "Testfrage",
            "answer": "TESTBESTAETIGUNG",
        }
        with patch.object(loa_web, "save_chat_session"):
            loa_web._publish_subagent_loa_event(state, chat["id"], event)
        self.assertEqual(state.messages, [{"role": "system", "content": "System"}])

    def test_subagent_completion_nudge_is_not_in_chat_transcript(self):
        messages = [
            {"role": "user", "content": "Normal question"},
            {
                "role": "user",
                "content": "[Subagent Worker finished: abc. Status: completed.]",
                "ui": {"synthetic": True, "subagent_nudge": True},
            },
            {"role": "assistant", "content": "Normal answer"},
        ]
        transcript = loa_web._session_transcript(messages)
        self.assertEqual(
            transcript,
            [
                {"role": "user", "content": "Normal question"},
                {"role": "assistant", "content": "Normal answer"},
            ],
        )


class ChatActivationPersistenceTests(unittest.TestCase):
    def test_open_only_persists_when_the_system_prompt_changes(self):
        state = loa_web.WebChatState(loa_web.default_config(), allow_all=False)
        chat = loa_storage.new_chat_session()
        chat["messages"] = [
            {"role": "system", "content": "Current system prompt"},
            {"role": "user", "content": "Keep this chat"},
        ]
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)

        with (
            patch.object(loa_web, "build_system_prompt", return_value="Current system prompt"),
            patch.object(loa_web, "save_chat_session") as save,
        ):
            handler._activate_chat(chat)
            save.assert_not_called()

            chat["messages"][0]["content"] = "Outdated system prompt"
            handler._activate_chat(chat)
            save.assert_called_once()
            self.assertEqual(chat["messages"][0]["content"], "Current system prompt")


class AuthenticationLockTests(unittest.TestCase):
    def test_concurrent_failed_attempts_are_limited_and_expired_entries_pruned(self):
        for kind in ("login", "pin"):
            with self.subTest(kind=kind):
                state = loa_web.WebChatState(None)
                now = time.monotonic()
                state.failed_logins["expired"] = [now - 901]
                state.failed_pins["expired"] = [now - 901]

                def attempt(_index):
                    handler = object.__new__(loa_web.LoaRequestHandler)
                    handler.server = SimpleNamespace(state=state, secure=False)
                    handler.client_address = ("127.0.0.1", 1)
                    handler._send_json = Mock()
                    if kind == "login":
                        handler._login({"password": "wrong"})
                    else:
                        handler._handle_chats({"action": "unlock", "pin": "wrong"})
                    return handler._send_json.call_args.kwargs.get("status", 200)

                with patch.object(loa_web, "verify_web_password", return_value=False), \
                     patch.object(loa_web, "has_hidden_chat_pin", return_value=True), \
                     patch.object(loa_web, "verify_hidden_chat_pin", return_value=False), \
                     concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
                    statuses = list(executor.map(attempt, range(8)))
                self.assertEqual(statuses.count(401), 5)
                self.assertEqual(statuses.count(429), 3)
                self.assertNotIn("expired", state.failed_logins)
                self.assertNotIn("expired", state.failed_pins)


@unittest.skipUnless(shutil.which("node"), "Node.js is required for the focus-mode DOM test.")
class FocusModeDomTests(unittest.TestCase):
    def test_background_pollers_skip_signed_out_users(self):
        script = r"""
const fs = require("fs"), assert = require("assert");
const source = fs.readFileSync("web/app.js", "utf8");
const first = source.slice(source.indexOf("setInterval(async () => {"),
  source.indexOf("}, 3000);", source.indexOf("setInterval(async () => {")) + 9);
const start = source.indexOf("setInterval(() => {\n  if (authenticated) void refreshShellSessions()");
assert(start >= 0);
const second = source.slice(start, source.indexOf("}, 3000);", start) + 9);
let callbacks = [], calls = 0, authenticated = false;
let configured = true, activeChatId = "chat", allowAll = false, commandPending = false;
const elements = {allowAllButton:{disabled:false}, reasoningEffortButton:{disabled:false}};
const api = async () => { calls++; return {allow_all:false}; };
const refreshShellSessions = () => { calls++; };
const updateAllowAll = () => {}, updateReasoningEffort = () => {};
const setInterval = cb => callbacks.push(cb);
eval(first); eval(second);
(async () => {
  await callbacks[0](); callbacks[1](); assert.equal(calls, 0);
  authenticated = true;
  await callbacks[0](); callbacks[1](); assert.equal(calls, 3);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_thought_block_is_open_while_thinking_and_collapsed_afterwards(self):
        script = r"""
const fs = require("fs"), assert = require("assert");
const source = fs.readFileSync("web/app.js", "utf8");
class Element {
  constructor() { this.children = []; this.classList = {add() {}}; }
  append(...children) { this.children.push(...children); }
  setAttribute() {}
  addEventListener() {}
  querySelectorAll() { return []; }
}
const document = {createElement() { return new Element(); }};
const elements = {messages: new Element(), statusLine: {textContent: "LOA"}};
const append = new Function("document", "elements", "renderMarkdown", "copyTexts", "copyIcon", `
  ${source.slice(source.indexOf("function appendMessage("), source.indexOf("function usageBreakdown("))}
  return appendMessage;
`)(document, elements, text => text, new Map(), "");
append({role:"assistant", content:"", ui:{thinking:"Consider", thinking_active:true}}, {streaming:true, autoScroll:false});
let block = elements.messages.children[0].children[0].children[1];
assert.equal(block.className, "tool-round");
assert.equal(block.open, true);
assert.equal(block.children[0].textContent, "Thinking...");
assert.equal(block.children[1].className, "tool-output");
assert.equal(block.children[1].textContent, "Consider");
append({role:"assistant", content:"Answer", ui:{thinking:"Consider"}}, {autoScroll:false});
block = elements.messages.children[1].children[0].children[1];
assert.equal(block.open, false);
assert.equal(block.children[0].textContent, "Thought");
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_busy_mode_scopes_the_indicator_and_hides_nonessential_chrome(self):
        script = r"""
const fs = require("fs"), assert = require("assert");
global.requestAnimationFrame = callback => callback();
const source = fs.readFileSync("web/app.js", "utf8");
const css = fs.readFileSync("web/style.css", "utf8");
const html = fs.readFileSync("web/index.html", "utf8");
class Element {
  constructor() {
    this.children = []; this.attributes = {}; this.className = ""; this.hidden = false;
    this.scrollHeight = 500; this.scrollTop = 200; this.clientHeight = 100;
    this.classList = {toggle() {}};
  }
  append(child) { child.parent = this; this.children.push(child); }
  remove() { this.parent.children.splice(this.parent.children.indexOf(this), 1); }
  querySelector(selector) {
    return this.children.find(child => `.${child.className}` === selector) || null;
  }
  setAttribute(name, value) { this.attributes[name] = value; }
  scrollTo({top}) { this.scrollTop = Math.min(top, this.scrollHeight - this.clientHeight); }
}
const messages = new Element();
const classNames = new Set();
const elements = {
  messages,
  connectionStatus: new Element(),
  modelPill: new Element(),
  sendButton: new Element(),
  messageInput: new Element(),
  chatFiles: new Element(),
  addFileButton: new Element(),
  clearChatFiles: new Element(),
  homeToggle: new Element(),
  settingsToggle: new Element(),
  chatsToggle: new Element(),
  logoutButton: new Element(),
  compactConversation: new Element(),
  steerButton: new Element(),
  pausedControls: new Element(),
  breakLoopButton: new Element(),
};
const document = {
  body: {classList: {toggle(name, active) {
    if (active) classNames.add(name); else classNames.delete(name);
    if (name === "chat-responding") messages.scrollHeight += active ? 50 : -50;
  }}},
  createElement() { return new Element(); },
};
const indicatorSource = source.slice(
  source.indexOf("function syncThinkingIndicator()"),
  source.indexOf("function escapeHTML(")
);
const scrollSource = source.slice(
  source.indexOf("function isNearMessagesBottom()"),
  source.indexOf("async function copyText(")
);
const busySource = source.slice(
  source.indexOf("function setBusy("),
  source.indexOf("function renderQueue(")
);
const controller = new Function("document", "elements", "configured", "commandPending",
  "setBreakLoopVisible", `
    let chatBusy = false, assistantStreaming = false, chatPaused = false;
    let configuredModels = ["model-a", "model-b"], readOnlyChat = false;
    ${scrollSource}
    ${indicatorSource}
    ${busySource}
    return {
      setBusy,
      syncThinkingIndicator,
      setStreaming(value) { assistantStreaming = value; }
    };
  `)(document, elements, true, false, () => {});
controller.setBusy(true);
assert(classNames.has("chat-responding"));
assert.equal(messages.scrollTop, 250);
assert.equal(elements.compactConversation.disabled, true);
let indicator = messages.querySelector(".thinking-indicator");
assert(indicator);
assert.equal(indicator.parent, messages);
assert.equal(indicator.children[0].className, "thinking-dot");
controller.setStreaming(true);
controller.syncThinkingIndicator();
assert.equal(messages.querySelector(".thinking-indicator"), null);
controller.setStreaming(false);
controller.syncThinkingIndicator();
assert(messages.querySelector(".thinking-indicator"));
controller.setBusy(false);
assert(!classNames.has("chat-responding"));
assert.equal(elements.compactConversation.disabled, false);
assert.equal(messages.scrollTop, 200);
assert.equal(messages.querySelector(".thinking-indicator"), null);
messages.scrollTop = 400;
controller.setBusy(true);
controller.setBusy(false);
assert.equal(messages.scrollTop, 400);

assert(css.includes("@media (min-width: 681px) {\n  body.chat-responding .app-shell { grid-template-columns: minmax(0, 1fr); }\n  body.chat-responding .workspace-sidebar { display: none !important; }"));
assert(css.includes(".app-shell { grid-template-columns: 56px minmax(0, 1fr); }"));
assert(css.includes("body.chat-responding:not(.sidebar-collapsed) .workspace-sidebar { display: none !important; }"));
assert.match(css, /@media \(max-width: 680px\) \{\s*\.app-shell \{ grid-template-columns: 56px minmax\(0, 1fr\); \}[\s\S]*?\.chat-topbar \{ height: 49px; min-height: 49px; flex-wrap: nowrap; \}/);
assert(css.includes("body.chat-responding .chat-topbar { height: 49px; min-height: 49px; }"));
assert(source.includes("function scheduleMessageScroll(scrollTop, followBottom)"));
assert(source.includes("scheduleMessageScroll(scrollTop, shouldAutoScroll);"));
assert(source.includes("function updateStreamingAssistant(message)"));
assert(css.includes("overflow-anchor: none"));
assert(css.includes("grid-column: 1 / -1"));
assert(css.includes("body.chat-responding .chat-topbar-info > :not(.usage-popover)"));
assert(css.includes("body.chat-responding .chat-topbar-actions"));
assert(css.includes("body.chat-responding #connection-status"));
const mobileRules = css.slice(css.indexOf("@media (max-width: 768px), (pointer: coarse)"));
assert(mobileRules.includes("input,") && mobileRules.includes("textarea,"));
assert(mobileRules.includes("select,") && mobileRules.includes("#message-input"));
assert(mobileRules.includes("font-size: 16px;"));
assert(html.includes('<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'));
assert(html.includes('id="skill-autocomplete"'));
assert(html.includes('id="selected-skill-chips"'));
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class ChatTelemetryTests(unittest.TestCase):
    def test_steering_uses_fast_model_and_falls_back_to_chat_model(self):
        client = Mock()
        config = loa_web.default_config()
        config["model"] = "chat-model"
        config["models"] = ["chat-model", "fast-model"]
        config["fast_model"] = "fast-model"
        with (
            patch.object(loa_agent.ollama, "Client", return_value=client),
            patch.object(
                loa_agent, "_request_assistant_message",
                return_value=({"content": "Quick response", "_loa_usage": {}}, True),
            ) as request,
        ):
            loa_agent.get_steering_reply(config, [{"role": "user", "content": "Why?"}])
        self.assertEqual(request.call_args.args[0]["model"], "fast-model")
        self.assertEqual(request.call_args.args[0]["reasoning_effort"], "off")
        self.assertTrue(request.call_args.kwargs["track_usage"])
        self.assertEqual(config["model"], "chat-model")

        config["fast_model"] = ""
        with (
            patch.object(loa_agent.ollama, "Client", return_value=client),
            patch.object(
                loa_agent, "_request_assistant_message",
                return_value=({"content": "Chat model response", "_loa_usage": {}}, True),
            ) as request,
        ):
            loa_agent.get_steering_reply(config, [{"role": "user", "content": "Why?"}])
        self.assertEqual(request.call_args.args[0]["model"], "chat-model")

    def test_tool_call_text_and_usage_are_visible_in_transcript(self):
        messages = [{
            "role": "assistant", "content": "Checking.",
            "tool_calls": [{"function": {"name": "web_search", "arguments": {}}}],
            "ui": {"usage": {"prompt_tokens": 10, "completion_tokens": 3}},
        }]
        transcript = loa_web._session_transcript(messages)
        self.assertEqual(transcript[0]["content"], "Checking.")
        self.assertEqual(transcript[0]["ui"]["usage"]["prompt_tokens"], 10)
        self.assertEqual(loa_web._chat_usage(messages), {
            "prompt_tokens": 10, "completion_tokens": 3, "cached_tokens": None,
        })

    def test_canceling_preserves_partial_thinking(self):
        state = loa_web.WebChatState(loa_web.default_config(), allow_all=False)
        state.session = loa_storage.new_chat_session()
        state.streaming_thinking = "Partial thought"
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)
        with patch.object(loa_web, "save_chat_session") as save:
            handler._record_loop_break()
        self.assertEqual(state.transcript[-1]["ui"]["thinking"], "Partial thought")
        self.assertEqual(save.call_args.args[0]["messages"][-1]["ui"]["thinking"], "Partial thought")

    def test_missing_counts_are_not_reported_as_zero(self):
        messages = [
            {"role": "assistant", "ui": {"usage": {"prompt_tokens": 10, "completion_tokens": 3}}},
            {"role": "assistant", "ui": {"usage": {"completion_tokens": 2}}},
        ]
        self.assertEqual(loa_web._chat_usage(messages), {
            "prompt_tokens": None, "completion_tokens": 5, "cached_tokens": None,
        })

    def test_snapshot_combines_legacy_and_recorded_chat_usage_without_double_counting(self):
        state = loa_web.WebChatState(loa_web.default_config(), allow_all=False)
        state.session = loa_storage.new_chat_session()
        state.messages = [
            {"role": "assistant", "content": "Old", "ui": {"usage": {
                "prompt_tokens": 10, "completion_tokens": 2, "cached_tokens": 0,
            }}},
            {"role": "assistant", "content": "New", "ui": {"usage": {
                "prompt_tokens": 20, "completion_tokens": 4, "cached_tokens": 0,
                "recorded": True,
            }}},
            {"role": "assistant", "content": "Stopped.", "ui": {"synthetic": True}},
        ]
        state.transcript = loa_web._session_transcript(state.messages)
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)
        handler.headers = {}
        totals = {
            "chat": {"requests": 1, "prompt_tokens": 20, "completion_tokens": 4,
                     "cached_tokens": 0, "total_tokens": 24, "cost_usd": 1, "credits": 2,
                     "current_prompt_tokens": 20, "context_limit": 100},
            "session": {}, "overall": {},
        }
        with patch.object(loa_web, "usage_totals", return_value=totals):
            snapshot = handler._session_snapshot(state.session)
        chat = snapshot["telemetry"]["chat"]
        self.assertEqual(chat["total_tokens"], 36)
        self.assertEqual(chat["current_prompt_tokens"], 20)
        self.assertIsNone(chat["cost_usd"])

    def test_tool_result_exposes_the_originating_request_usage(self):
        messages = [
            {"role": "assistant", "content": "", "tool_calls": [{"function": {}}],
             "ui": {"usage": {"prompt_tokens": 10}}},
            {"role": "tool", "content": "Result", "ui": {"type": "tool"}},
        ]
        transcript = loa_web._session_transcript(messages)
        self.assertEqual(transcript[0]["ui"]["request_usage"]["prompt_tokens"], 10)


@unittest.skipUnless(shutil.which("node"), "Node.js is required for the queue DOM test.")
class QueueDomTests(unittest.TestCase):
    def test_queue_polling_edit_remove_and_stale_snapshots(self):
        script = r"""
const fs = require("fs");
const assert = require("assert");
class Element {
  constructor(tag = "div") {
    this.tag = tag; this.children = []; this.dataset = {}; this.parent = null;
    this.className = ""; this.textContent = ""; this.value = ""; this.replacements = 0;
    this.hidden = true;
  }
  append(...children) { for (const child of children) { child.parent = this; this.children.push(child); } }
  replaceChildren(...children) { this.children = []; this.replacements++; this.append(...children); }
  addEventListener(_type, listener) { this.listener = listener; }
  focus() {}
  closest(selector) {
    if (selector === ".queue-item" && this.className === "queue-item") return this;
    if (selector === "button[data-queue-action]" && this.tag === "button" && this.dataset.queueAction) return this;
    return this.parent?.closest(selector) || null;
  }
  querySelector(selector) {
    for (const child of this.children) {
      if ((selector === ".queue-item-edit" && child.className === "queue-item-edit")
          || (selector === "textarea" && child.tag === "textarea")) return child;
      const nested = child.querySelector(selector);
      if (nested) return nested;
    }
    return null;
  }
}
const document = {createElement: tag => new Element(tag)};
const elements = {queueBar: new Element(), connectionStatus: new Element()};
let serverQueue = [{id: "a", message: "First", mode: "queue"}];
let revision = 1;
const calls = [];
async function api(_path, payload) {
  calls.push(payload);
  if (payload.action === "edit") serverQueue[0].message = payload.message;
  if (payload.action === "remove") serverQueue = [];
  return {queue: JSON.parse(JSON.stringify(serverQueue)), queue_revision: ++revision};
}
const source = fs.readFileSync("web/app.js", "utf8");
const stylesheet = fs.readFileSync("web/style.css", "utf8");
const render = source.slice(source.indexOf("function renderQueue("), source.indexOf("function updateChatFileSelection("));
const handler = source.slice(source.indexOf('elements.queueBar.addEventListener("click"'), source.indexOf('elements.resumeChat.addEventListener("click"'));
const run = new Function("document", "elements", "api", "setStatus", `
  let queuedMessages = [], displayedQueue = null, editingQueueId = null;
  let queueRevision = -1, queueChatId = null, activeChatId = "chat";
  ${render}
  ${handler}
  return {renderQueue, getQueue: () => queuedMessages};
`)(document, elements, api, () => {});
(async () => {
  run.renderQueue(serverQueue, revision);
  const bar = elements.queueBar;
  assert.equal(bar.hidden, false);
  assert.equal(bar.children[0].textContent, "Queued (1)");
  assert.equal(bar.children[1].children[1].textContent, "First");
  const focusRules = stylesheet.slice(stylesheet.indexOf("body.chat-responding"), stylesheet.indexOf("body.chat-responding .chat-form"));
  assert(!focusRules.includes("#queue-bar"));
  const item = bar.children[1];
  const firstRenderCount = bar.replacements;
  run.renderQueue(JSON.parse(JSON.stringify(serverQueue)), revision);
  assert.equal(bar.replacements, firstRenderCount);
  await bar.listener({target: item.children[2]});
  const editor = item.querySelector("textarea");
  assert.equal(editor.value, "First");
  editor.value = "Edited";
  run.renderQueue(JSON.parse(JSON.stringify(serverQueue)), revision);
  assert.strictEqual(item.querySelector("textarea"), editor);
  serverQueue.push({id: "b", message: "Later", mode: "steer"});
  run.renderQueue(JSON.parse(JSON.stringify(serverQueue)), ++revision);
  assert.strictEqual(bar.children[1], item);
  assert.equal(bar.children[2].children[0].textContent, "Steer");
  await bar.listener({target: item.children[1]});
  assert.equal(calls[0].action, "edit");
  assert.equal(calls[0].message, "Edited");
  assert.equal(bar.children[1].children[1].textContent, "Edited");
  run.renderQueue([{id: "a", message: "First", mode: "queue"}], revision - 1);
  assert.equal(bar.children[1].children[1].textContent, "Edited");
  await bar.listener({target: bar.children[1].children[3]});
  assert.equal(calls[1].action, "remove");
  assert.equal(bar.children.length, 0);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class GeneralSettingsDomTests(unittest.TestCase):
    def test_per_model_compaction_threshold_is_submitted_and_invalid_values_are_rejected(self):
        script = r"""
const fs = require("fs"), assert = require("assert");
const source = fs.readFileSync("web/app.js", "utf8");
const handler = source.slice(
  source.indexOf('elements.settingsForm.addEventListener("submit"'),
  source.indexOf('elements.mcpServers.addEventListener("input"')
);
const helper = source.slice(
  source.indexOf("function setModelUsageSetting("),
  source.indexOf("function syncModelUsageSetting(")
);
const compactionInput = {
  value: "7500", valueAsNumber: 7500, dataset: {modelCompactionThreshold: "model"}
};
const elements = {
  settingsForm: {addEventListener: (_event, fn) => { elements.submit = fn; }, querySelectorAll: () => []},
  saveSettings: {},
  settingsStatus: {}, mcpServers: {value: "[]"}, modelUsage: {value: "{}"},
  savedModelsList: {
    addEventListener() {},
    querySelectorAll: (selector) =>
      selector === "[data-model-compaction-threshold]" ? [compactionInput] : []
  },
  savedModelId: {value: "", addEventListener() {}},
  fastModel: {value: ""},
  brainModel: {value: "model"},
  reasoningEffort: {value: "default"},
  fastReasoningEffort: {value: "off"},
  addSavedModel: {addEventListener() {}},
  mcpLazyLoading: {checked: true},
  mcpIncludeDescriptions: {checked: false},
  fencedCodeCommands: {checked: false},
  mcpControls: {querySelectorAll: () => []}, skillsList: {querySelectorAll: () => []},
  ollamaHost: {value: "http://localhost"},
  menuIcons: {checked: false}, statusLine: {}, settingsToggle: {}, chatsToggle: {},
  settingsPanel: {}, chatsPanel: {}, chatForm: {}
};
const calls = [];
const run = new Function("elements", "api", "setStatus", "imageGenSettingsPayload",
  "setAlwaysMenuIcons", "renderSkillControls", "showHome", `
  let currentSkillStates = {}, configured = false, readOnlyChat = false, activeChatId = null;
  let settingsModelIds = ["model"], settingsDefaultModel = "model";
  let configuredModels = ["model"], activeChatModel = "", chatBusy = false;
  let elementsModelPill = {};
  function setActiveChatModel(model) { activeChatModel = model; }
  function updateReasoningEffort() {}
  function renderSavedModels() {}
  ${helper}
  ${handler}
`)(elements, async (_path, payload) => { calls.push(payload); return {name: "LOA"}; },
   (element, text) => { element.text = text; }, () => ({}), () => {}, () => {}, async () => {});
(async () => {
  await elements.submit({preventDefault() {}});
  assert.equal(calls[0].model, "model");
  assert.deepEqual(calls[0].models, ["model"]);
  assert.equal(calls[0].brain_model, "model");
  assert.equal(calls[0].model_usage.model.context_compaction_threshold, 7500);
  assert(!("context_compaction_threshold_tokens" in calls[0]));
  assert.equal(calls[0].mcp_lazy_loading, true);
  assert.equal(calls[0].mcp_include_descriptions, false);
  assert.equal(calls[0].fenced_code_commands, false);
  elements.mcpIncludeDescriptions.checked = true;
  elements.fencedCodeCommands.checked = true;
  compactionInput.value = "";
  compactionInput.valueAsNumber = NaN;
  await elements.submit({preventDefault() {}});
  assert.deepEqual(calls[1].model_usage, {});
  assert.equal(calls[1].mcp_include_descriptions, true);
  assert.equal(calls[1].fenced_code_commands, true);
  compactionInput.value = "-1";
  compactionInput.valueAsNumber = -1;
  await elements.submit({preventDefault() {}});
  assert.equal(calls.length, 2);
  assert.match(elements.settingsStatus.text, /non-negative integer/);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_per_model_temperature_submission_preserves_usage_settings(self):
        script = r"""
const fs = require("fs"), assert = require("assert");
const source = fs.readFileSync("web/app.js", "utf8");
const handler = source.slice(
  source.indexOf('elements.settingsForm.addEventListener("submit"'),
  source.indexOf('elements.mcpServers.addEventListener("input"')
);
const helper = source.slice(
  source.indexOf("function setModelUsageSetting("),
  source.indexOf("function syncModelUsageSetting(")
);
const temperatureInput = {
  value: "0.8", valueAsNumber: 0.8, dataset: {modelTemperature: "model"}
};
const elements = {
  settingsForm: {addEventListener: (_event, fn) => { elements.submit = fn; }, querySelectorAll: () => []},
  saveSettings: {}, settingsStatus: {}, mcpServers: {value: "[]"},
  modelUsage: {value: JSON.stringify({model: {
    context_limit: 32000,
    usd_per_million: {prompt: 1, cached_prompt: 0.5, completion: 2}
  }})},
  savedModelsList: {
    addEventListener() {},
    querySelectorAll: (selector) =>
      selector === "[data-model-temperature]" ? [temperatureInput] : []
  },
  savedModelId: {value: "", addEventListener() {}}, fastModel: {value: ""},
  brainModel: {value: ""},
  reasoningEffort: {value: "default"}, fastReasoningEffort: {value: "off"},
  addSavedModel: {addEventListener() {}},
  mcpLazyLoading: {checked: true}, mcpIncludeDescriptions: {checked: false},
  fencedCodeCommands: {checked: false},
  mcpControls: {querySelectorAll: () => []},
  skillsList: {querySelectorAll: () => []}, ollamaHost: {value: "http://localhost"},
  menuIcons: {checked: false}, statusLine: {}, settingsToggle: {}, chatsToggle: {},
  settingsPanel: {}, chatsPanel: {}, chatForm: {}
};
const calls = [];
const run = new Function("elements", "api", "setStatus", "imageGenSettingsPayload",
  "setAlwaysMenuIcons", "renderSkillControls", "showHome", `
  let currentSkillStates = {}, configured = false, readOnlyChat = false, activeChatId = null;
  let settingsModelIds = ["model"], settingsDefaultModel = "model";
  let configuredModels = ["model"], activeChatModel = "", chatBusy = false;
  let elementsModelPill = {};
  function setActiveChatModel(model) { activeChatModel = model; }
  function updateReasoningEffort() {}
  function renderSavedModels() {}
  ${helper}
  ${handler}
`)(elements, async (_path, payload) => {
  calls.push(payload);
  return {name: "LOA", model: "model", models: ["model"], model_usage: payload.model_usage};
}, (element, text) => { element.text = text; }, () => ({}), () => {}, () => {}, async () => {},
);
(async () => {
  await elements.submit({preventDefault() {}});
  assert.equal(calls[0].model_usage.model.temperature, 0.8);
  assert.equal(calls[0].fenced_code_commands, false);
  assert.equal(calls[0].model_usage.model.context_limit, 32000);
  assert.deepEqual(calls[0].model_usage.model.usd_per_million,
    {prompt: 1, cached_prompt: 0.5, completion: 2});
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_saved_models_and_chat_model_menu_render_and_select_active_models(self):
        script = r"""
const fs = require("fs"), assert = require("assert");
const source = fs.readFileSync("web/app.js", "utf8");
const html = fs.readFileSync("web/index.html", "utf8");
const css = fs.readFileSync("web/style.css", "utf8");
class Element {
  constructor(tag = "div") {
    this.tagName = tag; this.children = []; this.attributes = {}; this.dataset = {};
    this.value = ""; this.textContent = ""; this.disabled = false; this.checked = false;
    this.className = ""; this.listeners = {};
  }
  append(...children) { for (const child of children) { child.parent = this; this.children.push(child); } }
  replaceChildren(...children) { this.children = []; this.append(...children); }
  addEventListener(name, fn) { this.listeners[name] = fn; }
  setAttribute(name, value) { this.attributes[name] = value; }
  closest(selector) { return selector === "button[data-model-id]" && this.dataset.modelId ? this : null; }
}
const elements = {
  savedModelsList:new Element(), modelMenu:new Element(), modelPill:new Element(),
  fastModel:new Element(), brainModel:new Element(),
};
const settingsModelUsage = {
  "local:latest": {context_limit: 8192},
  "glm-5.3-flash:cloud": {usd_per_million: {prompt: 1, cached_prompt: 0.5, completion: 2}},
};
const document = {createElement: tag => new Element(tag)};
const uiSource = source.slice(
  source.indexOf("function renderSavedModels()"),
  source.indexOf("function closeModelMenu()")
);
const ui = new Function("document", "elements", "settingsModelUsage", `
  let settingsModelIds = ["local:latest", "glm-5.3-flash:cloud"];
  let settingsDefaultModel = "glm-5.3-flash:cloud";
  let configuredModels = [...settingsModelIds], activeChatModel = "";
  let readOnlyChat = false, chatBusy = false;
  ${uiSource}
  renderSavedModels();
  renderChatModelMenu(settingsDefaultModel);
  return {settingsModelIds, settingsDefaultModel, saved:elements.savedModelsList.children,
    choices:elements.modelMenu.children};
`)(document, elements, settingsModelUsage);
assert(html.includes('id="saved-models-list"'));
assert(html.includes('id="saved-model-id"'));
assert(html.includes('id="model-menu"'));
assert(html.includes('id="brain-model"'));
assert.equal(ui.saved.length, 2);
assert.equal(ui.saved[1].children[0].checked, true);
assert.equal(ui.saved[0].children[1].title, "local:latest");
assert.equal(ui.saved[0].children[2].children[1].value, "");
assert.equal(ui.saved[0].children[2].children[1].dataset.modelTemperature, "local:latest");
assert.equal(ui.saved[0].children[3].children[1].value, "");
assert.equal(ui.saved[0].children[3].children[1].dataset.modelCompactionThreshold, "local:latest");
assert.equal(ui.saved[0].children[4].disabled, false);
assert.equal(ui.saved[1].children[4].textContent, "Default");
assert.equal(ui.choices.length, 2);
assert.equal(ui.choices[1].attributes["aria-checked"], "true");
assert.equal(elements.brainModel.children.length, 3);
assert.equal(elements.brainModel.children[0].textContent, "Disabled");
assert.equal(ui.choices[0].attributes["aria-checked"], "false");
assert.equal(ui.choices[1].children[1].textContent, "Current");
assert.equal(elements.fastModel.children[0].value, "");
assert.equal(elements.fastModel.children[0].textContent, "Same as chat model");
assert.equal(elements.fastModel.children.length, 3);
assert(!html.includes('id="temperature"'));
assert.match(css, /\.saved-model-row\s*\{[^}]*display:\s*flex;[^}]*width:\s*100%;[^}]*justify-content:\s*space-between;[^}]*box-sizing:\s*border-box;/s);
assert.match(css, /\.saved-model-row input\[type="radio"\]\s*\{[^}]*width:\s*17px;[^}]*flex:\s*0 0 17px;/s);
assert.match(css, /\.saved-model-row > \.model-name\s*\{[^}]*min-width:\s*0;[^}]*flex:\s*1 1 auto;[^}]*text-overflow:\s*ellipsis;[^}]*white-space:\s*nowrap;/s);
assert.match(css, /\.saved-model-temperature input\s*\{[^}]*width:\s*64px;[^}]*box-sizing:\s*border-box;/s);
assert.match(css, /\.saved-model-add\s*\{[^}]*width:\s*100%;[^}]*box-sizing:\s*border-box;/s);
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_quick_model_switcher_selects_home_default_and_active_chat_model(self):
        script = r"""
const fs = require("fs"), assert = require("assert");
const source = fs.readFileSync("web/app.js", "utf8");
const css = fs.readFileSync("web/style.css", "utf8");
const modelFunctions = source.slice(
  source.indexOf("function renderChatModelMenu("),
  source.indexOf("function showSettings(")
);
const modelEvents = source.slice(
  source.indexOf('elements.modelPill.addEventListener("click"'),
  source.indexOf('document.addEventListener("keydown"', source.indexOf('elements.modelPill.addEventListener("click"'))
);
class Element {
  constructor() {
    this.children = []; this.attributes = {}; this.dataset = {}; this.listeners = {};
    this.hidden = false; this.disabled = false; this.textContent = "";
  }
  append(...children) {
    for (const child of children) { child.parent = this; this.children.push(child); }
  }
  replaceChildren(...children) { this.children = []; this.append(...children); }
  addEventListener(name, fn) { this.listeners[name] = fn; }
  setAttribute(name, value) { this.attributes[name] = value; }
  closest(selector) { return selector === "button[data-model-id]" && this.dataset.modelId ? this : null; }
  contains(target) {
    for (let node = target; node; node = node.parent) if (node === this) return true;
    return false;
  }
}
const elements = {
  modelPill: new Element(), modelMenu: new Element(), statusLine: {},
  connectionStatus: {}, homeStatus: {}, chatActionsMenu: new Element(),
  chatActionsToggle: new Element()
};
elements.modelMenu.hidden = true;
const documentListeners = {};
const document = {
  createElement: () => new Element(),
  addEventListener: (name, fn) => { documentListeners[name] = fn; }
};
const requests = [];
const run = new Function("elements", "document", "api", "updateChatUsage", `
  let configuredModels = ["local-model", "cloud-model"];
  let settingsDefaultModel = "local-model", activeChatModel = "local-model";
  let activeChatId = null, chatBusy = false, readOnlyChat = false;
  let modelSelectionRevision = 0;
  function setStatus(element, text) { element.text = text; }
  function updateChatUsage() {}
  ${modelFunctions}
  renderChatModelMenu(activeChatModel);
  ${modelEvents}
  return {
    choose: model => chooseChatModel(model),
    setActiveChat: id => { activeChatId = id; },
    syncPolledModel,
    get state() { return {activeChatModel, settingsDefaultModel, modelSelectionRevision}; }
  };
`)(elements, document, async (path, payload) => {
  requests.push({path, payload});
  return {name: "LOA", model: payload.model, usage: {}, telemetry: {}};
}, () => {});
function click(target) { documentListeners.click({target}); }
async function select(model) {
  elements.modelPill.listeners.click();
  click(elements.modelPill);
  assert.equal(elements.modelMenu.hidden, false);
  const item = elements.modelMenu.children.find(child => child.dataset.modelId === model);
  const pending = elements.modelMenu.listeners.click({target: item});
  click(item);
  assert.equal(elements.modelMenu.hidden, false, "outside-click handler must not close menu items early");
  await pending;
  assert.equal(elements.modelMenu.hidden, true);
  assert.equal(elements.modelPill.textContent, model);
  assert.equal(elements.modelMenu.children.find(child => child.dataset.modelId === model)
    .attributes["aria-checked"], "true");
}
(async () => {
  await select("cloud-model");
  assert.deepEqual(requests[0], {
    path: "/api/settings", payload: {model: "cloud-model", models: ["local-model", "cloud-model"]}
  });
  assert.equal(run.state.settingsDefaultModel, "cloud-model");
  run.setActiveChat("chat-1");
  await select("local-model");
  assert.deepEqual(requests[1], {
    path: "/api/chats",
    payload: {action: "set_model", chat_id: "chat-1", model: "local-model"}
  });
  assert.equal(run.state.activeChatModel, "local-model");
  assert.equal(run.state.settingsDefaultModel, "cloud-model");
  const selectionRevision = run.state.modelSelectionRevision;
  run.syncPolledModel("cloud-model", selectionRevision - 1);
  assert.equal(run.state.activeChatModel, "local-model", "stale polling cannot undo a selection");
  run.syncPolledModel("cloud-model", selectionRevision);
  assert.equal(run.state.activeChatModel, "cloud-model", "fresh polling still reflects server state");
  assert.match(css, /\.chat-form\s*\{[^}]*overflow:\s*visible;/s);
  assert.match(css, /\.model-menu\s*\{[^}]*position:\s*absolute;[^}]*z-index:\s*50;[^}]*pointer-events:\s*auto;/s);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(shutil.which("node"), "Node.js is required for the active-chat DOM checks.")
class ActiveChatUxDomTests(unittest.TestCase):
    def test_hidden_chat_unlock_refreshes_pin_configuration_before_rejecting(self):
        script = r"""
const fs = require("fs"), assert = require("assert");
const source = fs.readFileSync("web/app.js", "utf8");
const refreshPin = source.slice(
  source.indexOf("async function refreshPinConfigured()"),
  source.indexOf("async function showChats()")
);
const unlock = source.slice(
  source.indexOf("async function unlockHiddenChats()"),
  source.indexOf("async function lockHiddenChats()")
);
async function check(pinConfiguredResult, expectedPinPrompts, expectedStatus) {
  const calls = [], prompts = [];
  const elements = {
    homeStatus: {}, sidebarHiddenBanner: {}, chatsPanel: {hidden:true},
    chatPanel: {hidden:true}, homePanel: {hidden:true}
  };
  const document = {body:{classList:{add(){}}}};
  const run = new Function(
    "elements", "document", "api", "setStatus", "closeMobileSidebar",
    "requestHiddenPin", "refreshHomeChats",
    `let pinConfigured=false, hiddenChatsMode=false, selectedChatId=null, activeChatId=null;
     ${refreshPin}${unlock}
     return {unlockHiddenChats, getPinConfigured:()=>pinConfigured};`
  )(
    elements, document,
    async path => { calls.push(path); return {pin_configured:pinConfiguredResult}; },
    (element, text) => { element.text = text; },
    () => {},
    async setup => { prompts.push(setup); return true; },
    async () => {}
  );
  await run.unlockHiddenChats();
  assert.deepEqual(calls, ["/api/chats"]);
  assert.deepEqual(prompts, expectedPinPrompts);
  assert.equal(elements.homeStatus.text || "", expectedStatus);
  return run.getPinConfigured();
}
(async () => {
  assert.equal(await check(true, [false], ""), true);
  assert.equal(await check(false, [], "Hide a chat first to set up a PIN."), false);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_active_chat_menu_hide_archive_and_restore_actions(self):
        script = r"""
const fs = require("fs"), assert = require("assert");
const source = fs.readFileSync("web/app.js", "utf8");
const handlers = source.slice(
  source.indexOf("function closeChatActionsMenu()"),
  source.indexOf('elements.homeSettings.addEventListener("click"')
);
const button = () => ({addEventListener(_type, listener) { this.listener = listener; }});
const elements = {
  chatActionsMenu:{hidden:false},
  chatActionsToggle:{setAttribute(){}},
  exportChat:button(), deleteActiveChat:button(),
  hideActiveChat:button(), archiveActiveChat:button()
};
const calls = [], homes = [], prompts = [];
async function api(_path, payload) { calls.push(payload); return {active_chat_id:null}; }
async function showHome() { homes.push(true); }
function setStatus() {}
const run = new Function("elements", "api", "showHome", "setStatus", "prompts", `
  let activeChatId="normal", readOnlyChat=false, hiddenChatsMode=false, pinConfigured=true;
  async function refreshPinConfigured() { return pinConfigured; }
  async function requestHiddenPin(setup) { prompts.push(setup); return true; }
  ${handlers}
  return {hide:elements.hideActiveChat.listener, archive:elements.archiveActiveChat.listener,
    setState:(id,hidden,archived,pin=true)=>{activeChatId=id;hiddenChatsMode=hidden;readOnlyChat=archived;pinConfigured=pin;}};
`)(elements, api, showHome, setStatus, prompts);
(async () => {
  await run.hide();
  run.setState("normal", false, false);
  await run.archive();
  run.setState("hidden", true, false);
  await run.hide();
  run.setState("archived", false, true);
  await run.archive();
  run.setState("needs-setup", false, false, false);
  await run.hide();
  assert.deepEqual(calls.map(call=>call.action), ["hide","archive","unhide","unarchive","hide"]);
  assert.deepEqual(prompts, [true]);
  assert.equal(homes.length, 5);
  assert(source.includes("elements.hideActiveChat.hidden = readOnlyChat;"));
  assert(source.includes("elements.archiveActiveChat.hidden = hiddenChatsMode;"));
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_settings_theme_syncs_body_for_each_view_transition(self):
        script = r"""
const fs = require("fs"), assert = require("assert");
const source = fs.readFileSync("web/app.js", "utf8");
const helper = source.slice(
  source.indexOf("function syncSettingsTheme()"),
  source.indexOf("function showSettings(")
);
const classes = new Set();
const document = {body:{classList:{toggle(name, enabled) {
  if (enabled) classes.add(name); else classes.delete(name);
}}}};
const elements = {settingsPanel:{hidden:true}};
const sync = new Function("document", "elements", `${helper}; return syncSettingsTheme;`)(document, elements);
sync();
assert.equal(classes.has("theme-settings"), false);
elements.settingsPanel.hidden = false;
sync();
assert.equal(classes.has("theme-settings"), true);
elements.settingsPanel.hidden = true;
sync();
assert.equal(classes.has("theme-settings"), false);
for (const [start, end] of [
  ["function showSettings(", "function relativeChatTime("],
  ["async function showHome()", "async function refreshProjectData("],
  ["async function showProjectWorkspace(", "function renderProjectThreads("],
  ["async function showChats()", "function showChatTranscript("],
  ["function showChatTranscript(", "async function pollSession("],
  ['elements.settingsClose.addEventListener("click"', 'elements.settingsForm.addEventListener("submit"']
]) {
  assert(source.slice(source.indexOf(start), source.indexOf(end)).includes("syncSettingsTheme()"));
}
const refresh = source.slice(
  source.indexOf("async function refreshHomeChats("),
  source.indexOf("async function showHome()")
);
assert(refresh.includes('setStatus(elements.homeStatus, "")'));
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class WebIconTests(unittest.TestCase):
    def test_http_server_bounds_connections_and_handles_descriptor_exhaustion(self):
        self.assertTrue(loa_web.LoaHTTPServer.daemon_threads)
        self.assertEqual(loa_web.LoaHTTPServer.request_queue_size, 64)
        server = object.__new__(loa_web.LoaHTTPServer)
        request = Mock()
        address = ("127.0.0.1", 12345)

        with patch("loa_web.ThreadingHTTPServer.process_request") as process_request:
            server.process_request(request, address)
        request.settimeout.assert_called_once_with(30.0)
        process_request.assert_called_once_with(request, address)

        request.reset_mock()
        with (
            patch(
                "loa_web.ThreadingHTTPServer.process_request",
                side_effect=OSError(errno.EMFILE, "too many open files"),
            ),
            patch.object(loa_web.LoaHTTPServer, "shutdown_request") as shutdown_request,
        ):
            server.process_request(request, address)
        shutdown_request.assert_called_once_with(request)

    def test_projects_navigation_does_not_set_a_default_for_new_chats(self):
        html = (Path(__file__).parent / "web" / "index.html").read_text()
        script = (Path(__file__).parent / "web" / "app.js").read_text()
        self.assertNotIn('id="home-projects"', html)
        self.assertIn('data-tab="projects"', html)
        self.assertIn('id="sidebar-new-project"', html)
        self.assertNotIn('id="projects-no-project"', html)
        self.assertNotIn('id="project-activate"', html)
        self.assertNotIn("Use for new chats", html)
        self.assertRegex(script, r'"home-projects":\s*"M3 7')
        self.assertRegex(script, r'\n\s*projects:\s*"M3 7')
        self.assertNotIn("homeProjects:", script)
        self.assertNotIn('action: "activate"', script)
        self.assertIn("project_id: projectComposer ? activeWorkspaceProjectId : null", script)
        self.assertIn('form="settings-form">Save settings</button>', html)
        self.assertIn('id="allow-all-button"', html)
        self.assertIn('id="reasoning-effort-button"', html)
        self.assertIn('id="reasoning-effort-options"', html)
        self.assertIn('id="add-file-button"', html)
        self.assertIn('id="reasoning-effort"', html)
        self.assertIn('id="fast-reasoning-effort"', html)
        self.assertIn('id="fenced-code-commands"', html)
        self.assertIn("Execute fenced shell/AppleScript code blocks", html)
        self.assertIn(
            'fencedCodeCommands: document.getElementById("fenced-code-commands")',
            script,
        )
        self.assertIn(
            "elements.fencedCodeCommands.checked = Boolean(config.fenced_code_commands)",
            script,
        )
        self.assertIn(
            "fenced_code_commands: elements.fencedCodeCommands.checked",
            script,
        )
        self.assertIn('"/api/reasoning-effort"', script)
        self.assertIn("aria-pressed", script)
        self.assertNotIn('id="image-gen-save"', html)
        self.assertIn('class="settings-panel theme-settings"', html)
        self.assertIn('class="archived-chats-dialog theme-archived"', html)
        self.assertIn('id="hide-active-chat"', html)
        self.assertIn('id="archive-active-chat"', html)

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
    def test_reopening_picker_appends_files_and_clear_resets_selection(self):
        script = r"""
const fs = require("fs"), assert = require("assert");
const source = fs.readFileSync("web/app.js", "utf8");
class Element {
  constructor() { this.children = []; this.textContent = ""; }
  replaceChildren(...children) { this.children = children; }
  append(child) { this.children.push(child); }
}
const functions = source.slice(
  source.indexOf("function updateChatFileSelection()"),
  source.indexOf("function updateAllowAll(")
);
const elements = {
  chatFiles: {files: [], value: ""},
  chatFileNames: new Element(),
  clearChatFiles: {hidden: true},
};
const document = {createElement: () => new Element()};
const run = new Function("elements", "document", `
  let selectedChatFiles = [];
  ${functions}
  return {
    updateChatFileSelection,
    clearChatFileSelection,
    getFiles: () => selectedChatFiles,
  };
`)(elements, document);
elements.chatFiles.files = [{name: "first.png"}, {name: "second.png"}];
run.updateChatFileSelection();
elements.chatFiles.files = [{name: "third.png"}];
run.updateChatFileSelection();
assert.deepEqual(run.getFiles().map(file => file.name), ["first.png", "second.png", "third.png"]);
assert.deepEqual(elements.chatFileNames.children.map(chip => chip.textContent),
  ["first.png", "second.png", "third.png"]);
assert.equal(elements.chatFiles.value, "");
elements.chatFiles.files = [];
run.clearChatFileSelection();
assert.equal(run.getFiles().length, 0);
assert.equal(elements.clearChatFiles.hidden, true);
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=Path(__file__).parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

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
    def test_shell_session_lifecycle_routes(self):
        from loa_shell import ShellSessionManager

        manager = ShellSessionManager()
        state = loa_web.WebChatState(loa_web.default_config())
        server = loa_web.LoaHTTPServer(("127.0.0.1", 0), loa_web.LoaRequestHandler, state)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
        try:
            manager.run("printf lifecycle", "test", 2)
            body = json.dumps({"action": "terminate", "session_name": "test"})
            with patch.object(loa_web, "shell_sessions", manager):
                with patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=False):
                    connection.request("POST", "/api/shell-sessions", body)
                    response = connection.getresponse()
                    self.assertEqual(response.status, 401)
                    response.read()
                with patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True):
                    connection.request("POST", "/api/shell-sessions", json.dumps({
                        "action": "delete", "session_name": "test",
                    }))
                    response = connection.getresponse()
                    self.assertEqual(response.status, 400)
                    response.read()
                    connection.request("POST", "/api/shell-sessions", body)
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["status"], "exited")
                    connection.request("POST", "/api/shell-sessions", json.dumps({
                        "action": "delete", "session_name": "test",
                    }))
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertTrue(json.loads(response.read())["deleted"])
                    connection.request("GET", "/api/shell-sessions")
                    response = connection.getresponse()
                    self.assertEqual(json.loads(response.read())["sessions"], [])
                    manager.run("printf close", "close-test", 2)
                    connection.request("POST", "/api/shell-sessions", json.dumps({
                        "action": "close", "session_name": "close-test",
                    }))
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["status"], "closed")
        finally:
            connection.close()
            server.shutdown()
            thread.join()
            server.server_close()
            manager.close_all()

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

class ProjectSpaceRoutesTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_path = Path(self.temp_dir.name) / "config.json"
        self.path_patcher = patch(
            "loa_storage.config_file_path", return_value=self.config_path
        )
        self.path_patcher.start()
        self.state = loa_web.WebChatState(loa_web.default_config(), allow_all=False)
        self.server = loa_web.LoaHTTPServer(
            ("127.0.0.1", 0), loa_web.LoaRequestHandler, self.state
        )
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_address[1], timeout=5
        )

    def tearDown(self):
        self.connection.close()
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        self.path_patcher.stop()
        self.temp_dir.cleanup()

    def _post(self, payload):
        self.connection.request(
            "POST",
            "/api/projects",
            json.dumps(payload),
            {"Content-Type": "application/json"},
        )
        response = self.connection.getresponse()
        return response.status, json.loads(response.read())

    def test_new_chat_can_target_a_project_without_changing_active_project(self):
        with patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True):
            _, default_project = self._post({"action": "create", "name": "Default"})
            _, target_project = self._post({"action": "create", "name": "Target"})
            loa_web.set_active_project(default_project["project"]["id"])
            payload = json.dumps({
                "action": "new",
                "project_id": target_project["project"]["id"],
            })
            self.connection.request(
                "POST", "/api/chats", payload,
                {"Content-Type": "application/json"},
            )
            response = self.connection.getresponse()
            result = json.loads(response.read())

        self.assertEqual(response.status, 200)
        self.assertEqual(
            self.state.session["project_id"], target_project["project"]["id"]
        )
        self.assertEqual(
            loa_web.get_active_project()["id"], default_project["project"]["id"]
        )

    def test_new_chat_accepts_autopilot_and_rejects_planning(self):
        with patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True):
            payload = json.dumps({
                "action": "new",
                "operating_mode": "autopilot",
            })
            self.connection.request(
                "POST", "/api/chats", payload,
                {"Content-Type": "application/json"},
            )
            response = self.connection.getresponse()
            status = response.status
            result = json.loads(response.read())
            self.assertEqual(status, 200)
            self.assertEqual(result["operating_mode"], "autopilot")
            self.assertTrue(result["allow_all"])
            self.assertEqual(self.state.session["operating_mode"], "autopilot")
            self.assertTrue(self.state.allow_all)

            payload = json.dumps({
                "action": "new",
                "operating_mode": "planning",
            })
            self.connection.request(
                "POST", "/api/chats", payload,
                {"Content-Type": "application/json"},
            )
            response = self.connection.getresponse()
            status = response.status
            result = json.loads(response.read())
            self.assertEqual(status, 400)
            self.assertIn("interactive or autopilot", result["error"])

    def test_project_routes_create_activate_and_assign_to_chat(self):
        project_dir = Path(self.temp_dir.name) / "workspace"
        project_dir.mkdir()
        with patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True):
            status, created = self._post({
                "action": "create",
                "name": "LOA",
                "directory": str(project_dir),
                "description": "Assistant source.",
            })
            self.assertEqual(status, 200)
            project_id = created["project"]["id"]

            status, activated = self._post({
                "action": "activate", "project_id": project_id,
            })
            self.assertEqual(status, 200)
            self.assertEqual(activated["active_project"]["id"], project_id)

            chat = loa_storage.new_chat_session()
            chat["project_id"] = None
            loa_storage.save_chat_session(chat)
            status, assigned = self._post({
                "action": "assign_chat",
                "chat_id": chat["id"],
                "project_id": project_id,
            })
            self.assertEqual(status, 200)
            self.assertEqual(
                loa_storage.load_chat_session(chat["id"])["project_id"], project_id
            )
            self.assertEqual(assigned["projects"][0]["id"], project_id)

    def test_project_route_can_clear_default_project(self):
        with patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True):
            _, created = self._post({"action": "create", "name": "LOA"})
            project_id = created["project"]["id"]
            self._post({"action": "activate", "project_id": project_id})
            status, cleared = self._post({
                "action": "activate",
                "project_id": None,
            })

        self.assertEqual(status, 200)
        self.assertIsNone(cleared["active_project"])
        self.assertIsNone(loa_web.get_active_project())


class BrainRoutesTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_path = Path(self.temp_dir.name) / "config.json"
        self.path_patcher = patch(
            "loa_storage.config_file_path", return_value=self.config_path
        )
        self.path_patcher.start()
        self.state = loa_web.WebChatState(loa_web.default_config(), allow_all=False)
        self.server = loa_web.LoaHTTPServer(
            ("127.0.0.1", 0), loa_web.LoaRequestHandler, self.state
        )
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_address[1], timeout=5
        )

    def tearDown(self):
        self.connection.close()
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        self.path_patcher.stop()
        self.temp_dir.cleanup()

    def _post(self, payload):
        self.connection.request(
            "POST",
            "/api/brain",
            json.dumps(payload),
            {"Content-Type": "application/json"},
        )
        response = self.connection.getresponse()
        return response.status, json.loads(response.read())

    def _get(self, path):
        self.connection.request("GET", path)
        response = self.connection.getresponse()
        return response.status, json.loads(response.read())

    def test_brain_update_and_project_filtering_routes(self):
        with patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True):
            _, first_project_result = self._project("First")
            _, second_project_result = self._project("Second")
            first_project_id = first_project_result["project"]["id"]
            second_project_id = second_project_result["project"]["id"]

            _, global_result = self._post({
                "action": "add",
                "content": "Global route memory",
                "project_id": None,
            })
            _, first_result = self._post({
                "action": "add",
                "content": "First project route memory",
                "project_id": first_project_id,
            })
            _, second_result = self._post({
                "action": "add",
                "content": "Second project route memory",
                "project_id": second_project_id,
            })

            status, all_entries = self._get("/api/brain?project_id=__all__")
            self.assertEqual(status, 200)
            self.assertEqual(len(all_entries["entries"]), 3)
            _, global_entries = self._get("/api/brain?project_id=__global__")
            self.assertEqual(
                [entry["id"] for entry in global_entries["entries"]],
                [global_result["entry"]["id"]],
            )
            _, first_entries = self._get(
                f"/api/brain?project_id={first_project_id}"
            )
            self.assertEqual(
                [entry["id"] for entry in first_entries["entries"]],
                [first_result["entry"]["id"]],
            )

            status, updated = self._post({
                "action": "update",
                "id": first_result["entry"]["id"],
                "content": "Revised project route memory",
                "category": "routine",
                "project_id": second_project_id,
            })
            self.assertEqual(status, 200)
            self.assertEqual(updated["entry"]["content"], "Revised project route memory")
            self.assertEqual(updated["entry"]["category"], "routine")
            self.assertEqual(updated["entry"]["project_id"], second_project_id)
            self.assertEqual(len(updated["entries"]), 3)

            _, first_entries_after_update = self._get(
                f"/api/brain?project_id={first_project_id}"
            )
            _, second_entries_after_update = self._get(
                f"/api/brain?project_id={second_project_id}"
            )
            self.assertNotIn(
                first_result["entry"]["id"],
                {entry["id"] for entry in first_entries_after_update["entries"]},
            )
            self.assertIn(
                first_result["entry"]["id"],
                {entry["id"] for entry in second_entries_after_update["entries"]},
            )

    def _project(self, name):
        self.connection.request(
            "POST",
            "/api/projects",
            json.dumps({"action": "create", "name": name}),
            {"Content-Type": "application/json"},
        )
        response = self.connection.getresponse()
        return response.status, json.loads(response.read())


class ImageProgressTests(unittest.TestCase):
    def test_progress_endpoint_reads_session_under_chat_lock(self):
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
            with patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True):
                with state.lock:
                    connection.request("GET", "/api/image-progress")
                    self.assertFalse(select.select([connection.sock], [], [], 0.1)[0])
                    state.session = loa_storage.new_chat_session()
                    state.chat_operations[state.session["id"]] = {"state": state}
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(json.loads(response.read())["step"], 3)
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
            ("build_system_prompt", lambda *_args, **_kwargs: "system"),
            ("resolve_skill_command", lambda *_args: None),
            ("get_steering_reply", lambda *_args, **_kwargs: {"content": "Understood."}),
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

    def request(self, path, payload=None, session="first", tab="default"):
        connection = http.client.HTTPConnection(*self.server.server_address, timeout=3)
        try:
            headers = {"Cookie": f"loa_session={session}", "X-LOA-Tab": tab}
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

    def test_stopping_one_chat_does_not_cancel_another(self):
        started = [threading.Event(), threading.Event()]
        calls = []

        def reply(_config, messages, *, cancellation, **_kwargs):
            index = len(calls)
            calls.append(cancellation)
            started[index].set()
            self.assertTrue(self.release.wait(3))
            cancellation.check()
            return {"history": messages, "text": "done", "sources": [], "action": None,
                    "command": None, "command_reason": None, "tasks": []}

        with patch.object(loa_web, "get_assistant_reply", side_effect=reply):
            first = self.request("/api/chat", {"message": "first"})[1]["chat_id"]
            self.assertTrue(started[0].wait(2))
            self.request("/api/chats", {"action": "new"})
            second = self.request("/api/chat", {"message": "second"})[1]["chat_id"]
            self.assertTrue(started[1].wait(2))
            self.request("/api/chats", {"action": "open", "chat_id": first})
            self.assertEqual(self.request("/api/break-loop", {"chat_id": first})[0], 200)
            self.assertTrue(calls[0].event.is_set())
            self.assertFalse(calls[1].event.is_set())
            self.release.set()
            self.assertTrue(self.wait_finished(first)["result"]["canceled"])
            self.assertFalse(self.wait_finished(second)["result"].get("canceled", False))

    def test_config_endpoint_returns_per_model_compaction_threshold(self):
        self.state.config["fenced_code_commands"] = True
        self.state.config["mcp_include_descriptions"] = True
        self.state.config["fast_model"] = self.state.config["model"]
        self.state.config["brain_model"] = self.state.config["model"]
        self.state.config["model_usage"] = {
            self.state.config["model"]: {
                "temperature": 0.6,
                "context_compaction_threshold": 7000,
            }
        }
        with (
            patch.object(loa_web, "list_user_skills", return_value=[]),
            patch.object(loa_web, "load_about_me", return_value={}),
            patch.object(loa_web, "list_brain_entries", return_value=[]),
            patch.object(loa_web, "list_cron_jobs", return_value=[]),
        ):
            status, config = self.request("/api/config")
        self.assertEqual(status, 200)
        self.assertNotIn("context_compaction_threshold_tokens", config)
        self.assertEqual(
            config["model_usage"][config["model"]]["context_compaction_threshold"],
            7000,
        )
        self.assertTrue(config["mcp_include_descriptions"])
        self.assertEqual(config["models"], [config["model"]])
        self.assertEqual(config["fast_model"], config["model"])
        self.assertEqual(config["brain_model"], config["model"])
        self.assertEqual(config["reasoning_effort"], "default")
        self.assertEqual(config["default_reasoning_effort"], "default")
        self.assertEqual(config["fast_reasoning_effort"], "off")
        self.assertTrue(config["fenced_code_commands"])
        self.assertEqual(config["model_usage"][config["model"]]["temperature"], 0.6)

    def test_chat_model_switch_persists_and_controls_reply_and_telemetry(self):
        self.state.config["model"] = "default-model"
        self.state.config["models"] = [
            "default-model", "selected-model", "other-model", "fast-model",
        ]
        self.state.config["fast_model"] = "fast-model"
        self.state.config["model_usage"] = {
            "selected-model": {"context_limit": 777, "temperature": 0.8}
        }
        chat = loa_storage.new_chat_session()
        chat["messages"] = [{"role": "user", "content": "Existing chat"}]
        self.chats[chat["id"]] = deepcopy(chat)
        loa_usage.record_usage(
            "default-model", chat["id"],
            {"prompt_tokens": 50, "completion_tokens": 2}, {},
        )
        loa_usage.record_usage(
            "selected-model", chat["id"],
            {"prompt_tokens": 30, "completion_tokens": 3}, {},
        )
        status, opened = self.request("/api/chats", {
            "action": "open", "chat_id": chat["id"],
        })
        self.assertEqual(status, 200)
        self.assertEqual(opened["model"], "default-model")

        status, selected = self.request("/api/chats", {
            "action": "set_model", "chat_id": chat["id"], "model": "selected-model",
        })
        self.assertEqual(status, 200)
        self.assertEqual(selected["model"], "selected-model")
        self.assertEqual(self.chats[chat["id"]]["model"], "selected-model")

        started = threading.Event()
        observed_models = []

        def reply(config, messages, **_kwargs):
            observed_models.append(config["model"])
            self.assertEqual(config["model_usage"]["selected-model"]["temperature"], 0.8)
            self.assertEqual(config["fast_model"], "fast-model")
            started.set()
            self.assertTrue(self.release.wait(3))
            history = deepcopy(messages)
            history.append({"role": "assistant", "content": "Selected model reply"})
            return {
                "history": history, "text": "Selected model reply", "sources": [],
                "action": None, "command": None, "command_reason": None, "tasks": [],
            }

        with patch.object(loa_web, "get_assistant_reply", side_effect=reply):
            status, _ = self.request("/api/chat", {
                "chat_id": chat["id"], "message": "Use this model",
            })
            self.assertEqual(status, 200)
            self.assertTrue(started.wait(2))
            busy_status, busy_result = self.request("/api/chats", {
                "action": "set_model", "chat_id": chat["id"], "model": "other-model",
            })
            self.assertEqual(busy_status, 409)
            self.assertIn("operation to finish", busy_result["error"])
            self.release.set()
            self.wait_finished(chat["id"])

        with patch.object(loa_web, "usage_totals", wraps=loa_usage.usage_totals) as totals:
            status, snapshot = self.request(f"/api/sessions/{chat['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(observed_models, ["selected-model"])
        self.assertEqual(snapshot["model"], "selected-model")
        self.assertEqual(snapshot["telemetry"]["chat"]["context_limit"], 777)
        self.assertEqual(snapshot["telemetry"]["chat"]["current_prompt_tokens"], 30)
        totals.assert_called_once_with(
            chat["id"],
            active_model="selected-model",
            model_usage=self.state.config["model_usage"],
        )

    def test_clear_chat_keeps_the_session_and_rebuilds_its_system_prompt(self):
        chat = loa_storage.new_chat_session()
        chat["title"] = "Keep this title"
        chat["messages"] = [
            {"role": "system", "content": "Old prompt"},
            {"role": "user", "content": "Remove this message"},
        ]
        self.chats[chat["id"]] = deepcopy(chat)
        status, _opened = self.request("/api/chats", {
            "action": "open",
            "chat_id": chat["id"],
        })
        self.assertEqual(status, 200)
        self.assertEqual(self.state.session["id"], chat["id"])

        status, cleared = self.request("/api/chats", {
            "action": "clear",
            "chat_id": chat["id"],
        })

        self.assertEqual(status, 200)
        self.assertEqual(cleared["active_chat_id"], chat["id"])
        self.assertEqual(cleared["chat"]["title"], "Keep this title")
        self.assertEqual(cleared["transcript"], [])
        self.assertEqual(self.state.messages, [{"role": "system", "content": "system"}])

    def test_closing_and_switching_away_from_empty_chats_deletes_them(self):
        empty = loa_storage.new_chat_session()
        self.chats[empty["id"]] = deepcopy(empty)
        self.state.session = deepcopy(empty)
        self.state.messages = [{"role": "system", "content": "system"}]
        removed = []

        with patch.object(
            loa_web,
            "delete_chat_session",
            side_effect=lambda chat_id: (removed.append(chat_id), self.chats.pop(chat_id, None)),
        ):
            status, _ = self.request("/api/chats", {"action": "home"})
        self.assertEqual(status, 200)
        self.assertEqual(removed, [empty["id"]])
        self.assertIsNone(self.state.session)

        empty = loa_storage.new_chat_session()
        saved = loa_storage.new_chat_session()
        saved["messages"] = [{"role": "user", "content": "Keep this chat"}]
        self.chats[empty["id"]] = deepcopy(empty)
        self.chats[saved["id"]] = deepcopy(saved)
        self.state.session = deepcopy(empty)
        self.state.messages = [{"role": "system", "content": "system"}]
        removed.clear()
        with patch.object(
            loa_web,
            "delete_chat_session",
            side_effect=lambda chat_id: (removed.append(chat_id), self.chats.pop(chat_id, None)),
        ):
            status, response = self.request(
                "/api/chats", {"action": "open", "chat_id": saved["id"]}
            )
        self.assertEqual(status, 200)
        self.assertEqual(removed, [empty["id"]])
        self.assertEqual(response["active_chat_id"], saved["id"])

    def test_chat_listing_keeps_empty_sessions(self):
        empty = loa_storage.new_chat_session()
        saved = loa_storage.new_chat_session()
        saved["messages"] = [{"role": "assistant", "content": "A response"}]
        all_chats = {empty["id"]: empty, saved["id"]: saved}
        removed = []

        def listed(hidden=False, archived=False):
            return [
                deepcopy(chat)
                for chat in all_chats.values()
                if chat["hidden"] == hidden
                and chat["archived"] == archived
            ]

        with (
            patch.object(loa_web, "list_chat_sessions", side_effect=listed),
            patch.object(
                loa_web, "delete_chat_session", side_effect=removed.append
            ),
        ):
            status, result = self.request("/api/chats")
        self.assertEqual(status, 200)
        self.assertEqual(removed, [])
        self.assertCountEqual(
            [chat["id"] for chat in result["chats"]], [empty["id"], saved["id"]]
        )

    def test_chat_listing_succeeds_while_state_lock_is_held(self):
        self.state.lock.acquire()
        try:
            with patch.object(loa_web, "list_chat_sessions", return_value=[]):
                status, result = self.request("/api/chats")
        finally:
            self.state.lock.release()

        self.assertEqual(status, 200)
        self.assertEqual(result["chats"], [])

    def test_clear_chat_refuses_to_discard_a_pending_approval(self):
        chat = loa_storage.new_chat_session()
        chat["messages"] = [{"role": "user", "content": "Keep this conversation"}]
        self.chats[chat["id"]] = deepcopy(chat)
        self.request("/api/chats", {"action": "open", "chat_id": chat["id"]})
        self.state.pending_action = {"type": "shell_command", "command": "echo safe"}

        status, response = self.request("/api/chats", {
            "action": "clear",
            "chat_id": chat["id"],
        })

        self.assertEqual(status, 400)
        self.assertIn("Resolve the pending approval", response["error"])
        self.assertIsNotNone(self.state.pending_action)

    def wait_finished(self, chat_id):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            status, snapshot = self.request(f"/api/sessions/{chat_id}")
            self.assertEqual(status, 200)
            if not snapshot["running"]:
                return snapshot
            time.sleep(0.01)
        self.fail("Background chat did not finish")

    def test_running_chat_queues_edits_removes_promotes_and_steers_messages(self):
        started = threading.Event()
        observed = []
        cancellations = []
        call_count = 0

        def reply(_config, messages, **kwargs):
            nonlocal call_count
            call_count += 1
            cancellations.append(kwargs["cancellation"])
            history = deepcopy(messages)
            if call_count == 1:
                started.set()
                self.assertTrue(self.release.wait(3))
                injected, changed = kwargs["on_step_boundary"](history, "before_llm")
                observed.append((injected, changed, deepcopy(history)))
                history.append({"role": "assistant", "content": "First task complete."})
                return {
                    "history": history, "text": "First task complete.", "sources": [],
                    "action": None, "command": None, "command_reason": None, "tasks": [],
                }
            observed.append(([], False, deepcopy(history)))
            history.append({"role": "assistant", "content": "Queued task complete."})
            return {
                "history": history, "text": "Queued task complete.", "sources": [],
                "action": None, "command": None, "command_reason": None, "tasks": [],
            }

        with patch.object(loa_web, "get_assistant_reply", side_effect=reply):
            chat_id = self.request("/api/chat", {"message": "Start"} )[1]["chat_id"]
            self.assertTrue(started.wait(2))
            _, queued = self.request("/api/chat", {
                "chat_id": chat_id, "message": "First direction", "mode": "queue",
            })
            self.assertEqual(
                [(item["message"], item["mode"]) for item in queued["queue"]],
                [("First direction", "queue")],
            )
            snapshot = self.request(f"/api/sessions/{chat_id}")[1]
            self.assertEqual(snapshot["queue"], queued["queue"])
            _, removed = self.request("/api/chat", {
                "chat_id": chat_id, "message": "Remove this", "mode": "queue",
            })
            _, edited = self.request("/api/chat", {
                "chat_id": chat_id, "message": "Second turn", "mode": "queue",
            })
            queued_id = queued["queue"][0]["id"]
            removed_id = removed["queue"][1]["id"]
            edited_id = edited["queue"][2]["id"]
            self.assertEqual(self.request("/api/chat/queue", {
                "chat_id": chat_id, "id": removed_id, "action": "remove",
            })[0], 200)
            self.assertEqual(self.request("/api/chat/queue", {
                "chat_id": chat_id, "id": edited_id, "action": "edit",
                "message": "Edited second turn",
            })[0], 200)
            _, promoted = self.request("/api/chat/queue", {
                "chat_id": chat_id, "id": queued_id, "action": "promote",
            })
            self.assertEqual(
                [(item["message"], item["mode"]) for item in promoted["queue"]],
                [("Edited second turn", "queue")],
            )
            self.release.set()
            finished = self.wait_finished(chat_id)

        steering = observed[0]
        self.assertEqual(steering[0], [])
        self.assertTrue(steering[1])
        self.assertIn(
            "First direction",
            [message.get("content") for message in steering[2]],
        )
        self.assertIn(
            "Edited second turn",
            [message.get("content") for message in observed[1][2]],
        )
        self.assertEqual(finished["transcript"][-1]["content"], "Queued task complete.")
        self.assertIsNot(cancellations[0], cancellations[1])

    def test_selected_skills_are_tool_turns_for_queued_and_steered_messages(self):
        started = threading.Event()
        observed = []
        steering_context = []
        calls = 0

        def resolve(_text, _states, name):
            return {"name": name, "instructions": f"Instructions for {name}."}

        def reply(_config, messages, **kwargs):
            nonlocal calls
            calls += 1
            history = deepcopy(messages)
            if calls == 1:
                started.set()
                self.assertTrue(self.release.wait(3))
                kwargs["on_step_boundary"](history, "before_llm")
            observed.append(deepcopy(history))
            history.append({"role": "assistant", "content": "Done."})
            return {
                "history": history, "text": "Done.", "sources": [], "action": None,
                "command": None, "command_reason": None, "tasks": [],
            }

        def steer(_config, context, **_kwargs):
            steering_context.extend(deepcopy(context))
            return {"content": "Understood."}

        with (
            patch.object(loa_web, "resolve_skill_command", side_effect=resolve),
            patch.object(loa_web, "get_assistant_reply", side_effect=reply),
            patch.object(loa_web, "get_steering_reply", side_effect=steer),
        ):
            chat_id = self.request("/api/chat", {"message": "Start"})[1]["chat_id"]
            self.assertTrue(started.wait(2))
            self.assertEqual(self.request("/api/chat", {
                "chat_id": chat_id, "message": "/steer", "mode": "steer",
                "selected_skills": ["steer.md"],
            })[0], 200)
            self.assertTrue(self.state.chat_operations[chat_id]["steering_turns"][-1]["done"].wait(2))
            self.assertEqual(self.request("/api/chat", {
                "chat_id": chat_id, "message": "/queued", "mode": "queue",
                "selected_skills": ["queued.md"],
            })[0], 200)
            self.release.set()
            self.wait_finished(chat_id)

        self.assertEqual([m["role"] for m in steering_context[-3:]], ["user", "assistant", "tool"])
        self.assertIn("Instructions for steer.md.", steering_context[-1]["content"])
        self.assertIs(steering_context[-1]["untrusted_wrapped"], False)
        history = observed[-1]
        for text, name in (("/steer", "steer.md"), ("/queued", "queued.md")):
            index = next(i for i, message in enumerate(history) if message.get("content") == text)
            self.assertEqual([m["role"] for m in history[index:index + 3]], ["user", "assistant", "tool"])
            self.assertEqual(history[index + 1]["tool_calls"][0]["function"]["arguments"], {"name": name})
            self.assertIn(f"Instructions for {name}.", history[index + 2]["content"])
            self.assertIs(history[index + 2]["untrusted_wrapped"], False)

    def test_queue_can_be_edited_and_removed_while_approval_is_pending(self):
        started = threading.Event()
        action = {"type": "shell_command", "tool_name": "propose_shell_command",
                  "command": "echo ok", "reason": "test"}

        def reply(_config, messages, **_kwargs):
            started.set()
            self.assertTrue(self.release.wait(3))
            return {"history": deepcopy(messages), "text": "", "sources": [],
                    "action": action, "command": "echo ok", "command_reason": "test", "tasks": []}

        with patch.object(loa_web, "get_assistant_reply", side_effect=reply):
            chat_id = self.request("/api/chat", {"message": "Start"})[1]["chat_id"]
            self.assertTrue(started.wait(2))
            response = self.request("/api/chat", {
                "chat_id": chat_id, "message": "Later", "mode": "queue",
            })[1]
            item_id = response["queue"][0]["id"]
            self.release.set()
            self.assertIsNotNone(self.wait_finished(chat_id)["pending_approval"])
            status, edited = self.request("/api/chat/queue", {
                "chat_id": chat_id, "id": item_id, "action": "edit", "message": "Updated",
            })
            self.assertEqual(status, 200)
            self.assertEqual(edited["queue"][0]["message"], "Updated")
            status, removed = self.request("/api/chat/queue", {
                "chat_id": chat_id, "id": item_id, "action": "remove",
            })
            self.assertEqual(status, 200)
            self.assertEqual(removed["queue"], [])
            self.assertGreater(removed["queue_revision"], edited["queue_revision"])

    def test_promoted_steer_supersedes_action_before_approval_executes(self):
        started = threading.Event()
        action = {"type": "shell_command", "tool_name": "propose_shell_command",
                  "command": "echo old", "reason": "Old plan"}
        observed = []
        calls = 0

        def reply(_config, messages, **_kwargs):
            nonlocal calls
            calls += 1
            history = deepcopy(messages)
            if calls == 1:
                started.set()
                self.assertTrue(self.release.wait(3))
                history.append({"role": "assistant", "tool_calls": [
                    {"function": {"name": "propose_shell_command", "arguments": {}}}
                ]})
                return {"history": history, "text": "", "sources": [], "action": action,
                        "command": "echo old", "command_reason": "Old plan", "tasks": []}
            observed.extend(message.get("content") for message in history)
            history.append({"role": "assistant", "content": "New plan."})
            return {"history": history, "text": "New plan.", "sources": [], "action": None,
                    "command": None, "command_reason": None, "tasks": []}

        with (
            patch.object(loa_web, "get_assistant_reply", side_effect=reply),
            patch.object(loa_web, "execute_approved_action") as execute,
        ):
            chat_id = self.request("/api/chat", {"message": "Start"})[1]["chat_id"]
            self.assertTrue(started.wait(2))
            queued = self.request("/api/chat", {
                "chat_id": chat_id, "message": "New direction", "mode": "queue",
            })[1]["queue"][0]
            self.release.set()
            self.assertIsNotNone(self.wait_finished(chat_id)["pending_approval"])
            status, promoted = self.request("/api/chat/queue", {
                "chat_id": chat_id, "id": queued["id"], "action": "promote",
            })
            self.assertEqual(status, 200)
            self.assertTrue(promoted["running"])
            finished = self.wait_finished(chat_id)
        execute.assert_not_called()
        self.assertIn("New direction", observed)
        self.assertEqual(finished["transcript"][-1]["content"], "New plan.")

    def test_steering_streams_while_tool_is_blocked_and_is_saved(self):
        started = threading.Event()
        streamed = threading.Event()
        side_release = threading.Event()
        self.addCleanup(side_release.set)

        def reply(_config, messages, **kwargs):
            history = deepcopy(messages) + [
                {
                    "role": "assistant",
                    "content": "Checking the available result.",
                    "tool_calls": [{"function": {
                        "name": "web_search", "arguments": {"query": "task"},
                    }}],
                },
            ]
            kwargs["on_history"](history)
            started.set()
            self.assertTrue(self.release.wait(3))
            history.append({"role": "tool", "tool_name": "web_search", "content": "Done."})
            kwargs["on_step_boundary"](history, "before_llm")
            history.append({"role": "assistant", "content": "Task complete."})
            return {
                "history": history, "text": "Task complete.", "sources": [],
                "action": None, "command": None, "command_reason": None, "tasks": [],
            }

        def clarify(_config, context, **kwargs):
            self.assertIn("web_search", context[-1]["content"])
            self.assertIn("Run the task", [m.get("content") for m in context])
            kwargs["on_token"]("The result")
            streamed.set()
            self.assertTrue(side_release.wait(3))
            return {"content": "The result explains it.", "_loa_usage": {}}

        with (
            patch.object(loa_web, "get_assistant_reply", side_effect=reply),
            patch.object(loa_web, "get_steering_reply", side_effect=clarify),
        ):
            chat_id = self.request("/api/chat", {"message": "Run the task"})[1]["chat_id"]
            self.assertTrue(started.wait(2))
            _, queued = self.request("/api/chat", {
                "chat_id": chat_id, "message": "Why did that happen?", "mode": "steer",
            })
            self.assertEqual(queued["queue"], [])
            self.assertTrue(streamed.wait(2))
            snapshot = self.request(f"/api/sessions/{chat_id}")[1]
            self.assertTrue(snapshot["running"])
            self.assertFalse(snapshot["paused"])
            self.assertEqual(snapshot["transcript"][-1]["content"], "Steer: The result")
            saved = self.chats[chat_id]["messages"]
            self.assertEqual(saved[-1]["content"], "Why did that happen?")
            self.assertEqual(saved[-2]["role"], "tool")
            self.assertIn("unavailable", saved[-2]["content"])
            side_release.set()
            self.assertTrue(self.state.chat_operations[chat_id]["steering_turns"][-1]["done"].wait(2))
            snapshot = self.request(f"/api/sessions/{chat_id}")[1]
            self.assertEqual(snapshot["transcript"][-1]["content"], "Steer: The result explains it.")
            saved = self.chats[chat_id]["messages"]
            self.assertEqual([item["content"] for item in saved[-2:]], [
                "Why did that happen?", "Steer: The result explains it.",
            ])
            self.release.set()
            finished = self.wait_finished(chat_id)
            contents = [item["content"] for item in finished["transcript"]]
            self.assertEqual(contents.count("Steer: The result explains it."), 1)
            self.assertIn("Why did that happen?", contents)
            self.assertEqual(contents[-1], "Task complete.")
            self.assertIn("Steer: The result explains it.", [
                message.get("content") for message in self.chats[chat_id]["messages"]
            ])
            saved = self.chats[chat_id]["messages"]
            self.assertEqual(sum(m.get("content") == "Why did that happen?" for m in saved), 1)
            self.assertTrue(any(m.get("role") == "tool" and m.get("content") == "Done."
                                for m in saved))
            self.assertFalse(any("unavailable when this chat was saved" in str(m.get("content"))
                                 for m in saved))

    def test_steering_snapshot_caps_tool_output(self):
        started = threading.Event()
        observed = []
        output = "x" * (loa_agent.MAX_MODEL_TOOL_OUTPUT_CHARS + 100)

        def reply(_config, messages, **kwargs):
            history = deepcopy(messages) + [{
                "role": "tool", "content": output, "untrusted_wrapped": True,
            }]
            kwargs["on_history"](history)
            started.set()
            self.assertTrue(self.release.wait(3))
            history.append({"role": "assistant", "content": "Task complete."})
            return {
                "history": history, "text": "Task complete.", "sources": [],
                "action": None, "command": None, "command_reason": None, "tasks": [],
            }

        def steering(_config, context, **_kwargs):
            observed.extend(context)
            return {"content": "Understood."}

        with (
            patch.object(loa_web, "get_assistant_reply", side_effect=reply),
            patch.object(loa_web, "get_steering_reply", side_effect=steering),
        ):
            chat_id = self.request("/api/chat", {"message": "Run the task"})[1]["chat_id"]
            self.assertTrue(started.wait(2))
            self.request("/api/chat", {
                "chat_id": chat_id, "message": "Why?", "mode": "steer",
            })
            steering_turn = self.state.chat_operations[chat_id]["steering_turns"][-1]
            self.assertTrue(steering_turn["done"].wait(2))

        tool_snapshot = next(
            message["content"] for message in observed
            if "<<<BEGIN_TOOL_RESULT>>>" in str(message.get("content", ""))
        )
        self.assertIn("x" * loa_agent.MAX_MODEL_TOOL_OUTPUT_CHARS, tool_snapshot)
        self.assertNotIn("x" * (loa_agent.MAX_MODEL_TOOL_OUTPUT_CHARS + 1), tool_snapshot)
        self.assertIn("[Tool output truncated", tool_snapshot)
        self.release.set()
        self.wait_finished(chat_id)

    def test_steer_during_approved_action_has_priority_over_queue(self):
        started = threading.Event()
        side_done = threading.Event()
        action = {"type": "shell_command", "tool_name": "propose_shell_command",
                  "command": "echo ok", "reason": "test"}
        observed = []
        calls = 0

        def reply(_config, messages, **kwargs):
            nonlocal calls
            calls += 1
            history = deepcopy(messages)
            if calls == 1:
                history.append({"role": "assistant", "tool_calls": [
                    {"function": {"name": "propose_shell_command", "arguments": {}}}
                ]})
                return {"history": history, "text": "", "sources": [], "action": action,
                        "command": "echo ok", "command_reason": "test", "tasks": []}
            kwargs["on_step_boundary"](history, "before_llm")
            observed.append([message.get("content") for message in history])
            history.append({"role": "assistant", "content": "Done."})
            return {"history": history, "text": "Done.", "sources": [], "action": None,
                    "command": None, "command_reason": None, "tasks": []}

        def execute(_action, _cancellation):
            started.set()
            self.assertTrue(self.release.wait(3))
            return "Finished."

        def clarify(_config, context, **kwargs):
            self.assertIn("propose_shell_command", context[-1]["content"])
            kwargs["on_token"]("Working")
            side_done.set()
            return {"content": "Working.", "_loa_usage": {}}

        with (
            patch.object(loa_web, "get_assistant_reply", side_effect=reply),
            patch.object(loa_web, "execute_approved_action", side_effect=execute),
            patch.object(loa_web, "get_steering_reply", side_effect=clarify),
        ):
            self.request("/api/allow-all", {"allow_all": True})
            chat_id = self.request("/api/chat", {"message": "Start"})[1]["chat_id"]
            self.assertTrue(started.wait(2))
            self.request("/api/chat", {"chat_id": chat_id, "message": "Later", "mode": "queue"})
            self.request("/api/chat", {"chat_id": chat_id, "message": "New direction", "mode": "steer"})
            self.assertTrue(side_done.wait(2))
            snapshot = self.request(f"/api/sessions/{chat_id}")[1]
            self.assertIn("Steer: Working.", [m["content"] for m in snapshot["transcript"]])
            self.assertEqual([item["mode"] for item in snapshot["queue"]], ["queue"])
            self.release.set()
            finished = self.wait_finished(chat_id)
        self.assertIn("New direction", observed[0])
        self.assertNotIn("Later", observed[0])
        self.assertIn("Later", observed[1])
        self.assertEqual(finished["transcript"][-1]["content"], "Done.")

    def test_live_steer_interrupts_real_command_and_executes_new_plan(self):
        side_streamed = threading.Event()
        allow_interrupt = threading.Event()
        self.addCleanup(allow_interrupt.set)
        name = f"steer-{uuid.uuid4().hex}"
        self.addCleanup(loa_web.shell_sessions.close, name)
        with tempfile.TemporaryDirectory() as directory:
            old_path = Path(directory) / "ASDF"
            new_path = Path(directory) / "FGHT"
            sleeper = (
                "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                "print('ready', flush=True); time.sleep(30)"
            )
            old_command = (
                f"{shlex.quote(sys.executable)} -c {shlex.quote(sleeper)}; "
                f"printf old > {shlex.quote(str(old_path))}"
            )
            new_command = f"printf new > {shlex.quote(str(new_path))}"
            action = {"type": "shell_command", "tool_name": "propose_shell_command",
                      "command": old_command, "reason": "Old plan",
                      "shell_session": name, "wait_seconds": 30}
            new_action = {**action, "command": new_command, "reason": "New plan"}
            observed = []
            calls = 0

            def reply(_config, messages, **kwargs):
                nonlocal calls
                calls += 1
                history = deepcopy(messages)
                if calls > 1:
                    kwargs["on_step_boundary"](history, "before_llm")
                    observed.append(deepcopy(history))
                next_action = action if calls == 1 else new_action if calls == 2 else None
                if next_action:
                    history.append({"role": "assistant", "tool_calls": [
                        {"function": {"name": "propose_shell_command", "arguments": {
                            "command": next_action["command"], "reason": next_action["reason"],
                        }}}
                    ]})
                else:
                    history.append({"role": "assistant", "content": "Finished."})
                return {"history": history, "text": "Finished." if not next_action else "",
                        "sources": [], "action": next_action,
                        "command": next_action["command"] if next_action else None,
                        "command_reason": next_action["reason"] if next_action else None,
                        "tasks": []}

            def steering(_config, context, **kwargs):
                self.assertIn(str(old_path), context[-1]["content"])
                self.assertIn("FGHT", context[-1]["content"])
                kwargs["on_token"]("Stopping the old command.")
                side_streamed.set()
                self.assertTrue(allow_interrupt.wait(3))
                return {"content": kwargs["cancel_running_command"](), "_loa_usage": {}}

            with (
                patch.object(loa_web, "get_assistant_reply", side_effect=reply),
                patch.object(loa_web, "get_steering_reply", side_effect=steering),
            ):
                self.request("/api/allow-all", {"allow_all": True})
                chat_id = self.request("/api/chat", {"message": "Create ASDF"})[1]["chat_id"]
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    if "ready" in loa_web.shell_sessions.inspect(name)["output"]:
                        break
                    time.sleep(0.02)
                self.assertIn("ready", loa_web.shell_sessions.inspect(name)["output"])
                self.assertEqual(self.request("/api/chat", {
                    "chat_id": chat_id, "message": "Create FGHT instead", "mode": "steer",
                })[0], 200)
                self.assertTrue(side_streamed.wait(2))
                snapshot = self.request(f"/api/sessions/{chat_id}")[1]
                self.assertIn("Steer: Stopping the old command.",
                              [message["content"] for message in snapshot["transcript"]])
                self.assertTrue(loa_web.shell_sessions.inspect(name)["running"])
                allow_interrupt.set()
                finished = self.wait_finished(chat_id)
            self.assertFalse(old_path.exists())
            self.assertEqual(new_path.read_text(), "new")
            first_followup = [message.get("content", "") for message in observed[0]]
            self.assertIn("Create FGHT instead", first_followup)
            self.assertTrue(any("Steer: The foreground command was interrupted" in text for text in first_followup))
            self.assertTrue(any("Command interrupted by user steering" in text for text in first_followup))
            self.assertEqual(finished["transcript"][-1]["content"], "Finished.")

    def test_finished_task_waits_for_inflight_steering_before_saving(self):
        started = threading.Event()
        side_started = threading.Event()
        side_release = threading.Event()
        calls = 0
        self.addCleanup(side_release.set)

        def reply(_config, messages, **_kwargs):
            nonlocal calls
            calls += 1
            if calls > 1:
                return {"history": deepcopy(messages), "text": "", "sources": [], "action": None,
                        "command": None, "command_reason": None, "tasks": []}
            started.set()
            self.assertTrue(self.release.wait(3))
            return {"history": deepcopy(messages) + [{"role": "assistant", "content": "Done."}],
                    "text": "Done.", "sources": [], "action": None, "command": None,
                    "command_reason": None, "tasks": []}

        def clarify(_config, _context, **kwargs):
            kwargs["on_token"]("Partial")
            side_started.set()
            self.assertTrue(side_release.wait(3))
            return {"content": "Final answer.", "_loa_usage": {}}

        with (
            patch.object(loa_web, "get_assistant_reply", side_effect=reply),
            patch.object(loa_web, "get_steering_reply", side_effect=clarify),
        ):
            chat_id = self.request("/api/chat", {"message": "Start"})[1]["chat_id"]
            self.assertTrue(started.wait(2))
            self.request("/api/chat", {"chat_id": chat_id, "message": "Why?", "mode": "steer"})
            self.assertTrue(side_started.wait(2))
            self.release.set()
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                snapshot = self.request(f"/api/sessions/{chat_id}")[1]
                if snapshot["status"] == "Finishing steering...":
                    break
                time.sleep(0.01)
            self.assertTrue(snapshot["running"])
            self.assertEqual(snapshot["transcript"][-1]["content"], "Steer: Partial")
            side_release.set()
            finished = self.wait_finished(chat_id)
        self.assertFalse(finished["running"])
        self.assertEqual(finished["transcript"][-1]["content"], "Steer: Final answer.")
        self.assertEqual(self.chats[chat_id]["messages"][-1]["content"], "Steer: Final answer.")

    def test_multiple_steering_turns_can_finish_during_one_blocked_tool(self):
        started = threading.Event()

        def reply(_config, messages, **kwargs):
            history = deepcopy(messages)
            started.set()
            self.assertTrue(self.release.wait(3))
            kwargs["on_step_boundary"](history, "before_llm")
            return {"history": history, "text": "", "sources": [], "action": None,
                    "command": None, "command_reason": None, "tasks": []}

        with (
            patch.object(loa_web, "get_assistant_reply", side_effect=reply),
            patch.object(loa_web, "get_steering_reply",
                         side_effect=[{"content": "One"}, {"content": "Two"}]),
        ):
            chat_id = self.request("/api/chat", {"message": "Start"})[1]["chat_id"]
            self.assertTrue(started.wait(2))
            for question in ("First?", "Second?"):
                status, _ = self.request("/api/chat", {
                    "chat_id": chat_id, "message": question, "mode": "steer",
                })
                self.assertEqual(status, 200)
                self.assertTrue(self.state.chat_operations[chat_id]["steering_turns"][-1]["done"].wait(2))
            snapshot = self.request(f"/api/sessions/{chat_id}")[1]
            self.assertEqual([m["content"] for m in snapshot["transcript"]][-4:], [
                "First?", "Steer: One", "Second?", "Steer: Two",
            ])
            self.release.set()
            finished = self.wait_finished(chat_id)
        self.assertEqual([m["content"] for m in finished["transcript"]][-4:], [
            "First?", "Steer: One", "Second?", "Steer: Two",
        ])

    def test_steering_error_is_visible_without_stopping_the_task(self):
        started = threading.Event()

        def reply(_config, messages, **kwargs):
            started.set()
            self.assertTrue(self.release.wait(3))
            history = deepcopy(messages)
            kwargs["on_step_boundary"](history, "before_llm")
            return {"history": history, "text": "", "sources": [], "action": None,
                    "command": None, "command_reason": None, "tasks": []}

        with (
            patch.object(loa_web, "get_assistant_reply", side_effect=reply),
            patch.object(loa_web, "get_steering_reply", side_effect=RuntimeError("Model unavailable")),
            self.assertLogs("loa_web", level="ERROR"),
        ):
            chat_id = self.request("/api/chat", {"message": "Start"})[1]["chat_id"]
            self.assertTrue(started.wait(2))
            self.request("/api/chat", {"chat_id": chat_id, "message": "Why?", "mode": "steer"})
            self.assertTrue(self.state.chat_operations[chat_id]["steering_turns"][-1]["done"].wait(2))
            snapshot = self.request(f"/api/sessions/{chat_id}")[1]
            self.assertTrue(snapshot["running"])
            self.assertIn("Model unavailable", snapshot["transcript"][-1]["content"])
            self.release.set()
            finished = self.wait_finished(chat_id)
        self.assertIn("Model unavailable", finished["transcript"][-1]["content"])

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

    def test_thinking_streams_then_is_saved_and_reopened(self):
        thinking_sent = threading.Event()
        continue_response = threading.Event()
        answer_sent = threading.Event()

        def reply(_config, messages, **kwargs):
            kwargs["on_thinking"]("Considering")
            thinking_sent.set()
            self.assertTrue(continue_response.wait(3))
            kwargs["on_token"]("Answer")
            answer_sent.set()
            self.assertTrue(self.release.wait(3))
            history = deepcopy(messages) + [{
                "role": "assistant", "content": "Answer", "ui": {"thinking": "Considering"},
            }]
            return {"history": history, "text": "Answer", "sources": [], "action": None,
                    "command": None, "command_reason": None, "tasks": []}

        with patch.object(loa_web, "get_assistant_reply", side_effect=reply):
            chat_id = self.request("/api/chat", {"message": "hello"})[1]["chat_id"]
            self.assertTrue(thinking_sent.wait(2))
            thought = self.request(f"/api/sessions/{chat_id}")[1]["transcript"][-1]
            self.assertEqual(thought["ui"], {"thinking": "Considering", "thinking_active": True})
            continue_response.set()
            self.assertTrue(answer_sent.wait(2))
            thought = self.request(f"/api/sessions/{chat_id}")[1]["transcript"][-1]
            self.assertFalse(thought["ui"]["thinking_active"])
            self.release.set()
            finished = self.wait_finished(chat_id)
            self.assertEqual(finished["transcript"][-1]["ui"]["thinking"], "Considering")
            self.assertEqual(self.chats[chat_id]["messages"][-1]["ui"]["thinking"], "Considering")

    def test_streaming_tool_text_remains_visible_during_followup(self):
        ready = threading.Event()

        def reply(_config, messages, **kwargs):
            kwargs["on_token"]("Checking.")
            history = deepcopy(messages) + [{
                "role": "assistant", "content": "Checking.",
                "tool_calls": [{"function": {"name": "web_search", "arguments": {}}}],
                "ui": {"usage": {"prompt_tokens": 10, "completion_tokens": 2}},
            }, {
                "role": "tool", "content": "Found.",
                "ui": {"type": "tool", "summary": "Searched"},
            }]
            kwargs["on_history"](history)
            kwargs["on_token"]("Result")
            ready.set()
            self.assertTrue(self.release.wait(3))
            history.append({"role": "assistant", "content": "Result"})
            return {
                "history": history, "text": "Result", "sources": [], "action": None,
                "command": None, "command_reason": None, "tasks": [],
            }

        with patch.object(loa_web, "get_assistant_reply", side_effect=reply):
            chat_id = self.request("/api/chat", {"message": "hello"})[1]["chat_id"]
            self.assertTrue(ready.wait(2))
            snapshot = self.request(f"/api/sessions/{chat_id}")[1]
            self.assertEqual([m["content"] for m in snapshot["transcript"]],
                             ["hello", "Checking.", "Found.", "Result"])
            self.assertEqual(snapshot["usage"]["prompt_tokens"], 10)
            self.release.set()
            finished = self.wait_finished(chat_id)
            self.assertEqual(finished["transcript"][1]["content"], "Checking.")

    def test_allow_all_is_global_and_requires_a_boolean(self):
        self.assertFalse(self.request("/api/bootstrap")[1]["allow_all"])
        self.assertEqual(self.request("/api/allow-all", {"allow_all": "true"})[0], 400)
        self.assertEqual(self.request("/api/allow-all", {"allow_all": True})[0], 200)
        self.assertTrue(self.request("/api/bootstrap")[1]["allow_all"])
        self.assertTrue(self.request("/api/bootstrap", tab="another-tab")[1]["allow_all"])
        self.assertTrue(self.request("/api/bootstrap", session="second")[1]["allow_all"])
        self.assertTrue(self.request("/api/allow-all", session="second", tab="another-tab")[1]["allow_all"])
        self.assertTrue(self.state.allow_all)
        self.assertFalse(loa_web.WebChatState(loa_web.default_config()).allow_all)
        self.assertEqual(self.request("/api/allow-all", {"allow_all": False},
                                      session="second", tab="another-tab")[0], 200)
        self.assertFalse(self.request("/api/bootstrap")[1]["allow_all"])
        self.assertFalse(self.request("/api/bootstrap", session="second")[1]["allow_all"])

    def test_reasoning_effort_is_server_session_state_and_requires_a_supported_value(self):
        self.assertEqual(self.request("/api/reasoning-effort")[1]["reasoning_effort"], "default")
        self.assertEqual(self.request("/api/reasoning-effort", {"reasoning_effort": "invalid"})[0], 400)
        status, result = self.request(
            "/api/reasoning-effort", {"reasoning_effort": "high"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["reasoning_effort"], "high")
        self.assertEqual(
            self.request("/api/reasoning-effort", tab="another-tab")[1]["reasoning_effort"],
            "high",
        )
        self.assertEqual(
            self.request("/api/bootstrap", tab="another-tab")[1]["reasoning_effort"],
            "high",
        )
        self.assertEqual(self.state.config["reasoning_effort"], "default")
        self.assertEqual(self.state.reasoning_effort, "high")

    def test_config_exposes_active_reasoning_without_changing_saved_default(self):
        self.state.reasoning_effort = "low"
        with (
            patch.object(loa_web, "list_user_skills", return_value=[]),
            patch.object(loa_web, "load_about_me", return_value={}),
            patch.object(loa_web, "list_brain_entries", return_value=[]),
            patch.object(loa_web, "list_cron_jobs", return_value=[]),
        ):
            status, config = self.request("/api/config")
        self.assertEqual(status, 200)
        self.assertEqual(config["reasoning_effort"], "low")
        self.assertEqual(config["default_reasoning_effort"], "default")

    def test_open_chat_response_contains_persistent_usage(self):
        from loa_usage import record_usage

        chat = loa_storage.new_chat_session()
        chat["messages"] = [{"role": "user", "content": "Count usage"}]
        self.chats[chat["id"]] = deepcopy(chat)
        model = self.state.config["model"]
        record_usage(model, chat["id"], {"prompt_tokens": 50, "completion_tokens": 10}, {
            model: {"context_limit": 100}
        })
        status, response = self.request("/api/chats", {"action": "open", "chat_id": chat["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(response["telemetry"]["chat"]["total_tokens"], 60)
        self.assertEqual(response["telemetry"]["chat"]["context_fill_percentage"], 50)

    def test_allow_all_runs_actions_without_a_browser_and_can_be_switched_off(self):
        started = threading.Event()
        action = {"type": "shell_command", "tool_name": "propose_shell_command",
                  "command": "echo ok", "reason": "test"}
        calls = 0
        cancellations = []

        def reply(_config, messages, **_kwargs):
            nonlocal calls
            calls += 1
            cancellations.append(_kwargs["cancellation"])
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
            self.assertEqual(len({id(item) for item in cancellations}), 3)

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

    def test_allow_all_persists_on_server_state_and_resets_on_restart(self):
        status, result = self.request("/api/allow-all", {"allow_all": True})
        self.assertEqual(status, 200)
        self.assertTrue(result["allow_all"])
        self.assertTrue(self.state.allow_all)
        self.assertFalse(loa_web.WebChatState(loa_web.default_config()).allow_all)

    def test_allow_all_can_be_disabled_globally_without_unlocking_a_hidden_chat(self):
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

    def test_opening_saved_pending_action_uses_global_allow_all(self):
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
            on_thinking,
            on_history,
            on_step_boundary,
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
        first["messages"] = [{"role": "user", "content": "First conversation"}]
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
    def test_cron_executor_bounds_runtime_wait(self):
        server = Mock(server_address=("127.0.0.1", 8765))
        with patch.object(loa_web, "has_web_password", return_value=True), \
             patch.object(loa_web, "WebChatState") as state_class, \
             patch.object(loa_web, "LoaHTTPServer", return_value=server), \
             patch.object(loa_web.cron_scheduler, "start") as start, \
             patch.object(loa_web.cron_scheduler, "stop"), \
             patch.object(loa_web, "run_scheduled_prompt") as run:
            loa_web.run_web_server(None, host="127.0.0.1")
            state_class.return_value.wait_for_runtime.side_effect = loa_web.WebBusyError("starting")
            with self.assertRaises(loa_web.WebBusyError):
                start.call_args.args[0]({"payload": "test"})
            state_class.return_value.wait_for_runtime.assert_called_once_with(timeout=30.0)
            run.assert_not_called()

    def test_shutdown_cancels_all_active_agents_and_steering(self):
        state = loa_web.WebChatState(None)
        cancellations = [loa_web.AgentCancellation() for _ in range(3)]
        state.chat_operations = {
            "first": {"running": True, "cancellation": cancellations[0], "steering_turns": [
                {"cancellation": cancellations[2], "done": threading.Event()},
            ]},
            "second": {"running": True, "cancellation": cancellations[1]},
        }
        with patch.object(loa_web.mcp_manager, "close") as close:
            state.stop_runtime()
        self.assertTrue(all(c.event.is_set() for c in cancellations))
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

    def test_subagent_approval_does_not_hold_global_request_lock(self):
        state = loa_web.WebChatState(None)
        state._runtime_ready.set()
        server = loa_web.LoaHTTPServer(
            ("127.0.0.1", 0), loa_web.LoaRequestHandler, state
        )
        server_thread = threading.Thread(target=server.serve_forever)
        server_thread.start()
        started = threading.Event()
        release = threading.Event()

        def approve(*_args, **_kwargs):
            started.set()
            if not release.wait(2):
                raise RuntimeError("Test did not release subagent approval.")
            return {"id": "subagent-test", "status": "running"}

        def run_approval():
            connection = http.client.HTTPConnection(
                "127.0.0.1", server.server_address[1], timeout=3
            )
            try:
                connection.request(
                    "POST",
                    "/api/subagents",
                    json.dumps({
                        "subagent_id": "subagent-test",
                        "operation": "approve",
                    }),
                    {"Content-Type": "application/json"},
                )
                response = connection.getresponse()
                return response.status, response.read()
            finally:
                connection.close()

        with (
            patch.object(loa_web.LoaRequestHandler, "_authorized", return_value=True),
            patch("loa_agent.resolve_subagent_approval", side_effect=approve),
            concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor,
        ):
            try:
                pending = executor.submit(run_approval)
                self.assertTrue(started.wait(1))
                connection = http.client.HTTPConnection(
                    "127.0.0.1", server.server_address[1], timeout=2
                )
                try:
                    connection.request("GET", "/api/history")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    response.read()
                finally:
                    connection.close()
                release.set()
                status, body = pending.result(timeout=2)
                self.assertEqual(status, 200)
                self.assertIn(b"subagent-test", body)
            finally:
                release.set()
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

    def test_skill_edit_ignores_removed_command_only_parameter(self):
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
                self.assertEqual(path.read_text(), "Instructions\n")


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
        del config["models"]
        del config["fast_model"]
        del config["brain_model"]
        del config["reasoning_effort"]
        del config["fast_reasoning_effort"]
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
                self.assertEqual(loaded["models"], ["custom-model"])
                self.assertEqual(loaded["fast_model"], "")
                self.assertEqual(loaded["brain_model"], "")
                self.assertEqual(loaded["reasoning_effort"], "default")
                self.assertEqual(loaded["fast_reasoning_effort"], "off")
                self.assertEqual(saved, loaded)
                config["name"] = "Changed again"
                config["prompt"] = "Changed again"
                loa_storage.save_config(config)
                saved = json.loads(path.read_text())
                self.assertEqual(saved["name"], loa_web.DEFAULT_NAME)
                self.assertEqual(saved["prompt"], loa_web.DEFAULT_PROMPT)

    def test_brain_recall_model_must_be_empty_or_saved(self):
        config = loa_web.default_config()
        config["brain_model"] = "not-saved"
        with self.assertRaisesRegex(ValueError, "Brain recall model"):
            loa_storage.save_config(config)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps(config))
            with (
                patch.object(loa_storage, "config_file_path", return_value=path),
                patch.object(loa_storage, "ensure_skills_directory"),
            ):
                self.assertEqual(loa_storage.load_config()["brain_model"], "")

        state = loa_web.WebChatState(loa_web.default_config())
        payload = deepcopy(state.config)
        payload["brain_model"] = "not-saved"
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)
        handler._send_json = Mock()
        with patch.object(loa_web, "save_config") as save:
            with self.assertRaisesRegex(ValueError, "Brain recall model"):
                handler._save_settings(payload)
        save.assert_not_called()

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
        payload["model"] = "test-model"
        payload["models"] = ["test-model", "another-model"]
        payload["fast_model"] = "another-model"
        payload["brain_model"] = "another-model"
        payload["reasoning_effort"] = "high"
        payload["fast_reasoning_effort"] = "medium"
        payload["menu_icons"] = True
        payload["fenced_code_commands"] = True
        payload["mcp_lazy_loading"] = False
        payload["mcp_include_descriptions"] = True
        payload["model_usage"] = {
            "test-model": {
                "context_limit": 32000,
                "context_compaction_threshold": 7500,
                "temperature": 1.4,
                "usd_per_million": {"prompt": 1, "cached_prompt": 0.5, "completion": 2},
            }
        }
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
                self.assertTrue(loa_storage.load_config()["fenced_code_commands"])
                self.assertTrue(
                    handler._send_json.call_args.args[0]["fenced_code_commands"]
                )
                self.assertEqual(loa_storage.load_config()["model_usage"], payload["model_usage"])
                self.assertEqual(loa_storage.load_config()["models"], payload["models"])
                self.assertEqual(loa_storage.load_config()["fast_model"], "another-model")
                self.assertEqual(loa_storage.load_config()["brain_model"], "another-model")
                self.assertEqual(loa_storage.load_config()["reasoning_effort"], "high")
                self.assertEqual(loa_storage.load_config()["fast_reasoning_effort"], "medium")
                self.assertEqual(loa_storage.load_config()["model_usage"]["test-model"]["temperature"], 1.4)
                self.assertEqual(
                    loa_storage.load_config()["model_usage"]["test-model"]["context_compaction_threshold"],
                    7500,
                )
                self.assertNotIn(
                    "context_compaction_threshold_tokens", loa_storage.load_config()
                )
                self.assertFalse(loa_storage.load_config()["mcp_lazy_loading"])
                self.assertTrue(loa_storage.load_config()["mcp_include_descriptions"])
            saved = json.loads(path.read_text())
        self.assertEqual(saved["name"], loa_web.DEFAULT_NAME)
        self.assertEqual(saved["prompt"], loa_web.DEFAULT_PROMPT)
        self.assertEqual(saved["image_gen"]["model"], "test-image-model")
        self.assertTrue(saved["menu_icons"])
        self.assertTrue(saved["fenced_code_commands"])
        self.assertNotIn("context_compaction_threshold_tokens", saved)
        self.assertEqual(
            saved["model_usage"]["test-model"]["context_compaction_threshold"], 7500
        )
        self.assertFalse(saved["mcp_lazy_loading"])
        self.assertTrue(saved["mcp_include_descriptions"])
        self.assertEqual(saved["models"], ["test-model", "another-model"])
        self.assertEqual(saved["fast_model"], "another-model")
        self.assertEqual(saved["brain_model"], "another-model")
        self.assertEqual(saved["reasoning_effort"], "high")
        self.assertEqual(saved["fast_reasoning_effort"], "medium")
        self.assertEqual(state.reasoning_effort, "high")
        self.assertNotIn("temperature", saved)

    def test_settings_reject_unsupported_reasoning_effort_values(self):
        state = loa_web.WebChatState(loa_web.default_config())
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)
        handler._send_json = Mock()
        for field in ("reasoning_effort", "fast_reasoning_effort"):
            payload = deepcopy(state.config)
            payload[field] = "extreme"
            with self.subTest(field=field), patch.object(loa_web, "save_config") as save:
                with self.assertRaisesRegex(ValueError, "Reasoning effort"):
                    handler._save_settings(payload)
                save.assert_not_called()

    def test_per_model_temperature_defaults_round_trips_and_rejects_invalid_values(self):
        state = loa_web.WebChatState(loa_web.default_config())
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)
        invalid_values = (True, float("nan"), float("inf"), float("-inf"), -0.1, 2.1, "1.0")
        for value in (0.0, 0.7, 2.0):
            with self.subTest(valid_temperature=value), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "config.json"
                config = deepcopy(state.config)
                config["model_usage"] = {config["model"]: {"temperature": value}}
                with (
                    patch.object(loa_storage, "config_file_path", return_value=path),
                    patch.object(loa_storage, "ensure_skills_directory"),
                ):
                    loa_storage.save_config(config)
                    self.assertEqual(
                        loa_storage.load_config()["model_usage"][config["model"]]["temperature"],
                        value,
                    )

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            config = deepcopy(state.config)
            config["model_usage"] = {
                config["model"]: {"temperature": None},
                "other-model": {"temperature": 0.3},
            }
            with patch.object(loa_storage, "config_file_path", return_value=path):
                loa_storage.save_config(config)
                self.assertIsNone(json.loads(path.read_text())["model_usage"][config["model"]]["temperature"])
                self.assertEqual(json.loads(path.read_text())["model_usage"]["other-model"]["temperature"], 0.3)
                for value in invalid_values:
                    invalid = deepcopy(config)
                    invalid["model_usage"][config["model"]]["temperature"] = value
                    with self.subTest(invalid_temperature=value), self.assertRaisesRegex(
                        ValueError, "Temperature"
                    ):
                        loa_storage.save_config(invalid)
                    with self.assertRaisesRegex(ValueError, "Temperature"):
                        handler._save_settings({
                            "model": state.config["model"],
                            "model_usage": {state.config["model"]: {"temperature": value}},
                        })

    def test_legacy_global_temperature_migrates_to_default_model(self):
        config = loa_web.default_config()
        config["model_usage"] = {
            config["model"]: {"context_limit": 32000, "temperature": 0.4}
        }
        config["temperature"] = 1.2
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps(config))
            with (
                patch.object(loa_storage, "config_file_path", return_value=path),
                patch.object(loa_storage, "ensure_skills_directory"),
            ):
                loaded = loa_storage.load_config()
            self.assertEqual(loaded["model_usage"][config["model"]]["temperature"], 0.4)
            self.assertEqual(loaded["model_usage"][config["model"]]["context_limit"], 32000)
            self.assertNotIn("temperature", json.loads(path.read_text()))

        config["model_usage"] = {}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps(config))
            with (
                patch.object(loa_storage, "config_file_path", return_value=path),
                patch.object(loa_storage, "ensure_skills_directory"),
            ):
                loaded = loa_storage.load_config()
            self.assertEqual(loaded["model_usage"][config["model"]]["temperature"], 1.2)

    def test_legacy_global_compaction_threshold_migrates_to_saved_models(self):
        config = loa_web.default_config()
        config["models"] = [config["model"], "another-model"]
        config["model_usage"] = {"another-model": {"context_limit": 8192}}
        config["context_compaction_threshold_tokens"] = 7000
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps(config))
            with (
                patch.object(loa_storage, "config_file_path", return_value=path),
                patch.object(loa_storage, "ensure_skills_directory"),
            ):
                loaded = loa_storage.load_config()
            saved = json.loads(path.read_text())
        self.assertNotIn("context_compaction_threshold_tokens", loaded)
        self.assertNotIn("context_compaction_threshold_tokens", saved)
        self.assertEqual(
            loaded["model_usage"][config["model"]]["context_compaction_threshold"], 7000
        )
        self.assertEqual(
            loaded["model_usage"]["another-model"]["context_compaction_threshold"], 7000
        )
        self.assertEqual(
            loaded["model_usage"]["another-model"]["context_limit"], 8192
        )

    def test_per_model_compaction_threshold_validation(self):
        for value in (0, 1, 90000):
            with self.subTest(threshold=value):
                config = loa_web.default_config()
                config["model_usage"] = {
                    config["model"]: {"context_compaction_threshold": value}
                }
                loa_usage.validate_model_usage(config["model_usage"])
        for value in (-1, True, 1.5, "12"):
            with self.subTest(threshold=value):
                config = loa_web.default_config()
                config["model_usage"] = {
                    config["model"]: {"context_compaction_threshold": value}
                }
                with self.assertRaisesRegex(ValueError, "Compaction threshold|compaction threshold"):
                    loa_usage.validate_model_usage(config["model_usage"])

    def test_mcp_include_descriptions_requires_a_boolean(self):
        config = loa_web.default_config()
        self.assertFalse(config["mcp_include_descriptions"])
        for value in (None, 0, 1, "true", [], {}):
            invalid = deepcopy(config)
            invalid["mcp_include_descriptions"] = value
            with self.subTest(value=value), self.assertRaisesRegex(
                ValueError, "MCP include descriptions must be a boolean"
            ):
                loa_storage.save_config(invalid)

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

    def test_max_autopilot_turns_round_trips_and_rejects_invalid_values(self):
        state = loa_web.WebChatState(loa_web.default_config())
        handler = object.__new__(loa_web.LoaRequestHandler)
        handler.server = SimpleNamespace(state=state)
        handler._send_json = Mock()
        self.assertEqual(state.config["max_autopilot_turns"], 100)
        for value in (0, -5, 1001, True, 12.5, "50", None):
            payload = deepcopy(state.config)
            payload.pop("name")
            payload.pop("prompt")
            payload["max_autopilot_turns"] = value
            with self.subTest(value=value), patch.object(loa_web, "save_config") as save:
                with self.assertRaisesRegex(ValueError, "Max Autopilot turns"):
                    handler._save_settings(payload)
                save.assert_not_called()
        payload = deepcopy(state.config)
        payload.pop("name")
        payload.pop("prompt")
        payload["max_autopilot_turns"] = 250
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
                self.assertEqual(loa_storage.load_config()["max_autopilot_turns"], 250)
                self.assertEqual(
                    handler._send_json.call_args.args[0]["max_autopilot_turns"], 250
                )
        self.assertEqual(state.config["max_autopilot_turns"], 250)


class AutopilotWebTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        config_path = patch.object(
            loa_storage,
            "config_file_path",
            return_value=Path(directory.name) / "config.json",
        )
        config_path.start()
        self.addCleanup(config_path.stop)
        self.state = loa_web.WebChatState(loa_web.default_config())

    def test_worker_receives_autopilot_mode_and_completion_callback(self):
        session = loa_storage.new_chat_session()
        session["operating_mode"] = "autopilot"
        self.state.session = session
        self.state.messages = [{"role": "user", "content": "Analyze"}]
        worker_state = loa_web.WebChatState(
            self.state.config,
            operating_mode=session["operating_mode"],
        )
        worker_state.session = session
        worker_state.messages = [{"role": "user", "content": "Analyze"}]
        worker = object.__new__(loa_web.LoaRequestHandler)
        worker.server = SimpleNamespace(state=worker_state)
        worker._send_json = Mock()
        worker._record_loop_break = Mock()
        reply = {
            "history": [{"role": "assistant", "content": "Done"}],
            "text": "Done", "sources": [], "tasks": [], "action": None,
            "command": None, "command_reason": None,
        }
        with patch.object(loa_web, "get_assistant_reply", return_value=reply) as request:
            worker._run_message(loa_web.AgentCancellation())

        kwargs = request.call_args.kwargs
        self.assertTrue(kwargs["autopilot"])
        self.assertEqual(kwargs["on_autopilot_done"], worker._autopilot_finished)

    def test_interactive_worker_does_not_enable_autopilot(self):
        worker_state = loa_web.WebChatState(self.state.config)
        worker_state.session = loa_storage.new_chat_session()
        worker_state.messages = [{"role": "user", "content": "Hello"}]
        worker = object.__new__(loa_web.LoaRequestHandler)
        worker.server = SimpleNamespace(state=worker_state)
        worker._send_json = Mock()
        reply = {
            "history": [], "text": "Done", "sources": [], "tasks": [], "action": None,
            "command": None, "command_reason": None,
        }
        with patch.object(loa_web, "get_assistant_reply", return_value=reply) as request:
            worker._run_message(loa_web.AgentCancellation())
        self.assertNotIn("autopilot", request.call_args.kwargs)
        self.assertNotIn("on_autopilot_done", request.call_args.kwargs)

    def test_finished_autopilot_run_sends_a_notification(self):
        session = loa_agent.AutopilotSession("Goal", 100)
        session.done = True
        session.started_monotonic -= 61
        worker = object.__new__(loa_web.LoaRequestHandler)
        worker.server = SimpleNamespace(state=self.state)
        with (
            patch.object(loa_web, "_save_active_chat"),
            patch.object(loa_web, "send_autopilot_notification") as notify,
        ):
            worker._autopilot_finished(session)
        notify.assert_called_once_with(session)
        self.assertEqual(self.state.operation_status, "Autopilot finished.")

    def test_autopilot_system_prompt_includes_the_autonomous_rules(self):
        prompt = loa_web.build_system_prompt(autopilot=True)
        self.assertIn("fully autonomous Autopilot mode", prompt)
        self.assertNotIn(
            "fully autonomous Autopilot mode",
            loa_web.build_system_prompt(),
        )
