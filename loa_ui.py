"""Textual setup, chat, settings, and command-confirmation screens."""

from __future__ import annotations

import json
import re
import subprocess
from copy import deepcopy
from datetime import datetime, timezone
from functools import partial
from pathlib import Path

import httpx
import ollama
from ddgs.exceptions import DDGSException
from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, Vertical
from textual.events import Resize
from textual.theme import Theme
from textual.screen import ModalScreen, Screen
from textual.widgets import (
    Button,
    Checkbox,
    Collapsible,
    Header,
    Input,
    Label,
    ListItem,
    ListView,
    Static,
    TextArea,
    Select,
    TabbedContent,
    TabPane,
)
from textual.containers import VerticalScroll

from loa_agent import (
    AgentCancelled,
    AgentCancellation,
    AssistantReply,
    BREAK_LOOP_MESSAGE,
    CANCELED_ACTION_RESPONSE,
    ChatMessage,
    action_task,
    action_details,
    check_image_generation_readiness,
    configure_runtime_tools,
    execute_approved_action,
    format_ollama_error,
    get_assistant_reply,
    restore_pending_action,
    sanitize_tool_content,
    tool_output_security_metadata,
    wrap_untrusted_tool_output,
)
from loa_config import (
    AssistantConfig,
    DEFAULT_CONTEXT_COMPACTION_THRESHOLD_TOKENS,
    DEFAULT_COREML_SD_MODEL,
    DEFAULT_NAME,
    DEFAULT_OLLAMA_HOST,
    DEFAULT_PROMPT,
    build_system_prompt,
    default_config,
)
from loa_storage import (
    ChatSession,
    assign_chat_project,
    delete_chat_session,
    list_chat_sessions,
    load_chat_session,
    new_chat_session,
    rename_chat_session,
    save_chat_session,
    save_config,
    has_hidden_chat_pin,
    set_hidden_chat_pin,
    verify_hidden_chat_pin,
)
from loa_projects import (
    create_project,
    delete_project,
    get_active_project,
    list_projects,
    set_active_project,
    update_project,
)
from loa_brain import (
    add_brain_entry,
    delete_brain_entry,
    get_brain_entry,
    list_brain_links,
    list_brain_entries,
    load_about_me,
    save_about_me,
)
from loa_cron import (
    create_cron_job,
    cron_scheduler,
    delete_cron_job,
    get_cron_job_history,
    list_cron_jobs,
    toggle_cron_job,
    update_cron_job,
)
from loa_agent import run_scheduled_prompt
from loa_shell import inspect_shell_session, shell_sessions
from loa_mcp import mcp_manager
from loa_skills import (
    activate_skill_command,
    clear_command_only_skill_context,
    create_markdown_skill,
    delete_user_skill,
    list_user_skills,
    read_user_skill,
    reload_skill_modules,
    resolve_skill_command,
    save_user_skill,
)


LOA_THEME = Theme(
    name="loa",
    primary="#86B7FF",
    secondary="#A99BE8",
    accent="#86B7FF",
    foreground="#E2E5E8",
    background="#17191C",
    surface="#202327",
    panel="#30343A",
    boost="#3A3F46",
    success="#AAB4AE",
    warning="#C5B99A",
    error="#C49A9A",
    dark=True,
)


def _resize_menu(
    screen: Screen,
    menu_id: str,
    labels: dict[str, tuple[str, str]],
    compact: bool,
    icon_only: set[str] | None = None,
) -> None:
    menu = screen.query_one(f"#{menu_id}")
    menu.set_class(compact, "compact-menu")
    icon_only = icon_only or set()
    for button_id, (label, icon) in labels.items():
        button = screen.query_one(f"#{button_id}", Button)
        button.label = Text(icon if compact or button_id in icon_only else label)
        button.tooltip = label[len(icon) + 1:] if label.startswith(f"{icon} ") else label


def _cron_trigger_label(job: dict[str, object]) -> str:
    trigger_type = str(job.get("trigger_type", "schedule"))
    config = job.get("trigger_config")
    config = config if isinstance(config, dict) else {}
    if trigger_type == "folder_new_file":
        return f"Folder: New File ({config.get('path', '~/Downloads')}, {config.get('pattern', '*')})"
    if trigger_type == "folder_change":
        operations = config.get("operations")
        if not isinstance(operations, list) or not operations or any(
            not isinstance(operation, str) for operation in operations
        ):
            operations = ["create", "modify", "delete", "rename"]
        return (
            f"Folder Changes ({config.get('path', '~/Downloads')}, "
            f"{config.get('pattern', '*')}; operations: {', '.join(operations)})"
        )
    if trigger_type == "device_connected":
        return f"Device Connected ({config.get('match', 'iPhone')})"
    if trigger_type == "webhook":
        return f"Webhook ({config.get('event_name', 'custom_event')})"
    return f"Schedule (Cron): {job.get('schedule', '')}"


_CRON_TRIGGER_CONFIGS = {
    "schedule": (
        "Cron expression or @every 15m",
        "Schedule uses a five-field cron expression or interval.",
    ),
    "folder_change": (
        '{"path":"~/Downloads","pattern":"*","operations":["create","modify","delete","rename"]}',
        "Folder Changes configuration JSON; operations: create, modify, delete, rename.",
    ),
    "device_connected": (
        '{"match":"iPhone"}',
        "Device Connected configuration JSON.",
    ),
    "webhook": (
        '{"event_name":"custom_event"}',
        "Webhook configuration JSON.",
    ),
}


class SettingsScreen(Screen):
    """Initial setup and editable assistant settings."""

    def __init__(self, config: AssistantConfig, initial_setup: bool = False) -> None:
        super().__init__()
        self.config = config
        self.initial_setup = initial_setup
        mcp_manager.ensure_configured(config.get("mcp_servers", []))
        self.mcp_toggle_ids: dict[str, str] = {}
        self.skill_toggle_ids: dict[str, str] = {}
        self.editing_skill_name: str | None = None
        self.brain_entries: list[dict[str, object]] = []
        self.brain_source_chat_id: str | None = None
        self.brain_project_id: str | None = None
        self.projects: list[dict[str, object]] = []
        self.cron_jobs: list[dict[str, object]] = []
        self.shell_sessions: list[dict[str, object]] = []
        self.editing_cron_job_id: str | None = None
        self._programmatic_cron_trigger_type: str | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        skills = list_user_skills(self.config.get("skill_states", {}))
        mcp_servers = self.config.get("mcp_servers", [])
        profile = load_about_me()
        chat_screen = self._current_chat_screen()
        self.brain_source_chat_id = chat_screen.session["id"] if chat_screen else None
        self.brain_project_id = (
            chat_screen.session.get("project_id")
            if chat_screen
            else (get_active_project() or {}).get("id")
        )
        self.brain_entries = list_brain_entries(project_id=self.brain_project_id)
        self.projects = list_projects()
        active_project = get_active_project()
        self.cron_jobs = list_cron_jobs()
        self.mcp_toggle_ids = {
            str(server["name"]): f"mcp-toggle-{index}"
            for index, server in enumerate(mcp_servers)
            if isinstance(server, dict) and isinstance(server.get("name"), str)
        }
        self.skill_toggle_ids = {
            str(skill["name"]): f"skill-toggle-{index}"
            for index, skill in enumerate(skills)
        }
        skill_summary = ", ".join(
            f"{skill['name']} ({skill['command']}, {'on' if skill['enabled'] else 'off'})"
            f"{' (command-only)' if skill.get('command_only') else ''}"
            for skill in skills
        ) or "No user skills installed."
        with VerticalScroll(id="settings-scroll"):
            with Container(id="form-container"):
                with Vertical(id="settings-layout"):
                    yield Label(
                        "Assistant setup" if self.initial_setup else "Assistant settings",
                        classes="title",
                    )
                    with TabbedContent(id="settings-tabs"):
                        with TabPane("General", id="general-settings"):
                            with VerticalScroll(classes="settings-tab-scroll"):
                                yield Label("Assistant: LOA")
                                yield Label("Ollama model:")
                                yield Input(value=self.config["model"], id="model_id")
                                yield Label("Ollama Host URL:")
                                yield Input(
                                    value=self.config.get("ollama_host") or DEFAULT_OLLAMA_HOST,
                                    placeholder=DEFAULT_OLLAMA_HOST,
                                    id="ollama_host",
                                )
                                yield Button("Reset Host", id="reset_host")
                                yield Checkbox(
                                    "Always use menu icons (labels appear on hover)",
                                    value=self.config.get("menu_icons", False),
                                    id="menu_icons",
                                )
                        with TabPane("About Me", id="about-me-settings"):
                            with VerticalScroll(classes="settings-tab-scroll"):
                                yield Label("Saved locally and included in LOA's context.")
                                yield Label("Name:")
                                yield Input(value=profile.get("name", ""), id="profile_name")
                                yield Label("Preferences:")
                                yield TextArea(profile.get("preferences", ""), id="profile_preferences")
                                yield Label("Hardware and environment:")
                                yield TextArea(profile.get("hardware", ""), id="profile_hardware")
                                yield Label("Routines:")
                                yield TextArea(profile.get("routines", ""), id="profile_routines")
                                yield Label("Goals:")
                                yield TextArea(profile.get("goals", ""), id="profile_goals")
                                yield Label("Custom notes:")
                                yield TextArea(profile.get("notes", ""), id="profile_notes")
                                yield Button("Save About Me", id="save_profile")
                        with TabPane("Brain / Memory", id="brain-settings"):
                            with VerticalScroll(classes="settings-tab-scroll"):
                                yield Label(
                                    "Local weighted-token search with explainable links; "
                                    "entries stay on this device."
                                )
                                yield Input(placeholder="Search Brain entries", id="brain_search")
                                yield ListView(
                                    *([
                                        ListItem(Static(
                                            f"[{entry['category']}] {entry['content']}",
                                            markup=False,
                                        ))
                                        for entry in self.brain_entries
                                    ] or [ListItem(Static("No Brain entries yet.", markup=False))]),
                                    id="brain_entries",
                                )
                                yield Button("Inspect selected memory", id="brain_inspect")
                                yield Static("", id="brain_details")
                                yield Input(placeholder="Memory text", id="brain_content")
                                yield Input(value="fact", placeholder="Category", id="brain_category")
                                yield Horizontal(
                                    Button("Add memory", id="brain_add"),
                                    Button(Text("[X]"), id="brain_delete"),
                                    id="brain_actions",
                                )
                                yield Label("", id="brain_status")
                        with TabPane("Projects", id="project-settings"):
                            with VerticalScroll(classes="settings-tab-scroll"):
                                yield Label(
                                    "Project spaces keep related chats and local context together."
                                )
                                yield ListView(
                                    ListItem(Static(
                                        "No project (global context)",
                                        markup=False,
                                    )),
                                    *[
                                        ListItem(Static(
                                            f"{'[ACTIVE FOR NEW CHATS] ' if active_project and active_project['id'] == project['id'] else ''}"
                                            f"{project['name']} | {project['directory'] or 'No folder'}\n"
                                            f"{project['description']}",
                                            markup=False,
                                        ))
                                        for project in self.projects
                                    ],
                                    id="project_spaces",
                                )
                                yield Input(placeholder="Project name", id="project_name")
                                yield Input(
                                    placeholder="Existing project folder (optional)",
                                    id="project_directory",
                                )
                                yield TextArea("", id="project_description")
                                yield Horizontal(
                                    Button("Create project", id="project_create"),
                                    Button("Edit selected", id="project_edit"),
                                    Button("Save project details", id="project_update"),
                                    Button("Use for new chats", id="project_activate"),
                                    Button("Assign to current chat", id="project_assign"),
                                    Button("Delete project", id="project_delete"),
                                )
                                yield Label("", id="project_status")
                        with TabPane("Cronjobs", id="cron-settings"):
                            with VerticalScroll(classes="settings-tab-scroll"):
                                yield Label(
                                    "Approved jobs run automatically in the background while "
                                    "the LOA web server/service is running. Use five-field "
                                    "cron or @every 15m."
                                )
                                yield ListView(
                                    *(
                                        [
                                            ListItem(Static(
                                                f"{job['name']}"
                                                f"{' | [ONE-TIME]' if job['one_time'] else ''} | "
                                                f"{'Completed' if job['completed'] else _cron_trigger_label(job)} | "
                                                f"{'Enabled' if job['enabled'] else 'Disabled'} | "
                                                f"Action: {job['action_type']} | "
                                                f"Pre-approved: {'Yes' if job['auto_approve'] else 'No'} | "
                                                f"Cooldown: {job['cooldown_seconds']} seconds\n"
                                                f"{job['payload']}",
                                                markup=False,
                                            ))
                                            for job in self.cron_jobs
                                        ]
                                        or [ListItem(Static("No jobs configured.", markup=False))]
                                    ),
                                    id="cron_jobs",
                                )
                                yield Input(placeholder="Job name", id="cron_name")
                                yield Input(placeholder="Cron expression or @every 15m", id="cron_schedule")
                                yield Select(
                                    [
                                        ("Schedule (Cron)", "schedule"),
                                        ("Folder Changes", "folder_change"),
                                        ("Device Connected", "device_connected"),
                                        ("Webhook", "webhook"),
                                    ],
                                    value="schedule",
                                    id="cron_trigger_type",
                                )
                                yield Label(
                                    "Event configuration JSON; examples are shown when selecting a trigger.",
                                    id="cron_trigger_config_label",
                                )
                                yield Input(
                                    value="{}",
                                    placeholder='{"path":"~/Downloads","pattern":"*"}',
                                    id="cron_trigger_config",
                                )
                                yield Input(
                                    value="60",
                                    placeholder="Cooldown in seconds",
                                    id="cron_cooldown",
                                )
                                yield TextArea("", id="cron_payload")
                                yield Select(
                                    [("Prompt", "prompt"), ("Shell script (zsh)", "shell")],
                                    value="prompt",
                                    id="cron_action_type",
                                )
                                yield Checkbox(
                                    "Pre-approve actions in prompt jobs (run automatically)",
                                    value=True,
                                    id="cron_auto_approve",
                                )
                                yield Checkbox(
                                    "One-time (disable after first execution)",
                                    id="cron_one_time",
                                )
                                yield Horizontal(
                                    Button("Create job", id="cron_create"),
                                    Button("Cancel edit", id="cron_cancel_edit", disabled=True),
                                    Button("Edit selected", id="cron_edit"),
                                )
                                yield Horizontal(
                                    Button("Toggle selected", id="cron_toggle"),
                                    Button(Text("[X]"), variant="error", id="cron_delete"),
                                    Button("Run now", id="cron_run"),
                                    Button("View history", id="cron_history_button"),
                                )
                                yield Label("", id="cron_status")
                        with TabPane("Shell sessions", id="shell-session-settings"):
                            with VerticalScroll(classes="settings-tab-scroll"):
                                yield Label(
                                    "Persistent shell sessions keep their working directory, "
                                    "environment, and running processes between approved commands."
                                )
                                yield ListView(id="shell_sessions")
                                yield Horizontal(
                                    Button("Inspect selected", id="shell_sessions_inspect"),
                                    Button("Terminate selected", id="shell_sessions_terminate"),
                                    Button("Delete selected", id="shell_sessions_delete"),
                                    Button("Refresh sessions", id="shell_sessions_refresh"),
                                )
                                yield Static("", id="shell_session_details")
                        with TabPane("Skills", id="skills-settings"):
                            with VerticalScroll(classes="settings-tab-scroll"):
                                yield Label("Installed skill toggles:")
                                for skill in skills:
                                    yield Checkbox(
                                        f"{skill['name']} ({skill['kind']}) - {skill['command']}"
                                        f"{' (command-only)' if skill.get('command_only') else ''}",
                                        value=skill["enabled"] is True,
                                        id=self.skill_toggle_ids[str(skill["name"])],
                                    )
                                yield Label("Additional or uninstalled skill states (JSON):")
                                yield TextArea(
                                    json.dumps(self.config.get("skill_states", {}), ensure_ascii=False, indent=2),
                                    id="skill_states",
                                )
                                yield Label(f"Installed skills: {skill_summary}", id="skills_summary")
                                yield Label("Edit installed skill:")
                                yield Select(
                                    [(str(skill["name"]), str(skill["name"])) for skill in skills],
                                    prompt="Select a skill",
                                    id="edit_skill_select",
                                )
                                yield Button("Load skill", id="load_skill")
                                yield TextArea("", id="edit_skill_content")
                                yield Checkbox("Command only", id="edit_skill_command_only")
                                yield Button("Save skill", id="save_skill")
                                yield Button(
                                    Text("[X]"),
                                    variant="error",
                                    id="delete_skill",
                                )
                                yield Input(placeholder="New Markdown skill name", id="new_skill_name")
                                yield TextArea("", id="new_skill_content")
                                yield Checkbox("Command only", id="new_skill_command_only")
                                yield Horizontal(
                                    Button("Create Markdown skill", id="create_skill"),
                                    Button("Reload skills", id="reload_skills"),
                                )
                        with TabPane("MCP Servers", id="mcp-settings"):
                            with VerticalScroll(classes="settings-tab-scroll"):
                                yield Label("Toggle servers or edit the command, args, environment, and list.")
                                for server in mcp_servers:
                                    if (
                                        isinstance(server, dict)
                                        and isinstance(server.get("name"), str)
                                        and str(server["name"]) in self.mcp_toggle_ids
                                    ):
                                        yield Checkbox(
                                            str(server.get("name", "Unnamed server")),
                                            value=server.get("enabled") is True,
                                            id=self.mcp_toggle_ids[str(server["name"])],
                                        )
                                yield TextArea(
                                    json.dumps(self.config.get("mcp_servers", []), ensure_ascii=False, indent=2),
                                    id="mcp_servers",
                                )
                        with TabPane("Image Gen", id="image-gen-settings"):
                            with VerticalScroll(classes="settings-tab-scroll"):
                                image_gen = self.config.get("image_gen", {})
                                if not isinstance(image_gen, dict):
                                    image_gen = {}
                                yield Label(
                                    "Generate images with Apple Stable Diffusion, OpenAI, "
                                    "or Google Gemini."
                                )
                                yield Checkbox(
                                    "Enable image generation",
                                    value=image_gen.get("enabled", True) is True,
                                    id="image_gen_enabled",
                                )
                                yield Label("Provider:")
                                yield Select(
                                    [
                                        ("OpenAI (gpt-image-1)", "openai"),
                                        ("Google Gemini", "gemini"),
                                        (
                                            "Apple Stable Diffusion (local)",
                                            "local_coreml_sd",
                                        ),
                                    ],
                                    value=image_gen.get("provider", "openai"),
                                    id="image_gen_provider",
                                )
                                yield Label("Model:")
                                yield Input(
                                    value=str(image_gen.get("model", "gpt-image-1")),
                                    id="image_gen_model",
                                )
                                yield Label(
                                    "Apple Stable Diffusion uses a 1.9 GiB process-RSS "
                                    "limit and downloads about 4.3 GiB if not cached."
                                )
                                yield Label("API key (blank keeps saved key):")
                                yield Input(
                                    placeholder=(
                                        "Saved key configured"
                                        if image_gen.get("api_key")
                                        else "Optional; may use provider environment variable"
                                    ),
                                    password=True,
                                    id="image_gen_api_key",
                                )
                                yield Checkbox(
                                    "Clear saved API key",
                                    id="image_gen_clear_key",
                                )
                                yield Label("Default size (WIDTHxHEIGHT):")
                                yield Input(
                                    str(image_gen.get("size", "1024x1024")),
                                    placeholder="e.g. 1024x1024",
                                    id="image_gen_size",
                                )
                                yield Label(
                                    "Core ML allows custom dimensions up to 4096 per side; "
                                    "other providers use preset sizes."
                                )
                                yield Label("Default quality:")
                                yield Select(
                                    [("Low", "low"), ("Medium", "medium"), ("High", "high")],
                                    value=image_gen.get("quality", "high"),
                                    id="image_gen_quality",
                                )
                                yield Button(
                                    "Check connection / readiness",
                                    id="image_gen_check",
                                )
                                yield Label("", id="image_gen_status")
                    yield Label("", id="settings_error")
                    yield Horizontal(
                        Button(
                            "Save and continue" if self.initial_setup else "Save settings",
                            variant="primary",
                            id="save_settings",
                        ),
                        Button("Cancel", id="cancel_settings"),
                        classes="buttons",
                        id="settings-actions",
                    )

    def on_mount(self) -> None:
        self._resize_brain_actions()
        self.query_one("#cron_delete", Button).tooltip = "Delete selected"
        self.query_one("#delete_skill", Button).tooltip = "Delete selected skill"
        self._refresh_shell_sessions()
        self.set_interval(3, self._refresh_shell_sessions)

    def on_resize(self, event: Resize) -> None:
        self._resize_brain_actions()

    def _resize_brain_actions(self) -> None:
        _resize_menu(self, "brain_actions", {
            "brain_add": ("Add memory", "[+]"),
            "brain_delete": ("[X] Delete selected", "[X]"),
        }, self.config.get("menu_icons", False) or self.size.width < 65, {"brain_delete"})

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel_settings":
            if self.initial_setup:
                self.app.exit()
            else:
                self.app.pop_screen()
            return
        if event.button.id == "reset_host":
            self.query_one("#ollama_host", Input).value = DEFAULT_OLLAMA_HOST
            self.query_one("#settings_error", Label).update(
                "Default host restored. Save settings to keep it."
            )
            return
        if event.button.id == "create_skill":
            try:
                path = create_markdown_skill(
                    self.query_one("#new_skill_name", Input).value,
                    self.query_one("#new_skill_content", TextArea).text,
                    command_only=self.query_one("#new_skill_command_only", Checkbox).value,
                )
                reload_skill_modules()
                skill_states = dict(self.config.get("skill_states", {}))
                skill_states.setdefault(path.name, False)
                self.query_one("#skill_states", TextArea).text = json.dumps(
                    skill_states,
                    ensure_ascii=False,
                    indent=2,
                )
                skills = list_user_skills(self.config.get("skill_states", {}))
                summary = ", ".join(
                    f"{skill['name']} {skill['command']} "
                    f"({'on' if skill['enabled'] else 'off'})"
                    f"{' (command-only)' if skill.get('command_only') else ''}"
                    for skill in skills
                )
                self.query_one("#edit_skill_select", Select).set_options(
                    [(str(skill["name"]), str(skill["name"])) for skill in skills]
                )
                self.query_one("#skills_summary", Label).update(
                    f"Installed skills: {summary}"
                )
                self.query_one("#settings_error", Label).update(
                    f"Created {path.name} disabled. Reopen settings to use its toggle."
                )
            except (OSError, RuntimeError, ValueError) as error:
                self.query_one("#settings_error", Label).update(str(error))
            return
        if event.button.id == "load_skill":
            try:
                selected = self.query_one("#edit_skill_select", Select).value
                if selected is Select.BLANK:
                    raise ValueError("Select a skill to edit.")
                skill = read_user_skill(str(selected))
                self.editing_skill_name = str(skill["name"])
                self.query_one("#edit_skill_content", TextArea).text = str(skill["content"])
                toggle = self.query_one("#edit_skill_command_only", Checkbox)
                toggle.value = bool(skill["command_only"])
                toggle.disabled = skill["kind"] != "md"
                self.query_one("#settings_error", Label).update(f"Editing {skill['name']}.")
            except (OSError, RuntimeError, ValueError) as error:
                self.query_one("#settings_error", Label).update(str(error))
            return
        if event.button.id == "delete_skill":
            selected = self.query_one("#edit_skill_select", Select).value
            if selected is Select.BLANK:
                self.query_one("#settings_error", Label).update("Select a skill to delete.")
                return
            name = str(selected)
            self.app.push_screen(
                ConfirmationScreen(
                    f'Permanently delete "{name}"? Other files in its folder will be kept.'
                ),
                lambda confirmed: self._delete_skill(name) if confirmed else None,
            )
            return
        if event.button.id == "save_skill":
            try:
                if self.editing_skill_name is None:
                    raise ValueError("Load a skill before saving.")
                save_user_skill(
                    self.editing_skill_name,
                    self.query_one("#edit_skill_content", TextArea).text,
                    command_only=self.query_one("#edit_skill_command_only", Checkbox).value,
                )
                reload_skill_modules()
                configure_runtime_tools(self.config)
                skills = list_user_skills(self.config.get("skill_states", {}))
                summary = ", ".join(
                    f"{skill['name']} {skill['command']} "
                    f"({'on' if skill['enabled'] else 'off'})"
                    f"{' (command-only)' if skill.get('command_only') else ''}"
                    for skill in skills
                ) or "No user skills installed."
                self.query_one("#skills_summary", Label).update(f"Installed skills: {summary}")
                for skill in skills:
                    toggle_id = self.skill_toggle_ids.get(str(skill["name"]))
                    if toggle_id:
                        self.query_one(f"#{toggle_id}", Checkbox).label = (
                            f"{skill['name']} ({skill['kind']}) - {skill['command']}"
                            f"{' (command-only)' if skill.get('command_only') else ''}"
                        )
                self.query_one("#edit_skill_content", TextArea).text = str(
                    read_user_skill(self.editing_skill_name)["content"]
                )
                if isinstance(self.app, LoaApp):
                    self.app.refresh_chat_context()
                self.query_one("#settings_error", Label).update(
                    f"Saved {self.editing_skill_name}."
                )
            except (OSError, RuntimeError, ValueError) as error:
                self.query_one("#settings_error", Label).update(str(error))
            return
        if event.button.id == "reload_skills":
            try:
                reload_skill_modules()
                configure_runtime_tools(self.config)
                skills = list_user_skills(self.config.get("skill_states", {}))
                summary = ", ".join(
                    f"{skill['name']} {skill['command']} "
                    f"({'on' if skill['enabled'] else 'off'})"
                    f"{' (command-only)' if skill.get('command_only') else ''}"
                    for skill in skills
                ) or "No user skills installed."
                self.query_one("#skills_summary", Label).update(
                    f"Installed skills: {summary}"
                )
                self.query_one("#settings_error", Label).update("Skills reloaded.")
            except (OSError, RuntimeError, ValueError) as error:
                self.query_one("#settings_error", Label).update(str(error))
            return
        if event.button.id == "save_profile":
            profile = {
                "name": self.query_one("#profile_name", Input).value,
                "preferences": self.query_one("#profile_preferences", TextArea).text,
                "hardware": self.query_one("#profile_hardware", TextArea).text,
                "routines": self.query_one("#profile_routines", TextArea).text,
                "goals": self.query_one("#profile_goals", TextArea).text,
                "notes": self.query_one("#profile_notes", TextArea).text,
            }
            try:
                save_about_me(profile)
                if isinstance(self.app, LoaApp):
                    self.app.refresh_chat_context()
                self.query_one("#settings_error", Label).update(
                    "About Me profile saved locally and added to LOA's context."
                )
            except (OSError, RuntimeError, ValueError) as error:
                self.query_one("#settings_error", Label).update(str(error))
            return
        if event.button.id == "cron_cancel_edit":
            self._reset_cron_form()
            return
        if event.button.id == "cron_edit":
            index = self.query_one("#cron_jobs", ListView).index
            if index is None or index >= len(self.cron_jobs):
                self.query_one("#cron_status", Label).update("Select a job first.")
                return
            self._begin_cron_edit(self.cron_jobs[index])
            return
        if event.button.id == "brain_add":
            try:
                add_brain_entry(
                    self.query_one("#brain_content", Input).value,
                    self.query_one("#brain_category", Input).value or "fact",
                    source="user",
                    source_metadata={"method": "manual"},
                    source_type="manual",
                    source_chat_id=self.brain_source_chat_id,
                    project_id=self.brain_project_id,
                )
                self.query_one("#brain_content", Input).value = ""
                self._refresh_brain_entries()
            except (OSError, RuntimeError, ValueError) as error:
                self.query_one("#brain_status", Label).update(str(error))
            return
        if event.button.id == "brain_inspect":
            index = self.query_one("#brain_entries", ListView).index
            if index is None or index >= len(self.brain_entries):
                self.query_one("#brain_status", Label).update("Select a Brain entry first.")
                return
            self._show_brain_details(self.brain_entries[index])
            return
        if event.button.id == "brain_delete":
            index = self.query_one("#brain_entries", ListView).index
            if index is None or index >= len(self.brain_entries):
                self.query_one("#brain_status", Label).update("Select a Brain entry first.")
                return
            try:
                delete_brain_entry(str(self.brain_entries[index]["id"]))
                self._refresh_brain_entries()
            except (OSError, RuntimeError, ValueError) as error:
                self.query_one("#brain_status", Label).update(str(error))
            return
        if event.button.id in {
            "project_create", "project_edit", "project_update", "project_activate",
            "project_assign", "project_delete",
        }:
            try:
                project_index = self.query_one("#project_spaces", ListView).index
                project = (
                    self.projects[project_index - 1]
                    if project_index is not None
                    and project_index > 0
                    and project_index - 1 < len(self.projects)
                    else None
                )
                if event.button.id == "project_edit":
                    if project is None:
                        raise ValueError("Select a project first.")
                    self.query_one("#project_name", Input).value = str(project["name"])
                    self.query_one("#project_directory", Input).value = str(
                        project["directory"]
                    )
                    self.query_one("#project_description", TextArea).text = str(
                        project["description"]
                    )
                    self.query_one("#project_status", Label).update(
                        "Edit the project details, then save them."
                    )
                    return
                elif event.button.id == "project_create":
                    project = create_project(
                        self.query_one("#project_name", Input).value,
                        self.query_one("#project_directory", Input).value,
                        self.query_one("#project_description", TextArea).text,
                    )
                    set_active_project(str(project["id"]))
                    self.query_one("#project_name", Input).value = ""
                    self.query_one("#project_directory", Input).value = ""
                    self.query_one("#project_description", TextArea).text = ""
                elif event.button.id == "project_update":
                    if project is None:
                        raise ValueError("Select a project first.")
                    chat_screen = self._current_chat_screen()
                    if (
                        chat_screen is not None
                        and chat_screen.session.get("project_id") == project["id"]
                        and chat_screen.busy
                    ):
                        raise ValueError("Wait for the chat operation to finish first.")
                    updated = update_project(
                        str(project["id"]),
                        name=self.query_one("#project_name", Input).value,
                        directory=self.query_one("#project_directory", Input).value,
                        description=self.query_one("#project_description", TextArea).text,
                    )
                    if (
                        chat_screen is not None
                        and chat_screen.session.get("project_id") == updated["id"]
                    ):
                        chat_screen.load_session(
                            load_chat_session(chat_screen.session["id"])
                        )
                    self.query_one("#project_name", Input).value = str(updated["name"])
                elif event.button.id == "project_activate":
                    set_active_project(str(project["id"]) if project else None)
                elif event.button.id == "project_assign":
                    chat_screen = next(
                        (
                            screen for screen in reversed(self.app.screen_stack)
                            if isinstance(screen, ChatScreen)
                        ),
                        None,
                    )
                    if chat_screen is None:
                        raise ValueError("Open a chat before assigning a project.")
                    if chat_screen.busy:
                        raise ValueError("Wait for the chat operation to finish first.")
                    updated = assign_chat_project(
                        chat_screen.session["id"],
                        str(project["id"]) if project else None,
                    )
                    chat_screen.load_session(updated)
                    self.brain_source_chat_id = updated["id"]
                    self.brain_project_id = updated.get("project_id")
                    self._refresh_brain_entries()
                elif event.button.id == "project_delete":
                    if project is None:
                        raise ValueError("Select a project first.")
                    project_id = str(project["id"])
                    self.app.push_screen(
                        ConfirmationScreen(
                            f'Delete project "{project["name"]}"? Chats will be kept and memories will become global.'
                        ),
                        lambda confirmed: self._delete_project(project_id)
                        if confirmed else None,
                    )
                    return
                self._refresh_projects()
                self.query_one("#project_status", Label).update(
                    "Project settings updated."
                )
            except (OSError, RuntimeError, ValueError) as error:
                self.query_one("#project_status", Label).update(str(error))
            return
        if event.button.id == "cron_create":
            try:
                name = self.query_one("#cron_name", Input).value.strip()
                trigger_type = str(self.query_one("#cron_trigger_type", Select).value)
                schedule = self.query_one("#cron_schedule", Input).value.strip()
                trigger_config = json.loads(
                    self.query_one("#cron_trigger_config", Input).value or "{}"
                )
                if not isinstance(trigger_config, dict):
                    raise ValueError("Cronjob trigger configuration must be a JSON object.")
                cooldown_seconds = int(
                    self.query_one("#cron_cooldown", Input).value or "60"
                )
            except (ValueError, json.JSONDecodeError) as error:
                self.query_one("#cron_status", Label).update(
                    f"Invalid trigger configuration: {error}"
                )
                return
            payload = self.query_one("#cron_payload", TextArea).text.strip()
            one_time = self.query_one("#cron_one_time", Checkbox).value
            action_type = str(self.query_one("#cron_action_type", Select).value)
            auto_approve = self.query_one("#cron_auto_approve", Checkbox).value
            approval_label = (
                "Yes (runs automatically without further prompts)"
                if auto_approve else "No"
            )
            job_id = self.editing_cron_job_id
            operation_label = "Update" if job_id else "Create"
            self.app.push_screen(
                ConfirmationScreen(
                    f"{operation_label} job '{name}'?\n\n"
                    f"Trigger: {_cron_trigger_label({'trigger_type': trigger_type, 'trigger_config': trigger_config, 'schedule': schedule})}\n"
                    f"Cooldown: {cooldown_seconds} seconds\n"
                    f"Target action / prompt: {payload}\n"
                    f"Action type: {action_type}\n"
                    f"Pre-approved execution: {approval_label}\n"
                    f"One-time: {'[ONE-TIME] Yes; disable after first execution' if one_time else 'No'}\n\n"
                    "WARNING: If approved, it will run automatically in the background."
                ),
                lambda approved: self._save_cron_job(
                    name,
                    schedule if trigger_type == "schedule" else "",
                    payload,
                    one_time,
                    action_type,
                    auto_approve,
                    trigger_type,
                    trigger_config,
                    cooldown_seconds,
                    job_id,
                )
                if approved else None,
            )
            return
        if event.button.id == "shell_sessions_refresh":
            self._refresh_shell_sessions()
            return
        if event.button.id in {
            "shell_sessions_inspect",
            "shell_sessions_terminate",
            "shell_sessions_delete",
        }:
            index = self.query_one("#shell_sessions", ListView).index
            if index is None or index >= len(self.shell_sessions):
                self.query_one("#settings_error", Label).update(
                    "Select a shell session first."
                )
                return
            session_name = str(self.shell_sessions[index]["session_name"])
            try:
                if event.button.id == "shell_sessions_inspect":
                    session = inspect_shell_session("read", session_name)
                    if not isinstance(session, dict):
                        raise RuntimeError("The shell session details are unavailable.")
                    details = (
                        f"Session: {session['session_name']} | {session['status']}\n"
                        f"PID: {session.get('pid', 'N/A')} | "
                        f"Working directory: {session.get('pwd') or 'Unavailable'}\n"
                        f"Commands:\n" + "\n".join(session.get("commands", []))
                        + f"\n\nRecent output:\n{session.get('output') or 'No output captured.'}"
                    )
                    self.query_one("#shell_session_details", Static).update(details)
                elif event.button.id == "shell_sessions_terminate":
                    shell_sessions.terminate(session_name)
                    self.query_one("#shell_session_details", Static).update(
                        f"Terminated shell session {session_name}."
                    )
                    self._refresh_shell_sessions()
                else:
                    shell_sessions.delete(session_name)
                    self.query_one("#shell_session_details", Static).update(
                        f"Deleted shell session {session_name}."
                    )
                    self._refresh_shell_sessions()
            except (OSError, RuntimeError, ValueError) as error:
                self.query_one("#settings_error", Label).update(str(error))
            return
        if event.button.id in {"cron_toggle", "cron_delete", "cron_run", "cron_history_button"}:
            index = self.query_one("#cron_jobs", ListView).index
            if index is None or index >= len(self.cron_jobs):
                self.query_one("#cron_status", Label).update("Select a job first.")
                return
            job = self.cron_jobs[index]
            job_id = str(job["id"])
            if (
                event.button.id == "cron_run"
                and job["one_time"]
                and job["completed"]
            ):
                self.query_one("#cron_status", Label).update(
                    "This one-time job has already completed."
                )
                return
            if event.button.id == "cron_history_button":
                try:
                    history = get_cron_job_history(job_id)
                    summary = "\n\n".join(
                        f"{item['started_at']} | {item['status']}\n{item['output']}"
                        for item in history
                    ) or "No execution history."
                    self.query_one("#cron_status", Label).update(summary[:4000])
                except (OSError, RuntimeError, ValueError) as error:
                    self.query_one("#cron_status", Label).update(str(error))
                return
            operation = event.button.id.removeprefix("cron_")
            operation_label = {
                "toggle": "Disable" if job["enabled"] else "Enable",
                "delete": "Delete",
                "run": "Run",
            }[operation]
            self.app.push_screen(
                ConfirmationScreen(
                    f"{operation_label} job '{job['name']}'?\n\n"
                    f"Trigger: {_cron_trigger_label(job)}\n"
                    f"Cooldown: {job['cooldown_seconds']} seconds\n"
                    f"Action type: {job['action_type']}\n"
                    f"Pre-approved execution: "
                    f"{'Yes (runs automatically without further prompts)' if job['auto_approve'] else 'No'}\n"
                    f"Target action / prompt: {job['payload']}\n\n"
                    f"One-time: {'[ONE-TIME] Yes' if job['one_time'] else 'No'}\n"
                    "WARNING: An enabled job runs automatically in the background."
                ),
                lambda approved: self._apply_cron_action(operation, job_id, bool(job["enabled"]))
                if approved else None,
            )
            return

        if event.button.id == "image_gen_check":
            current_image_gen = self.config.get("image_gen", {})
            if not isinstance(current_image_gen, dict):
                current_image_gen = {}
            entered_key = self.query_one("#image_gen_api_key", Input).value.strip()
            image_gen = {
                "enabled": self.query_one("#image_gen_enabled", Checkbox).value,
                "provider": self.query_one("#image_gen_provider", Select).value,
                "model": self.query_one("#image_gen_model", Input).value.strip(),
                "api_key": (
                    ""
                    if self.query_one("#image_gen_clear_key", Checkbox).value
                    else entered_key or current_image_gen.get("api_key", "")
                ),
                "size": self.query_one("#image_gen_size", Input).value.strip(),
                "quality": self.query_one("#image_gen_quality", Select).value,
            }
            check_config = {**self.config, "image_gen": image_gen}
            try:
                status = check_image_generation_readiness(check_config)
                self.query_one("#image_gen_status", Label).update(status)
            except (
                httpx.HTTPError,
                OSError,
                RuntimeError,
                ValueError,
                subprocess.SubprocessError,
            ) as error:
                self.query_one("#image_gen_status", Label).update(str(error))
            return

        if event.button.id != "save_settings":
            return

        try:
            mcp_servers = json.loads(self.query_one("#mcp_servers", TextArea).text)
            skill_states = json.loads(self.query_one("#skill_states", TextArea).text)
        except json.JSONDecodeError as error:
            self.query_one("#settings_error", Label).update(
                f"Invalid MCP server or skill-state JSON: {error}"
            )
            return
        if isinstance(mcp_servers, list):
            for server in mcp_servers:
                if not isinstance(server, dict):
                    continue
                toggle_id = self.mcp_toggle_ids.get(str(server.get("name", "")))
                if toggle_id:
                    server["enabled"] = self.query_one(
                        f"#{toggle_id}",
                        Checkbox,
                    ).value
        if isinstance(skill_states, dict):
            for name, toggle_id in self.skill_toggle_ids.items():
                skill_states[name] = self.query_one(
                    f"#{toggle_id}",
                    Checkbox,
                ).value
        current_image_gen = self.config.get("image_gen", {})
        if not isinstance(current_image_gen, dict):
            current_image_gen = {}
        entered_api_key = self.query_one("#image_gen_api_key", Input).value.strip()
        image_gen: dict[str, object] = {
            "enabled": self.query_one("#image_gen_enabled", Checkbox).value,
            "provider": self.query_one("#image_gen_provider", Select).value,
            "model": self.query_one("#image_gen_model", Input).value.strip(),
            "api_key": (
                ""
                if self.query_one("#image_gen_clear_key", Checkbox).value
                else entered_api_key or current_image_gen.get("api_key", "")
            ),
            "size": self.query_one("#image_gen_size", Input).value.strip(),
            "quality": self.query_one("#image_gen_quality", Select).value,
        }
        config: AssistantConfig = {
            "name": DEFAULT_NAME,
            "model": self.query_one("#model_id", Input).value.strip(),
            "prompt": DEFAULT_PROMPT,
            "ollama_host": self.query_one("#ollama_host", Input).value.strip(),
            "image_gen": image_gen,
            "mcp_servers": mcp_servers,
            "skill_states": skill_states,
            "menu_icons": self.query_one("#menu_icons", Checkbox).value,
            "model_usage": deepcopy(self.config.get("model_usage", {})),
            "context_compaction_threshold_tokens": self.config.get(
                "context_compaction_threshold_tokens", DEFAULT_CONTEXT_COMPACTION_THRESHOLD_TOKENS
            ),
        }
        if not all(config[key] for key in ("model", "ollama_host")):
            self.query_one("#settings_error", Label).update(
                "Model and Ollama host URL must not be empty."
            )
            return

        try:
            save_config(config)
            reload_skill_modules()
            configure_runtime_tools(config, force_mcp_reload=True)
        except (RuntimeError, ValueError) as error:
            self.query_one("#settings_error", Label).update(str(error))
            return

        app = self.app
        if isinstance(app, LoaApp):
            app.apply_settings(config, self.initial_setup)

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "brain_search":
            self._refresh_brain_entries(event.value)

    def _delete_skill(self, name: str) -> None:
        try:
            draft_states = json.loads(self.query_one("#skill_states", TextArea).text)
            if not isinstance(draft_states, dict):
                raise ValueError("Skill states must be a JSON object.")
            read_user_skill(name)
            updated_config = deepcopy(self.config)
            updated_config["skill_states"].pop(name, None)
            save_config(updated_config)
            self.config["skill_states"] = updated_config["skill_states"]
            toggle_id = self.skill_toggle_ids.get(name)
            if toggle_id:
                self.query_one(f"#{toggle_id}", Checkbox).value = False
            try:
                reload_skill_modules()
                configure_runtime_tools(self.config)
                delete_user_skill(name)
            except (OSError, RuntimeError, ValueError) as error:
                raise RuntimeError(f"Skill was disabled but could not be deleted: {error}") from error
            draft_states.pop(name, None)
            self.query_one("#skill_states", TextArea).text = json.dumps(
                draft_states, ensure_ascii=False, indent=2
            )
            if toggle_id:
                self.query_one(f"#{toggle_id}", Checkbox).remove()
                self.skill_toggle_ids.pop(name, None)
            skills = list_user_skills(self.config.get("skill_states", {}))
            self.query_one("#edit_skill_select", Select).set_options(
                [(str(skill["name"]), str(skill["name"])) for skill in skills]
            )
            summary = ", ".join(
                f"{skill['name']} {skill['command']} "
                f"({'on' if skill['enabled'] else 'off'})"
                f"{' (command-only)' if skill.get('command_only') else ''}"
                for skill in skills
            ) or "No user skills installed."
            self.query_one("#skills_summary", Label).update(f"Installed skills: {summary}")
            if self.editing_skill_name == name:
                self.editing_skill_name = None
                self.query_one("#edit_skill_content", TextArea).text = ""
                self.query_one("#edit_skill_command_only", Checkbox).value = False
            if isinstance(self.app, LoaApp):
                self.app.refresh_chat_context()
            self.query_one("#settings_error", Label).update(f"Deleted {name}.")
        except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
            self.query_one("#settings_error", Label).update(str(error))

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "cron_trigger_type" and isinstance(event.value, str):
            if self._programmatic_cron_trigger_type == event.value:
                self._programmatic_cron_trigger_type = None
                return
            self._set_cron_trigger_fields(event.value)
            return
        if event.select.id != "image_gen_provider" or not isinstance(event.value, str):
            return
        default_models = {
            "openai": "gpt-image-1",
            "gemini": "gemini-2.5-flash-image",
            "local_coreml_sd": DEFAULT_COREML_SD_MODEL,
        }
        current_model = self.query_one("#image_gen_model", Input).value.strip()
        if current_model in default_models.values():
            self.query_one("#image_gen_model", Input).value = default_models[event.value]

    def _set_cron_trigger_fields(self, trigger_type: str) -> None:
        placeholder, label = _CRON_TRIGGER_CONFIGS.get(
            trigger_type, _CRON_TRIGGER_CONFIGS["schedule"]
        )
        self.query_one("#cron_schedule", Input).disabled = trigger_type != "schedule"
        config = self.query_one("#cron_trigger_config", Input)
        config.placeholder = placeholder
        config.value = "{}" if trigger_type == "schedule" else placeholder
        self.query_one("#cron_trigger_config_label", Label).update(label)

    def _refresh_brain_entries(self, query: str = "") -> None:
        try:
            self.brain_entries = list_brain_entries(
                query, project_id=self.brain_project_id
            )
            list_view = self.query_one("#brain_entries", ListView)
            list_view.clear()
            if not self.brain_entries:
                list_view.append(ListItem(Static("No Brain entries found.", markup=False)))
                self.query_one("#brain_details", Static).update("")
                return
            list_view.extend(
                ListItem(Static(
                    f"[{entry['category']}] {entry['content']}",
                    markup=False,
                ))
                for entry in self.brain_entries
            )
            self.query_one("#brain_status", Label).update(
                f"{len(self.brain_entries)} local Brain entries."
            )
        except (OSError, RuntimeError, ValueError) as error:
            self.query_one("#brain_status", Label).update(str(error))

    def _current_chat_screen(self) -> ChatScreen | None:
        return next(
            (
                screen for screen in reversed(self.app.screen_stack)
                if isinstance(screen, ChatScreen)
            ),
            None,
        )

    def _show_brain_details(self, entry: dict[str, object]) -> None:
        try:
            details = [
                f"[{entry['category']}] {entry['content']}",
                f"Created: {entry['created_at']}",
                f"Source: {entry.get('source_type') or 'Unknown'}",
            ]
            if entry.get("source_chat_id"):
                details.append(f"Source chat ID: {entry['source_chat_id']}")
            if entry.get("project_id"):
                details.append(f"Project ID: {entry['project_id']}")
            metadata = entry.get("source_metadata")
            if isinstance(metadata, dict) and metadata:
                details.append(
                    "Source details: "
                    + json.dumps(metadata, ensure_ascii=False, sort_keys=True)
                )
            links = list_brain_links(str(entry["id"]))
            if not links:
                details.append("Related memories: none")
            else:
                details.append("Related memories:")
                for link in links[:20]:
                    related_id = (
                        link["target_entry_id"]
                        if link["source_entry_id"] == entry["id"]
                        else link["source_entry_id"]
                    )
                    related = get_brain_entry(related_id)
                    link_metadata = link["link_metadata"]
                    shared_terms = link_metadata.get("shared_terms", [])
                    explanation = (
                        f" — shared terms: {', '.join(shared_terms)}"
                        if shared_terms
                        else ""
                    )
                    details.append(
                        f"- [{link['relationship']}] {related['content']}{explanation}"
                    )
            self.query_one("#brain_details", Static).update("\n".join(details))
        except (OSError, RuntimeError, ValueError) as error:
            self.query_one("#brain_status", Label).update(str(error))

    def _refresh_projects(self) -> None:
        try:
            self.projects = list_projects()
            active = get_active_project()
            list_view = self.query_one("#project_spaces", ListView)
            list_view.clear()
            list_view.append(ListItem(Static("No project (global context)", markup=False)))
            list_view.extend(
                ListItem(Static(
                    f"{'[ACTIVE FOR NEW CHATS] ' if active and active['id'] == project['id'] else ''}"
                    f"{project['name']} | {project['directory'] or 'No folder'}\n"
                    f"{project['description']}",
                    markup=False,
                ))
                for project in self.projects
            )
            if active is not None:
                list_view.index = 1 + next(
                    index for index, project in enumerate(self.projects)
                    if project["id"] == active["id"]
                )
            elif self.projects:
                list_view.index = 0
        except (OSError, RuntimeError, ValueError) as error:
            self.query_one("#project_status", Label).update(str(error))

    def _delete_project(self, project_id: str) -> None:
        try:
            chat_screen = self._current_chat_screen()
            if chat_screen and chat_screen.session.get("project_id") == project_id and chat_screen.busy:
                raise ValueError("Wait for the chat operation to finish first.")
            delete_project(project_id)
            if chat_screen and chat_screen.session.get("project_id") == project_id:
                chat_screen.load_session(load_chat_session(chat_screen.session["id"]))
                self.brain_source_chat_id = chat_screen.session["id"]
                self.brain_project_id = None
                self._refresh_brain_entries()
            self._refresh_projects()
            self.query_one("#project_status", Label).update(
                "Project deleted. Chats were kept and memories are now global."
            )
        except (OSError, RuntimeError, ValueError) as error:
            self.query_one("#project_status", Label).update(str(error))

    def _refresh_cron_jobs(self) -> None:
        self.cron_jobs = list_cron_jobs()
        list_view = self.query_one("#cron_jobs", ListView)
        list_view.clear()
        if not self.cron_jobs:
            list_view.append(ListItem(Static("No jobs configured.", markup=False)))
            return
        list_view.extend(
            ListItem(Static(
                f"{job['name']}"
                f"{' | [ONE-TIME]' if job['one_time'] else ''} | "
                f"{'Completed' if job['completed'] else _cron_trigger_label(job)} | "
                f"{'Enabled' if job['enabled'] else 'Disabled'} | "
                f"Action: {job['action_type']} | "
                f"Pre-approved: {'Yes' if job['auto_approve'] else 'No'} | "
                f"Cooldown: {job['cooldown_seconds']} seconds\n"
                f"{job['payload']}",
                markup=False,
            ))
            for job in self.cron_jobs
        )

    def _begin_cron_edit(self, job: dict[str, object]) -> None:
        self.editing_cron_job_id = str(job["id"])
        trigger_type = str(job.get("trigger_type", "schedule"))
        trigger_config = job.get("trigger_config")
        trigger_config = dict(trigger_config) if isinstance(trigger_config, dict) else {}
        if trigger_type == "folder_new_file":
            trigger_type = "folder_change"
            trigger_config.setdefault("operations", ["create"])

        self.query_one("#cron_name", Input).value = str(job["name"])
        self.query_one("#cron_schedule", Input).value = str(job.get("schedule", ""))
        trigger_select = self.query_one("#cron_trigger_type", Select)
        if trigger_select.value != trigger_type:
            self._programmatic_cron_trigger_type = trigger_type
        trigger_select.value = trigger_type
        self._set_cron_trigger_fields(trigger_type)
        self.query_one("#cron_trigger_config", Input).value = json.dumps(
            trigger_config, ensure_ascii=False
        )
        self.query_one("#cron_cooldown", Input).value = str(job.get("cooldown_seconds", 60))
        self.query_one("#cron_payload", TextArea).text = str(job["payload"])
        self.query_one("#cron_action_type", Select).value = str(
            job.get("action_type", "prompt")
        )
        self.query_one("#cron_auto_approve", Checkbox).value = bool(
            job.get("auto_approve", True)
        )
        self.query_one("#cron_one_time", Checkbox).value = bool(
            job.get("one_time", job.get("run_once", False))
        )
        self.query_one("#cron_create", Button).label = "Save changes"
        self.query_one("#cron_cancel_edit", Button).disabled = False
        self.query_one("#cron_status", Label).update(f"Editing job: {job['name']}")

    def _reset_cron_form(self) -> None:
        self.editing_cron_job_id = None
        self._programmatic_cron_trigger_type = None
        self.query_one("#cron_name", Input).value = ""
        self.query_one("#cron_schedule", Input).value = ""
        self.query_one("#cron_trigger_type", Select).value = "schedule"
        self._set_cron_trigger_fields("schedule")
        self.query_one("#cron_cooldown", Input).value = "60"
        self.query_one("#cron_payload", TextArea).text = ""
        self.query_one("#cron_action_type", Select).value = "prompt"
        self.query_one("#cron_auto_approve", Checkbox).value = True
        self.query_one("#cron_one_time", Checkbox).value = False
        self.query_one("#cron_create", Button).label = "Create job"
        self.query_one("#cron_cancel_edit", Button).disabled = True

    def _save_cron_job(
        self,
        name: str,
        schedule: str,
        payload: str,
        one_time: bool,
        action_type: str,
        auto_approve: bool,
        trigger_type: str,
        trigger_config: dict[str, object],
        cooldown_seconds: int,
        job_id: str | None = None,
    ) -> None:
        try:
            if job_id:
                update_cron_job(
                    job_id,
                    name=name,
                    schedule=schedule,
                    payload=payload,
                    one_time=one_time,
                    action_type=action_type,
                    auto_approve=auto_approve,
                    trigger_type=trigger_type,
                    trigger_config=trigger_config,
                    cooldown_seconds=cooldown_seconds,
                )
            else:
                create_cron_job(
                    name,
                    schedule,
                    payload,
                    one_time=one_time,
                    action_type=action_type,
                    auto_approve=auto_approve,
                    trigger_type=trigger_type,
                    trigger_config=trigger_config,
                    cooldown_seconds=cooldown_seconds,
                )
            self._refresh_cron_jobs()
            self._reset_cron_form()
            self.query_one("#cron_status", Label).update(
                f"Job {'updated' if job_id else 'created'}."
            )
        except (OSError, RuntimeError, ValueError) as error:
            self.query_one("#cron_status", Label).update(str(error))

    def _refresh_shell_sessions(self) -> None:
        try:
            sessions = inspect_shell_session("list")
            self.shell_sessions = sessions if isinstance(sessions, list) else []
            list_view = self.query_one("#shell_sessions", ListView)
            list_view.clear()
            if not self.shell_sessions:
                list_view.append(ListItem(Static("No shell sessions.", markup=False)))
                return
            list_view.extend(
                ListItem(Static(
                    f"{session['session_name']} | {session['status']} | "
                    f"{session['pwd'] or 'Working directory unavailable'}\n"
                    f"{session['output'] or 'No output captured.'}",
                    markup=False,
                ))
                for session in self.shell_sessions
            )
        except (OSError, RuntimeError, ValueError) as error:
            self.query_one("#shell_sessions", ListView).clear()
            self.query_one("#shell_sessions", ListView).append(
                ListItem(Static(f"Could not read shell sessions: {error}", markup=False))
            )

    def _apply_cron_action(self, operation: str, job_id: str, enabled: bool) -> None:
        try:
            if operation == "toggle":
                toggle_cron_job(job_id, not enabled)
                self._refresh_cron_jobs()
            elif operation == "delete":
                delete_cron_job(job_id)
                self._refresh_cron_jobs()
            elif operation == "run":
                self.query_one("#cron_status", Label).update("Running approved job...")
                self.app.run_worker(
                    partial(self._run_cron_job, job_id),
                    thread=True,
                    name="cronjob-run",
                )
        except (OSError, RuntimeError, ValueError) as error:
            self.query_one("#cron_status", Label).update(str(error))

    def _run_cron_job(self, job_id: str) -> None:
        try:
            output = cron_scheduler.run_now(job_id)
        except (OSError, RuntimeError, ValueError) as error:
            output = str(error)
        self.app.call_from_thread(self._finish_cron_job, output[:4000])

    def _finish_cron_job(self, output: str) -> None:
        self.query_one("#cron_status", Label).update(output)

class ConfirmationScreen(ModalScreen[bool]):
    """Require an explicit confirmation before destructive chat maintenance."""

    def __init__(self, message: str) -> None:
        super().__init__()
        self.message = message

    def compose(self) -> ComposeResult:
        yield Container(
            Vertical(
                Label(self.message, id="confirmation_message"),
                Horizontal(
                    Button("Confirm", variant="error", id="confirm_yes"),
                    Button("Cancel", id="confirm_no"),
                    classes="buttons",
                ),
                id="confirmation-container",
            )
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "confirm_yes":
            self.dismiss(True)
        elif event.button.id == "confirm_no":
            self.dismiss(False)


def _relative_chat_time(timestamp: str) -> str:
    try:
        updated = datetime.fromisoformat(timestamp)
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
    except ValueError:
        return timestamp[:10]
    elapsed = max(0, int((datetime.now(timezone.utc) - updated).total_seconds()))
    if elapsed < 60:
        return "just now"
    if elapsed < 3600:
        return f"{elapsed // 60}m ago"
    if elapsed < 86400:
        return f"{elapsed // 3600}h ago"
    if elapsed < 604800:
        return f"{elapsed // 86400}d ago"
    return updated.astimezone().strftime("%b %d")


class HiddenPinScreen(ModalScreen[bool]):
    def __init__(self, setup: bool = False) -> None:
        super().__init__()
        self.setup = setup

    def compose(self) -> ComposeResult:
        yield Container(
            Vertical(
                Label("Set up hidden chats PIN" if self.setup else "Unlock hidden chats", classes="title"),
                Input(placeholder="PIN (4-12 digits)", password=True, id="hidden_pin"),
                Input(placeholder="Confirm PIN", password=True, id="hidden_pin_confirm",
                      disabled=not self.setup),
                Label("", id="hidden_pin_error"),
                Horizontal(Button("Continue", variant="primary", id="hidden_pin_submit"),
                           Button("Cancel", id="hidden_pin_cancel"), classes="buttons"),
                id="confirmation-container",
            )
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "hidden_pin_cancel":
            self.dismiss(False)
        elif event.button.id == "hidden_pin_submit":
            self._submit()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if self.setup and event.input.id == "hidden_pin":
            self.query_one("#hidden_pin_confirm", Input).focus()
        else:
            self._submit()

    def _submit(self) -> None:
        pin = self.query_one("#hidden_pin", Input).value
        try:
            if self.setup:
                if pin != self.query_one("#hidden_pin_confirm", Input).value:
                    raise ValueError("PINs do not match.")
                set_hidden_chat_pin(pin)
            elif not verify_hidden_chat_pin(pin):
                raise ValueError("Incorrect PIN.")
            self.dismiss(True)
        except (OSError, RuntimeError, ValueError) as error:
            self.query_one("#hidden_pin_error", Label).update(str(error))


class StartScreen(Screen):
    """Welcome screen for starting or resuming a saved conversation."""

    def __init__(self, config: AssistantConfig) -> None:
        super().__init__()
        self.config = config
        self.sessions: list[ChatSession] = []
        self.load_error = ""
        self.refresh_sessions()

    @staticmethod
    def _recent_label(session: ChatSession) -> Text:
        message_count = sum(
            1
            for message in session["messages"]
            if message.get("role") in {"user", "assistant"}
            and str(message.get("content") or "").strip()
        )
        preview = " ".join(str(session["summary"]).split())
        return Text(
            f"{session['title']}  |  {_relative_chat_time(session['updated_at'])}\n"
            f"{message_count} messages  -  {preview}",
            overflow="fold",
        )

    def _recent_rows(self) -> list[Button]:
        rows = []
        for index in range(5):
            session = self.sessions[index] if index < len(self.sessions) else None
            button = Button(
                self._recent_label(session) if session else "",
                id=f"home_chat_{index}",
                classes="home-chat-choice",
            )
            button.display = session is not None
            rows.append(button)
        return rows

    def compose(self) -> ComposeResult:
        yield Header()
        yield Vertical(
            Label("Welcome to LOA", classes="title"),
            Label(
                "Start a new conversation or continue where you left off.",
                id="home_subtitle",
            ),
            Horizontal(
                Button("New Chat", variant="primary", id="home_new_chat"),
                Button(
                    "Continue Last Chat",
                    id="home_continue_chat",
                    disabled=not self.sessions,
                ),
                Button("Settings", id="home_settings"),
                Button("Hidden Chats", id="home_hidden_chats"),
                Button("Archived Chats", id="home_archived_chats"),
                Button("Exit", id="home_exit"),
                classes="buttons",
                id="home_actions",
            ),
            Label("Recent chats", classes="title"),
            Label(
                "No saved conversations yet." if not self.sessions else "",
                id="home_empty",
            ),
            VerticalScroll(*self._recent_rows(), id="home_recent_chats"),
            Label(self.load_error, id="home_status"),
            id="home_layout",
        )

    def on_mount(self) -> None:
        self.refresh_sessions()
        self._resize_actions()

    def on_resize(self, event: Resize) -> None:
        self._resize_actions()

    def _resize_actions(self) -> None:
        _resize_menu(self, "home_actions", {
            "home_new_chat": ("New Chat", "[+]"),
            "home_continue_chat": ("Continue Last Chat", "[>]"),
            "home_settings": ("Settings", "[S]"),
            "home_hidden_chats": ("Hidden Chats", "[H]"),
            "home_archived_chats": ("Archived Chats", "[A]"),
            "home_exit": ("Exit", "[X]"),
        }, self.config.get("menu_icons", False) or self.size.width < 110)

    def refresh_sessions(self) -> None:
        try:
            self.sessions = list_chat_sessions()[:5]
            self.load_error = ""
        except (OSError, RuntimeError, ValueError) as error:
            self.sessions = []
            self.load_error = str(error)
        if self.is_mounted:
            for index in range(5):
                button = self.query_one(f"#home_chat_{index}", Button)
                session = self.sessions[index] if index < len(self.sessions) else None
                button.display = session is not None
                if session is not None:
                    button.label = self._recent_label(session)
            self.query_one("#home_continue_chat", Button).disabled = not self.sessions
            self.query_one("#home_empty", Label).update(
                "No saved conversations yet." if not self.sessions else ""
            )
            self.query_one("#home_status", Label).update(self.load_error)

    def _open_session(self, session: ChatSession) -> None:
        self.app.push_screen(ChatScreen(self.config, session))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id.startswith("home_chat_"):
            index = int(event.button.id.removeprefix("home_chat_"))
            if index >= len(self.sessions):
                return
            chat_id = self.sessions[index]["id"]
            try:
                self._open_session(load_chat_session(chat_id))
            except (OSError, RuntimeError, ValueError) as error:
                self.query_one("#home_status", Label).update(str(error))
                self.refresh_sessions()
        elif event.button.id == "home_new_chat":
            session = new_chat_session()
            try:
                save_chat_session(session)
                self._open_session(session)
            except (OSError, RuntimeError, ValueError) as error:
                self.query_one("#home_status", Label).update(str(error))
        elif event.button.id == "home_continue_chat":
            if self.sessions:
                try:
                    self._open_session(
                        load_chat_session(self.sessions[0]["id"])
                    )
                except (OSError, RuntimeError, ValueError) as error:
                    self.query_one("#home_status", Label).update(str(error))
                    self.refresh_sessions()
        elif event.button.id == "home_settings":
            self.app.push_screen(SettingsScreen(self.config))
        elif event.button.id == "home_hidden_chats":
            if not has_hidden_chat_pin():
                self.query_one("#home_status", Label).update("Hide a chat first to set up a PIN.")
            else:
                self.app.push_screen(
                    HiddenPinScreen(),
                    lambda unlocked: self.app.push_screen(ChatManagerScreen(hidden=True)) if unlocked else None,
                )
        elif event.button.id == "home_archived_chats":
            self.app.push_screen(ChatManagerScreen(archived=True))
        elif event.button.id == "home_exit":
            self.app.exit()


class ChatManagerScreen(ModalScreen[None]):
    """List saved chats and expose switching and maintenance actions."""

    def __init__(self, hidden: bool = False, archived: bool = False) -> None:
        super().__init__()
        self.hidden = hidden
        self.archived = archived
        try:
            self.sessions = list_chat_sessions(hidden=hidden, archived=archived)
            self.load_error = ""
        except (OSError, RuntimeError, ValueError) as error:
            self.sessions = []
            self.load_error = str(error)
        self.visible_sessions = self.sessions

    def compose(self) -> ComposeResult:
        active_id = self._active_chat_id()
        rows = [
            ListItem(
                Static(
                    f"{'[ACTIVE] ' if session['id'] == active_id else ''}"
                    f"{session['title']}  |  {session['updated_at'][:10]}\n"
                    f"{session['summary']}",
                    markup=False,
                )
            )
            for session in self.visible_sessions
        ]
        yield Container(
            Vertical(
                Label("Hidden Chats" if self.hidden else "Archived Chats" if self.archived else "Chats", classes="title"),
                Label(self.load_error, id="chat_manager_error"),
                Input(placeholder="Search chats", id="chat_search"),
                ListView(*rows, id="saved_chats"),
                Input(placeholder="Title for Rename", id="chat_title"),
                Horizontal(
                    Button("View" if self.archived else "Open / Switch", variant="primary", id="open_chat"),
                    Button("New Chat", id="new_chat", disabled=self.hidden or self.archived),
                    Button("Rename", id="rename_chat"),
                    Button("Unhide" if self.hidden else "Hide", id="toggle_hidden_chat", disabled=self.archived),
                    classes="buttons",
                    id="chat_manager_primary",
                ),
                Horizontal(
                    Button("Restore" if self.archived else "Archive", id="archive_chat", disabled=self.hidden),
                    Button(Text("[X]"), variant="error", id="delete_chat"),
                    Button("Close", id="close_chat_manager"),
                    classes="buttons",
                    id="chat_manager_secondary",
                ),
                id="chat-manager-container",
            )
        )

    def on_mount(self) -> None:
        self._resize_actions()

    def on_resize(self, event: Resize) -> None:
        self._resize_actions()

    def _resize_actions(self) -> None:
        compact = (isinstance(self.app, LoaApp) and self.app.config is not None
                   and self.app.config.get("menu_icons", False)) or self.size.width < 85
        _resize_menu(self, "chat_manager_primary", {
            "open_chat": ("View" if self.archived else "Open / Switch", "[>]"),
            "new_chat": ("New Chat", "[+]"),
            "rename_chat": ("Rename", "[R]"),
            "toggle_hidden_chat": ("Unhide" if self.hidden else "Hide", "[H]"),
        }, compact)
        _resize_menu(self, "chat_manager_secondary", {
            "archive_chat": ("Restore" if self.archived else "Archive", "[A]"),
            "delete_chat": ("[X] Delete", "[X]"),
            "close_chat_manager": ("Close", "[-]"),
        }, compact, {"delete_chat"})

    def on_button_pressed(self, event: Button.Pressed) -> None:
        app = self.app
        if not isinstance(app, LoaApp):
            return
        if event.button.id == "close_chat_manager":
            app.pop_screen()
            return
        if event.button.id == "new_chat":
            session = new_chat_session()
            save_chat_session(session)
            app.pop_screen()
            if isinstance(app.screen, ChatScreen):
                app.screen.load_session(session)
                app.screen._save_chat()
            elif isinstance(app.screen, StartScreen):
                app.screen._open_session(session)
            return

        list_view = self.query_one("#saved_chats", ListView)
        index = list_view.index
        if index is None or index >= len(self.visible_sessions):
            self.query_one("#chat_manager_error", Label).update(
                "Select a saved chat first."
            )
            return
        session = self.visible_sessions[index]
        try:
            if event.button.id == "open_chat":
                loaded = load_chat_session(session["id"])
                if loaded["archived"]:
                    app.push_screen(ReadOnlyChatScreen(loaded))
                    return
                app.pop_screen()
                if isinstance(app.screen, ChatScreen):
                    app.screen.load_session(loaded)
                elif isinstance(app.screen, StartScreen):
                    app.screen._open_session(loaded)
            elif event.button.id == "toggle_hidden_chat":
                if not self.hidden and not has_hidden_chat_pin():
                    app.push_screen(
                        HiddenPinScreen(setup=True),
                        lambda confirmed: self._set_hidden(session["id"]) if confirmed else None,
                    )
                else:
                    self._set_hidden(session["id"])
            elif event.button.id == "rename_chat":
                title = self.query_one("#chat_title", Input).value
                renamed = rename_chat_session(session["id"], title)
                app.pop_screen()
                if (
                    isinstance(app.screen, ChatScreen)
                    and app.screen.session["id"] == renamed["id"]
                ):
                    app.screen.session["title"] = renamed["title"]
                    app.screen._save_chat()
                app.push_screen(ChatManagerScreen(hidden=self.hidden, archived=self.archived))
            elif event.button.id == "delete_chat":
                app.push_screen(
                    ConfirmationScreen(f'Permanently delete "{session["title"]}"?'),
                    lambda confirmed: self._delete_chat(session["id"]) if confirmed else None,
                )
            elif event.button.id == "archive_chat":
                chat_screen = next((screen for screen in reversed(app.screen_stack)
                                    if isinstance(screen, ChatScreen)), None)
                if chat_screen and chat_screen.session["id"] == session["id"] and chat_screen.busy:
                    raise ValueError("Wait for this chat's operation to finish first.")
                loaded = load_chat_session(session["id"])
                loaded["archived"] = not self.archived
                save_chat_session(loaded)
                app.pop_screen()
                if isinstance(app.screen, ChatScreen) and app.screen.session["id"] == session["id"]:
                    app.pop_screen()
                if isinstance(app.screen, StartScreen):
                    app.screen.refresh_sessions()
                app.push_screen(ChatManagerScreen(archived=self.archived))
        except (OSError, RuntimeError, ValueError) as error:
            self.query_one("#chat_manager_error", Label).update(str(error))

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "chat_search":
            query = event.value.casefold().strip()
            self.visible_sessions = [
                session for session in self.sessions
                if not query
                or query in session["title"].casefold()
                or query in session["summary"].casefold()
            ]
            list_view = self.query_one("#saved_chats", ListView)
            list_view.clear()
            list_view.extend(
                ListItem(Static(
                    f"{'[ACTIVE] ' if session['id'] == self._active_chat_id() else ''}"
                    f"{session['title']}  |  {session['updated_at'][:10]}\n"
                    f"{session['summary']}",
                    markup=False,
                ))
                for session in self.visible_sessions
            )

    def _active_chat_id(self) -> str | None:
        chat_screen = next(
            (
                screen for screen in reversed(self.app.screen_stack)
                if isinstance(screen, ChatScreen)
            ),
            None,
        )
        return chat_screen.session["id"] if chat_screen is not None else None

    def _delete_chat(self, chat_id: str) -> None:
        app = self.app
        try:
            chat_screen = next((screen for screen in reversed(app.screen_stack)
                                if isinstance(screen, ChatScreen)), None)
            if chat_screen and chat_screen.session["id"] == chat_id and chat_screen.busy:
                raise ValueError("Wait for this chat's operation to finish first.")
            delete_chat_session(chat_id)
            app.pop_screen()
            if isinstance(app.screen, ChatScreen) and app.screen.session["id"] == chat_id:
                app.pop_screen()
            if isinstance(app.screen, StartScreen):
                app.screen.refresh_sessions()
            app.push_screen(ChatManagerScreen(hidden=self.hidden, archived=self.archived))
        except (OSError, RuntimeError, ValueError) as error:
            self.query_one("#chat_manager_error", Label).update(str(error))

    def _set_hidden(self, chat_id: str) -> None:
        app = self.app
        try:
            chat_screen = next((screen for screen in reversed(app.screen_stack)
                                if isinstance(screen, ChatScreen)), None)
            if chat_screen and chat_screen.session["id"] == chat_id and chat_screen.busy:
                raise ValueError("Wait for this chat's operation to finish first.")
            session = load_chat_session(chat_id)
            session["hidden"] = not self.hidden
            save_chat_session(session)
            app.pop_screen()
            if isinstance(app.screen, ChatScreen) and app.screen.session["id"] == chat_id:
                app.screen.session["hidden"] = session["hidden"]
                if session["hidden"]:
                    app.pop_screen()
            if isinstance(app.screen, StartScreen):
                app.screen.refresh_sessions()
            app.push_screen(ChatManagerScreen(hidden=self.hidden))
        except (OSError, RuntimeError, ValueError) as error:
            self.query_one("#chat_manager_error", Label).update(str(error))

    @staticmethod
    def _refresh_manager(app: LoaApp) -> None:
        app.pop_screen()
        app.push_screen(ChatManagerScreen())


class ReadOnlyChatScreen(Screen):
    """Display a private conversation without activating the assistant."""

    def __init__(self, session: ChatSession) -> None:
        super().__init__()
        self.session = session

    def compose(self) -> ComposeResult:
        yield Header()
        with Vertical(id="chat_layout"):
            yield Label(f"{self.session['title']} - Read only", classes="title")
            with VerticalScroll(id="conversation"):
                for message in self.session["messages"]:
                    role = message.get("role")
                    if role in {"user", "assistant"} and message.get("content"):
                        yield Static(f"{'You' if role == 'user' else 'LOA'}: {message['content']}", markup=False)
                    elif role == "tool" and isinstance(message.get("ui"), dict):
                        ui = message["ui"]
                        yield Collapsible(
                            Static(str(ui.get("details", message.get("content", ""))), markup=False),
                            title=str(ui.get("summary", "Completed tool")),
                        )
            yield Button("Back", id="close_read_only")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "close_read_only":
            self.app.pop_screen()


class ChatScreen(Screen):
    """Interactive chat interface with explicit shell and HTTP actions."""

    def __init__(
        self,
        config: AssistantConfig,
        session: ChatSession,
    ) -> None:
        super().__init__()
        if session["archived"]:
            raise ValueError("Archived chats are read-only.")
        self.config = config
        configure_runtime_tools(config)
        self.session = session
        self.messages: list[ChatMessage] = [
            message.copy() for message in self.session["messages"]
        ]
        if not self.messages:
            self.messages.append(
                {"role": "system", "content": self._system_prompt()}
            )
        else:
            self._refresh_system_prompt()
        self.pending_action = restore_pending_action(self.messages, self.session["id"])
        self.busy = False
        self.current_cancellation: AgentCancellation | None = None
        self.operation_id = 0
        self._streaming_assistant_widget: Static | None = None
        self._streaming_assistant_author: Static | None = None
        self._streaming_assistant_text = ""
        self.skill_commands: list[str] = []
        self._refresh_skill_commands()

    def _refresh_skill_commands(self) -> None:
        self.skill_commands = [
            str(skill["command"])
            for skill in list_user_skills(self.config.get("skill_states", {}))
            if skill["enabled"] and skill["command_only"]
        ]

    def compose(self) -> ComposeResult:
        yield Header()
        yield Vertical(
            Label(f"{self.config['name']} | {self.config['model']}", id="status"),
            VerticalScroll(id="conversation"),
            Input(
                placeholder="Message, /<skill-command>, or /help",
                id="chat_input",
            ),
            Static("", id="skill-command-hints"),
            Horizontal(
                Button("Send", variant="primary", id="send_message"),
                Button("Stop", id="break_loop"),
                Button("Home", id="home"),
                Button("Chats", id="open_chats"),
                Button("Settings", id="open_settings"),
                Button("Exit", id="exit_chat"),
                id="chat_controls",
            ),
            Horizontal(
                Button("Run command", variant="warning", id="confirm_command"),
                Button("Cancel command", id="decline_command"),
                id="command_controls",
            ),
            id="chat_layout",
        )

    def on_mount(self) -> None:
        self._resize_actions()
        cron_scheduler.set_executor(lambda job: run_scheduled_prompt(self.config, job))
        self.query_one("#command_controls").display = False
        self._update_break_loop_visibility()
        if len(self.messages) == 1:
            self._write("LOA is ready. Type /help to see available commands.")
            self._save_chat()
        else:
            self._render_history()
        self._update_skill_command_hints("")
        if self.pending_action is not None:
            self._show_pending_action(self.pending_action)

    def on_resize(self, event: Resize) -> None:
        self._resize_actions()

    def _resize_actions(self) -> None:
        _resize_menu(self, "chat_controls", {
            "send_message": ("Send", "[>]"),
            "break_loop": ("Stop", "[!]"),
            "home": ("Home", "[H]"),
            "open_chats": ("Chats", "[C]"),
            "open_settings": ("Settings", "[S]"),
            "exit_chat": ("Exit", "[X]"),
        }, self.config.get("menu_icons", False) or self.size.width < 110)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "chat_input":
            self._handle_input(event.value)

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "chat_input":
            self._update_skill_command_hints(event.value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "send_message":
            chat_input = self.query_one("#chat_input", Input)
            self._handle_input(chat_input.value)
        elif event.button.id == "open_settings":
            self._open_settings()
        elif event.button.id == "open_chats":
            self.app.push_screen(ChatManagerScreen(hidden=self.session["hidden"]))
        elif event.button.id == "home":
            self._go_home()
        elif event.button.id == "exit_chat":
            self.app.exit()
        elif event.button.id == "confirm_command":
            self._confirm_action()
        elif event.button.id == "decline_command":
            self._cancel_pending_action()
        elif event.button.id == "break_loop":
            self._break_loop()

    def _handle_input(self, raw_text: str) -> None:
        text = raw_text.strip()
        if not text or self.busy or self.pending_action is not None:
            return

        chat_input = self.query_one("#chat_input", Input)
        chat_input.value = ""
        self._write(f"You: {text}")

        if text.lower() in {"/exit", "/quit", "exit", "quit"}:
            self.app.exit()
            return
        if text.lower() == "/settings":
            self._open_settings()
            return
        if text.lower() == "/home":
            self._go_home()
            return
        if text.lower() == "/chats":
            self.app.push_screen(ChatManagerScreen(hidden=self.session["hidden"]))
            return
        if text.lower() == "/mcp":
            self._write("Manage MCP servers in Settings > MCP Servers.")
            return
        if text.lower().startswith("/mcp "):
            self._handle_mcp_command(text)
            return
        if text.lower() == "/skills" or text.lower().startswith("/skills "):
            self._handle_skills_command(text)
            return
        if text.lower() == "/new":
            self.load_session(new_chat_session())
            self._save_chat()
            return
        if text.lower() == "/help":
            self._write(
                "Commands:\n"
                "/settings - edit and save assistant settings\n"
                "/chats - open the saved chat manager\n"
                "/mcp [name on|off|reload] - show or manage MCP servers\n"
                "/skills [name on|off|reload] - list or manage user skills\n"
                "/new - start a new chat\n"
                "/home - return to the start screen\n"
                "/exit - close LOA\n"
                "Ask LOA to search the web when you need online information."
            )
            return

        try:
            skill = resolve_skill_command(text, self.config.get("skill_states", {}))
        except (OSError, RuntimeError, ValueError) as error:
            self._write(str(error))
            return
        clear_command_only_skill_context(self.messages)
        if skill is not None:
            activate_skill_command(self.messages, skill)

        self.messages.append({"role": "user", "content": text})
        self._save_chat()
        self._set_busy(True)
        self._start_assistant_request()

    def _update_skill_command_hints(self, value: str) -> None:
        typed = value.strip()
        if not typed.startswith("/"):
            self.query_one("#skill-command-hints", Static).update("")
            return
        query = typed.split(maxsplit=1)[0].casefold()
        matches = [
            command for command in self.skill_commands
            if command.split(" ", 1)[0].casefold().startswith(query)
        ]
        if matches:
            hint = "Skill commands: " + ", ".join(matches)
        else:
            hint = "No matching skill commands."
        self.query_one("#skill-command-hints", Static).update(hint)

    def _start_assistant_request(self) -> None:
        self._refresh_system_prompt()
        snapshot = [message.copy() for message in self.messages]
        self.operation_id += 1
        operation_id = self.operation_id
        cancellation = AgentCancellation()
        self.current_cancellation = cancellation
        self._begin_streaming_assistant()
        self.app.run_worker(
            partial(
                self._request_assistant,
                snapshot,
                self.session["id"],
                cancellation,
                operation_id,
            ),
            thread=True,
            name="assistant-request",
        )

    def _request_assistant(
        self,
        messages: list[ChatMessage],
        active_chat_id: str,
        cancellation: AgentCancellation,
        operation_id: int,
    ) -> None:
        try:
            def on_token(chunk: str) -> None:
                self.app.call_from_thread(
                    self._append_assistant_token,
                    chunk,
                    operation_id,
                )

            reply = get_assistant_reply(
                self.config,
                messages,
                active_chat_id=active_chat_id,
                cancellation=cancellation,
                on_token=on_token,
            )
        except AgentCancelled:
            self.app.call_from_thread(self._assistant_canceled, operation_id)
            return
        except (
            ollama.ResponseError,
            httpx.HTTPError,
            DDGSException,
            OSError,
            RuntimeError,
            ValueError,
        ) as error:
            self.app.call_from_thread(
                self._show_error,
                "Could not complete the request: "
                f"{format_ollama_error(error, self.config.get('ollama_host') or DEFAULT_OLLAMA_HOST)}",
                operation_id,
            )
            return
        self.app.call_from_thread(self._show_reply, reply, operation_id)

    def _show_reply(self, reply: AssistantReply, operation_id: int) -> None:
        if operation_id != self.operation_id:
            return
        self.current_cancellation = None
        self._set_busy(False)
        answer = sanitize_tool_content(reply["text"])
        self.messages = reply["history"]
        for task in reply["tasks"]:
            if task["label"] == "Generated image":
                self._write(f"Generated image\n{task['details']}")
            else:
                self._add_collapsible(task["label"], task["details"])
        if reply["sources"]:
            assistant = next(
                (message for message in reversed(self.messages) if message.get("role") == "assistant"),
                None,
            )
            if assistant is not None:
                assistant.setdefault("ui", {})["sources"] = reply["sources"]
        if answer:
            self._finish_streaming_assistant(answer)
        else:
            self._finish_streaming_assistant("")

        action = reply["action"]
        if action is not None:
            self.pending_action = action
            self._show_pending_action(action)
        else:
            self.pending_action = None
            self.query_one("#command_controls").display = False
            self.query_one("#chat_controls").display = True
            self.query_one("#chat_input", Input).disabled = False
        self.query_one("#status", Label).update(
            "Request approval required." if action is not None else "Ready"
        )
        self._save_chat()

    def _show_pending_action(self, action: ChatMessage) -> None:
        self._write(
            f"Pending {action['type']}:\n{action_details(action)}\n"
            "Review the details, then choose Run or Cancel."
        )
        self.query_one("#confirm_command", Button).label = "Run"
        self.query_one("#decline_command", Button).label = "Cancel"
        self.query_one("#command_controls").display = True
        self.query_one("#chat_input", Input).disabled = True
        self._update_break_loop_visibility()

    def _show_error(self, message: str, operation_id: int) -> None:
        if operation_id != self.operation_id:
            return
        self.current_cancellation = None
        self._close_streaming_assistant()
        self._set_busy(False)
        self._write(message)
        self.query_one("#command_controls").display = False
        self.query_one("#chat_controls").display = True
        self.query_one("#chat_input", Input).disabled = False
        self._save_chat()

    def _assistant_canceled(self, operation_id: int) -> None:
        if operation_id != self.operation_id:
            return
        self.current_cancellation = None
        self._break_loop()

    def _confirm_action(self) -> None:
        action = self.pending_action
        if action is None:
            return
        self.query_one("#command_controls").display = False
        self._set_busy(True)
        self.operation_id += 1
        operation_id = self.operation_id
        cancellation = AgentCancellation()
        self.current_cancellation = cancellation
        self.query_one("#status", Label).update("Running approved action...")
        self.app.run_worker(
            partial(self._action_worker, action, cancellation, operation_id),
            thread=True,
            name="approved-action",
        )

    def _action_worker(
        self,
        action: ChatMessage,
        cancellation: AgentCancellation,
        operation_id: int,
    ) -> None:
        try:
            output = execute_approved_action(action, cancellation)
        except AgentCancelled:
            self.app.call_from_thread(self._assistant_canceled, operation_id)
            return
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as error:
            output, _ = wrap_untrusted_tool_output(
                str(action.get("tool_name") or action.get("type") or "action"),
                f"Action execution failed: {error}",
            )
        self.app.call_from_thread(self._finish_action, output, operation_id)

    def _finish_action(self, output: str, operation_id: int) -> None:
        if operation_id != self.operation_id:
            return
        self.current_cancellation = None
        action = self.pending_action
        if action is None:
            return
        self.pending_action = None
        task = action_task(action, output)
        details = task["details"]
        self.messages.append(
            {
                "role": "tool",
                "tool_name": str(action["tool_name"]),
                "content": output,
                **tool_output_security_metadata(output),
                "ui": {
                    "type": "action",
                    "summary": task["label"],
                    "details": details,
                },
            }
        )
        self._add_collapsible(task["label"], details)
        self.query_one("#command_controls").display = False
        self.query_one("#confirm_command", Button).label = "Run"
        self.query_one("#decline_command", Button).label = "Cancel"
        self._save_chat()
        self._set_busy(True)
        self._start_assistant_request()

    def _cancel_pending_action(self) -> None:
        action = self.pending_action
        if action is None:
            return
        self._append_canceled_action(action)
        self.pending_action = None
        self.query_one("#command_controls").display = False
        self.query_one("#chat_controls").display = True
        self.query_one("#confirm_command", Button).label = "Run"
        self.query_one("#decline_command", Button).label = "Cancel"
        self.query_one("#chat_input", Input).disabled = False
        self.query_one("#status", Label).update("Request canceled by user")
        self._update_break_loop_visibility()
        self._save_chat()

    def _append_canceled_action(self, action: ChatMessage) -> None:
        task = action_task(action, CANCELED_ACTION_RESPONSE)
        self.messages.append(
            {
                "role": "tool",
                "tool_name": str(action.get("tool_name") or action.get("type") or "action"),
                "content": CANCELED_ACTION_RESPONSE,
                "ui": {
                    "type": "action",
                    "summary": "Request canceled by user",
                    "details": task["details"],
                },
            }
        )
        self._add_collapsible("Request canceled by user", task["details"])

    def _break_loop(self) -> None:
        if self.current_cancellation is not None:
            self.current_cancellation.cancel()
            self.current_cancellation = None
        self._close_streaming_assistant()
        self.operation_id += 1
        action = self.pending_action
        if action is not None:
            self._append_canceled_action(action)
            self.pending_action = None
        self.messages.append({"role": "user", "content": BREAK_LOOP_MESSAGE})
        self._write(f"You: {BREAK_LOOP_MESSAGE}")
        self.query_one("#command_controls").display = False
        self.query_one("#chat_controls").display = True
        self.query_one("#confirm_command", Button).label = "Run"
        self.query_one("#decline_command", Button).label = "Cancel"
        self.query_one("#chat_input", Input).disabled = False
        self._set_busy(False)
        self.query_one("#status", Label).update(
            "Loop stopped - waiting for user input"
        )
        self._save_chat()

    def load_session(self, session: ChatSession) -> None:
        """Switch this screen to a saved or newly created chat."""
        if session["archived"]:
            raise ValueError("Archived chats are read-only.")
        self.session = session
        self.messages = [message.copy() for message in session["messages"]]
        self.pending_action = restore_pending_action(self.messages, self.session["id"])
        if not self.messages:
            self.messages.append(
                {"role": "system", "content": self._system_prompt()}
            )
        else:
            self._refresh_system_prompt()
        self.query_one("#conversation", VerticalScroll).remove_children()
        self._render_history()
        if len(self.messages) == 1:
            self._write("LOA is ready. Type /help to see available commands.")
        self._set_busy(False)
        if self.pending_action is not None:
            self._show_pending_action(self.pending_action)

    def _system_prompt(self) -> str:
        return build_system_prompt(
            self.session["id"],
            self.config.get("skill_states", {}),
            mcp_servers=self.config.get("mcp_servers", []),
        )

    def _handle_skills_command(self, text: str) -> None:
        parts = text.split()
        try:
            if len(parts) == 1:
                skills = list_user_skills(self.config.get("skill_states", {}))
                summary = "\n".join(
                    f"{skill['name']} {skill['command']}: "
                    f"{'enabled' if skill['enabled'] else 'disabled'}"
                    for skill in skills
                ) or "No user skills installed."
                self._write(summary)
                return
            if len(parts) == 2 and parts[1].casefold() == "reload":
                reload_skill_modules()
                configure_runtime_tools(self.config)
                self._refresh_skill_commands()
                self._write("Skills reloaded.")
                return
            if len(parts) == 3 and parts[2].casefold() in {"on", "off"}:
                skill_name = parts[1]
                if not any(
                    skill["name"] == skill_name
                    for skill in list_user_skills()
                ):
                    self._write(f"Skill not found: {skill_name}")
                    return
                skill_states = dict(self.config.get("skill_states", {}))
                skill_states[skill_name] = parts[2].casefold() == "on"
                self.config["skill_states"] = skill_states
                save_config(self.config)
                reload_skill_modules()
                configure_runtime_tools(self.config)
                self._refresh_skill_commands()
                self._refresh_system_prompt()
                self._save_chat()
                self._write(f"{skill_name} {'enabled' if skill_states[skill_name] else 'disabled'}.")
                return
            self._write("Usage: /skills [name on|off|reload]")
        except (OSError, RuntimeError, ValueError) as error:
            self._write(f"Could not manage skills: {error}")

    def _handle_mcp_command(self, text: str) -> None:
        parts = text.split()
        try:
            if len(parts) == 2 and parts[1].casefold() == "reload":
                configure_runtime_tools(self.config, force_mcp_reload=True)
                self._write("MCP servers reloaded.")
                return
            if len(parts) == 3 and parts[2].casefold() in {"on", "off"}:
                server = next(
                    (
                        item
                        for item in self.config.get("mcp_servers", [])
                        if item.get("name") == parts[1]
                    ),
                    None,
                )
                if server is None:
                    self._write(f"MCP server not found: {parts[1]}")
                    return
                server["enabled"] = parts[2].casefold() == "on"
                save_config(self.config)
                configure_runtime_tools(
                    self.config,
                    force_mcp_reload=True,
                )
                self._write(f"MCP server {parts[1]} updated.")
                return
            self._write("Usage: /mcp [name on|off|reload]")
        except (OSError, RuntimeError, ValueError) as error:
            self._write(f"Could not manage MCP servers: {error}")

    def _refresh_system_prompt(self) -> None:
        if self.messages and self.messages[0].get("role") == "system":
            self.messages[0]["content"] = self._system_prompt()
        else:
            self.messages.insert(
                0,
                {"role": "system", "content": self._system_prompt()},
            )

    def _save_chat(self) -> None:
        self.session["messages"] = [message.copy() for message in self.messages]
        try:
            save_chat_session(self.session)
        except (OSError, RuntimeError, ValueError) as error:
            self._write(f"Could not save chat: {error}")

    def _render_history(self) -> None:
        for message in self.messages:
            role = message.get("role")
            if role == "assistant" and message.get("tool_calls"):
                continue
            if role == "user":
                self._write(f"You: {message.get('content', '')}")
            elif role == "assistant":
                content = sanitize_tool_content(str(message.get("content") or ""))
                if content:
                    self._write_assistant(content)
            elif role == "tool":
                ui = message.get("ui")
                if isinstance(ui, dict):
                    if ui.get("type") == "image":
                        self._write_image_summary(ui)
                    else:
                        self._add_collapsible(
                            str(ui.get("summary", "Completed tool")),
                            str(ui.get("details", message.get("content", ""))),
                        )

    def _write_image_summary(self, ui: dict[str, object]) -> None:
        filename = str(ui.get("filename", ""))
        image_path = (
            Path.home() / ".loa" / "generated_images" / filename
            if re.fullmatch(r"[a-f0-9]{32}\.png", filename)
            else "unavailable"
        )
        self._write(
            "Generated image\n"
            f"Saved file: {image_path}\n"
            f"Provider: {ui.get('provider', 'unknown')}\n"
            f"Prompt: {ui.get('prompt', '')}"
        )

    def _add_collapsible(self, summary: str, details: str) -> None:
        title = summary if summary.startswith("TASK:") else f"TASK: {summary}"
        self.query_one("#conversation", VerticalScroll).mount(
            Collapsible(
                Static(details, markup=False),
                title=title,
                collapsed=True,
            )
        )
        self.query_one("#conversation", VerticalScroll).scroll_end(animate=False)

    def _open_settings(self) -> None:
        if self.busy:
            self._write("Wait for the current operation to finish before opening settings.")
            return
        if isinstance(self.app, LoaApp):
            self.app.push_screen(SettingsScreen(self.config))

    def _go_home(self) -> None:
        if self.busy or self.pending_action is not None:
            self._write("Finish or cancel the pending action before returning Home.")
            return
        self.app.pop_screen()
        if isinstance(self.app.screen, StartScreen):
            self.app.screen.refresh_sessions()

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.query_one("#chat_input", Input).disabled = busy
        self.query_one("#send_message", Button).disabled = busy
        self._update_break_loop_visibility()

    def _update_break_loop_visibility(self) -> None:
        button = self.query_one("#break_loop", Button)
        button.display = self.busy or self.pending_action is not None

    def _write(self, text: str) -> None:
        self.query_one("#conversation", VerticalScroll).mount(
            Static(text, markup=False)
        )
        self.query_one("#conversation", VerticalScroll).scroll_end(animate=False)

    def _write_assistant(self, text: str) -> None:
        from rich.markdown import Markdown

        conversation = self.query_one("#conversation", VerticalScroll)
        conversation.mount(
            Static(f"{self.config['name']}:", markup=False),
            Static(Markdown(text)),
        )
        conversation.scroll_end(animate=False)

    def _begin_streaming_assistant(self) -> None:
        self._close_streaming_assistant()
        conversation = self.query_one("#conversation", VerticalScroll)
        author = Static(f"{self.config['name']}:", markup=False)
        content = Static("", markup=False)
        content.add_class("streaming")
        conversation.mount(author, content)
        conversation.scroll_end(animate=False)
        self._streaming_assistant_author = author
        self._streaming_assistant_widget = content
        self._streaming_assistant_text = ""

    def _append_assistant_token(self, chunk: str, operation_id: int) -> None:
        if (
            operation_id != self.operation_id
            or self._streaming_assistant_widget is None
        ):
            return
        self._streaming_assistant_text += chunk
        self._streaming_assistant_widget.update(self._streaming_assistant_text)
        self.query_one("#conversation", VerticalScroll).scroll_end(animate=False)

    def _finish_streaming_assistant(self, text: str) -> None:
        from rich.markdown import Markdown

        widget = self._streaming_assistant_widget
        author = self._streaming_assistant_author
        if widget is None:
            if text:
                self._write_assistant(text)
            return
        widget.remove_class("streaming")
        if text:
            widget.update(Markdown(text))
        else:
            widget.remove()
            if author is not None:
                author.remove()
        self.query_one("#conversation", VerticalScroll).scroll_end(animate=False)
        self._streaming_assistant_widget = None
        self._streaming_assistant_author = None
        self._streaming_assistant_text = ""

    def _close_streaming_assistant(self) -> None:
        widget = self._streaming_assistant_widget
        author = self._streaming_assistant_author
        if widget is not None:
            if self._streaming_assistant_text:
                widget.remove_class("streaming")
            else:
                widget.remove()
                if author is not None:
                    author.remove()
        self._streaming_assistant_widget = None
        self._streaming_assistant_author = None
        self._streaming_assistant_text = ""


class LoaApp(App[None]):
    """Application that persists setup and hosts the chat interface."""

    ENABLE_COMMAND_PALETTE = False

    CSS = """
    #settings-scroll {
        height: 1fr;
        min-height: 1;
    }
    #form-container {
        height: 1fr;
        min-height: 1;
        padding: 1 1;
        background: $background-lighten-1;
        border: solid $accent;
        margin: 0 1;
    }
    #settings-layout {
        height: 1fr;
        min-height: 1;
    }
    #settings-tabs {
        height: 1fr;
        min-height: 1;
        border: solid $panel;
        padding: 0 1;
    }
    TabPane {
        height: 1fr;
        padding: 0;
    }
    .settings-tab-scroll {
        height: 1fr;
        min-height: 1;
        padding: 1;
    }
    #brain_entries, #cron_jobs {
        height: 10;
        border: solid $panel;
    }
    #about-me-settings TextArea, #cron-settings TextArea {
        height: 5;
    }
    #confirmation-container {
        width: 80%;
        height: auto;
        padding: 1 2;
        background: $surface;
        border: solid $warning;
    }
    #confirmation_message {
        height: auto;
        margin-bottom: 1;
    }
    #chat-manager-container {
        width: 90%;
        height: 85%;
        padding: 1 2;
        background: $surface;
        border: solid $accent;
    }
    #saved_chats {
        height: 1fr;
        border: solid $panel;
    }
    #conversation Collapsible {
        margin-bottom: 1;
    }
    .title {
        text-style: bold;
        color: $accent;
        margin-bottom: 1;
    }
    Label {
        margin-top: 1;
    }
    ToggleButton {
        border: round $panel;
        padding: 0 1;
        background: $surface;
    }
    ToggleButton > .toggle--button {
        color: $foreground;
        background: $panel;
    }
    ToggleButton.-on > .toggle--button {
        color: $background;
        background: $accent;
    }
    ToggleButton:focus {
        border: round $accent;
    }
    Select {
        color: $foreground;
    }
    Select > SelectCurrent {
        border: round $panel;
        background: $surface;
    }
    Select:focus > SelectCurrent {
        border: round $accent;
        background: $surface;
    }
    Select > SelectOverlay {
        border: round $accent;
        background: $surface;
    }
    TextArea {
        height: 8;
        border: solid $panel;
    }
    .buttons {
        margin-top: 0;
        align: center middle;
    }
    #settings-actions {
        height: auto;
        min-height: 3;
    }
    #settings_error {
        height: auto;
        margin: 0;
    }
    Button {
        margin: 0 1;
    }
    .compact-menu Button {
        min-width: 5;
        width: auto;
        margin: 0 1;
    }
    #chat_layout {
        height: 1fr;
        padding: 0 1;
    }
    #home_layout {
        height: 1fr;
        padding: 1 2;
    }
    #home_subtitle {
        height: auto;
        margin-bottom: 1;
    }
    #home_recent_chats {
        height: 1fr;
        min-height: 3;
        border: solid $panel;
    }
    .home-chat-choice {
        width: 1fr;
        height: auto;
        content-align: left middle;
        margin: 0 0 1 0;
    }
    #status {
        height: 1;
        margin-bottom: 1;
    }
    #conversation {
        height: 1fr;
        border: round $panel;
        padding: 0 1;
    }
    #chat_input {
        margin-top: 1;
    }
    #chat_controls, #command_controls {
        height: 3;
        align: right middle;
    }
    """

    def __init__(self, config: AssistantConfig | None = None) -> None:
        super().__init__()
        self.config = config

    def on_mount(self) -> None:
        self.register_theme(LOA_THEME)
        self.theme = LOA_THEME.name
        cron_scheduler.set_executor(
            lambda job: run_scheduled_prompt(self.config or default_config(), job)
        )
        if self.config is None:
            self.push_screen(SettingsScreen(default_config(), initial_setup=True))
        else:
            self.push_screen(StartScreen(self.config))

    def apply_settings(self, config: AssistantConfig, initial_setup: bool) -> None:
        """Activate saved settings and transition to or update the chat screen."""
        self.config = config
        if not initial_setup and self.screen_stack:
            for screen in self.screen_stack:
                if isinstance(screen, ChatScreen):
                    screen.config = config
                    screen._refresh_skill_commands()
                    screen._resize_actions()
                    screen._refresh_system_prompt()
                    screen._save_chat()
                    screen.query_one("#status", Label).update(
                        f"{config['name']} | {config['model']}"
                    )
                elif isinstance(screen, StartScreen):
                    screen.config = config
                    screen._resize_actions()

        self.pop_screen()
        if initial_setup:
            self.push_screen(StartScreen(config))

    def refresh_chat_context(self) -> None:
        for screen in self.screen_stack:
            if isinstance(screen, ChatScreen):
                screen._refresh_skill_commands()
                screen._refresh_system_prompt()
                screen._save_chat()
