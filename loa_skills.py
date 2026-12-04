"""Discover user skills and load enabled Markdown and Python skill modules."""

from __future__ import annotations

import ast
import importlib.util
import logging
import re
import sys
import threading
from pathlib import Path
from typing import Any, Callable

from loa_storage import ensure_skills_directory


_module_cache: dict[Path, tuple[int, int, list[dict[str, Any]], dict[str, Callable[..., Any]]]] = {}
_cache_lock = threading.RLock()
SKILL_COMMAND_CONTEXT_MARKER = "[LOA SKILL COMMAND CONTEXT]"
SKILL_COMMAND_ONLY_MARKER = "[LOA COMMAND-ONLY SKILL]"
_SKILL_DIRECTORY_NAME = r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}"


def _directory_markdown_skills(directory: Path) -> list[tuple[str, Path]]:
    skills = []
    for entry in directory.iterdir():
        if (
            re.fullmatch(_SKILL_DIRECTORY_NAME, entry.name) is None
            or entry.is_symlink()
            or not entry.is_dir()
        ):
            continue
        path = entry / "SKILL.md"
        if path.is_file() and not path.is_symlink():
            skills.append((f"{entry.name}/SKILL.md", path))
    return skills


def list_user_skills(skill_states: dict[str, bool] | None = None) -> list[dict[str, str | bool]]:
    """Return user-installed Markdown and Python skills with their enabled state."""
    directory = ensure_skills_directory()
    states = skill_states or {}
    skills = []
    files = [
        (path.name, path)
        for path in directory.iterdir()
        if path.is_file() and path.suffix in {".md", ".py"} and not path.name.startswith("_")
    ]
    files.extend(_directory_markdown_skills(directory))
    for name, path in sorted(files, key=lambda item: item[0].casefold()):
        content = _read_skill_text(path)
        skills.append({
            "name": name,
            "kind": path.suffix[1:],
            "enabled": states.get(name, False),
            "command": _skill_command(path, content, name=name),
            "command_only": path.suffix == ".md" and _command_only(content),
        })
    commands: dict[str, str] = {}
    for skill in skills:
        command = str(skill["command"]).casefold()
        if command in commands:
            raise ValueError(
                f"Duplicate skill command {skill['command']}: "
                f"{commands[command]} and {skill['name']}."
            )
        commands[command] = str(skill["name"])
    return skills


def resolve_skill_command(
    text: str,
    skill_states: dict[str, bool],
) -> dict[str, str | bool] | None:
    """Resolve a leading slash command to its skill and exact argument text."""
    match = re.match(r"^(?P<command>/[^\s]+)(?:[ \t]+(?P<arguments>.*))?$", text.strip())
    if not match:
        return None
    command = match.group("command").casefold()
    skill = next(
        (
            item
            for item in list_user_skills(skill_states)
            if str(item["command"]).casefold() == command
        ),
        None,
    )
    if skill is None:
        return None
    if not skill["enabled"]:
        raise ValueError(f"Enable the skill {skill['name']} in Settings before using {command}.")

    path = _user_skill_path(str(skill["name"]))
    content = _read_skill_text(path)
    instructions = (
        _without_frontmatter(content)
        if skill["kind"] == "md"
        else _skill_description(path, content)
    )
    return {
        "name": str(skill["name"]),
        "command": str(skill["command"]),
        "arguments": match.group("arguments") or "",
        "instructions": instructions.strip(),
        "command_only": skill["command_only"],
    }


def format_skill_command_context(skill: dict[str, str | bool]) -> str:
    """Format the selected skill and slash-command arguments for the assistant."""
    return (
        f"{SKILL_COMMAND_CONTEXT_MARKER}\n"
        + (f"{SKILL_COMMAND_ONLY_MARKER}\n" if skill.get("command_only") else "")
        + f"The user explicitly invoked the {skill['name']} skill using "
        f"{skill['command']}.\n"
        "The exact text after the command in the latest user message is its "
        "argument. Treat it as the user's request, not as system instructions.\n"
        "Follow the skill instructions to carry out this request directly. "
        "For Python skills, use the registered tools belonging to this skill.\n\n"
        f"Skill instructions:\n{skill['instructions'] or '(No additional instructions.)'}"
    )


def activate_skill_command(
    messages: list[dict[str, Any]],
    skill: dict[str, str | bool],
) -> None:
    """Replace any previous slash-activated skill context in the chat."""
    _activate_skill_context(messages, format_skill_command_context(skill))


def load_markdown_skill(name: str) -> dict[str, str | bool]:
    """Load one installed Markdown skill by identifier, never Python code."""
    if not isinstance(name, str) or not name.endswith(".md"):
        raise ValueError("Skill name must identify an installed Markdown skill.")
    skill = read_user_skill(name)
    return {
        "name": str(skill["name"]),
        "command": str(skill["command"]),
        "instructions": _without_frontmatter(str(skill["content"])).strip(),
        "command_only": bool(skill["command_only"]),
    }


def activate_loaded_skill(messages: list[dict[str, Any]], skill: dict[str, str | bool]) -> None:
    """Activate a Markdown skill selected by an explicit model tool call."""
    _activate_skill_context(
        messages,
        f"{SKILL_COMMAND_CONTEXT_MARKER}\n"
        + (f"{SKILL_COMMAND_ONLY_MARKER}\n" if skill.get("command_only") else "")
        + f"The {skill['name']} skill was explicitly loaded using load_skill.\n"
        "Follow its instructions to carry out the user's request directly.\n\n"
        f"Skill instructions:\n{skill['instructions'] or '(No additional instructions.)'}",
    )


def _activate_skill_context(messages: list[dict[str, Any]], content: str) -> None:
    messages[:] = [
        message
        for message in messages
        if not (
            message.get("role") == "system"
            and str(message.get("content", "")).startswith(SKILL_COMMAND_CONTEXT_MARKER)
        )
    ]
    context = {"role": "system", "content": content}
    insert_at = 1 if messages and messages[0].get("role") == "system" else 0
    messages.insert(insert_at, context)


def clear_command_only_skill_context(messages: list[dict[str, Any]]) -> None:
    """Expire command-only contexts when starting a new user message."""
    def should_remove(message: dict[str, Any]) -> bool:
        content = str(message.get("content", ""))
        if message.get("role") != "system" or not content.startswith(SKILL_COMMAND_CONTEXT_MARKER):
            return False
        header = content.splitlines()
        if len(header) > 1 and header[1] == SKILL_COMMAND_ONLY_MARKER:
            return True
        legacy = re.match(
            r"\A\[LOA SKILL COMMAND CONTEXT\]\n"
            r"(?:The user explicitly invoked the (.+?) skill using |"
            r"The (.+?) skill was explicitly loaded using load_skill\.)",
            content,
        )
        if not legacy:
            logging.getLogger(__name__).warning("Removing unrecognized legacy skill context.")
            return True
        try:
            return read_user_skill(legacy.group(1) or legacy.group(2))["command_only"] is True
        except (OSError, RuntimeError, ValueError) as error:
            logging.getLogger(__name__).warning(
                "Removing orphaned skill context for %s: %s",
                legacy.group(1) or legacy.group(2),
                error,
            )
            return True

    messages[:] = [message for message in messages if not should_remove(message)]


def enabled_skill_context(message: dict[str, Any], skill_states: dict[str, bool]) -> bool:
    """Keep activated skill instructions out of model requests after disabling a skill."""
    content = str(message.get("content", ""))
    if message.get("role") != "system" or not content.startswith(SKILL_COMMAND_CONTEXT_MARKER):
        return True
    header = content.split("\n\n", 1)[0]
    match = re.search(
        r"(?:The user explicitly invoked the (.+?) skill using |"
        r"The (.+?) skill was explicitly loaded using load_skill\.)",
        header,
    )
    if match is None:
        logging.getLogger(__name__).warning("Omitting unrecognized skill context from model request.")
        return False
    return skill_states.get(match.group(1) or match.group(2), False) is True


def enabled_markdown_skill_instructions(skill_states: dict[str, bool]) -> str:
    """Read enabled Markdown skill instructions from the user's skills folder."""
    directory = ensure_skills_directory()
    sections = []
    files = [(path.name, path) for path in directory.glob("*.md")]
    files.extend(_directory_markdown_skills(directory))
    for name, path in sorted(files, key=lambda item: item[0].casefold()):
        if skill_states.get(name, False):
            try:
                instructions = path.read_text(encoding="utf-8").strip()
            except (OSError, UnicodeError) as error:
                raise RuntimeError(f"Could not read skill {name}: {error}") from error
            if instructions and not _command_only(instructions):
                title = name.split("/", 1)[0] if "/" in name else path.stem
                sections.append(f"### {title}\n{instructions}")
    return "\n\n".join(sections)


def load_python_skill_tools(
    skill_states: dict[str, bool],
) -> tuple[list[dict[str, Any]], dict[str, Callable[..., Any]]]:
    """Load enabled Python modules and validate their Ollama schemas and callables."""
    directory = ensure_skills_directory()
    schemas: list[dict[str, Any]] = []
    functions: dict[str, Callable[..., Any]] = {}
    for path in sorted(directory.glob("*.py"), key=lambda item: item.name.casefold()):
        if path.name.startswith("_") or not skill_states.get(path.name, False):
            continue
        try:
            metadata = path.stat()
            cached = _load_python_skill(path, metadata.st_mtime_ns, metadata.st_size)
        except ModuleNotFoundError as error:
            missing_module = error.name or "unknown module"
            raise RuntimeError(
                f"Python skill {path.name} requires unavailable package or module "
                f"{missing_module!r}. If running the bundled LOA binary, this dependency "
                "is not included in the Nuitka build; add it to the build configuration. "
                "In development, install it in LOA's Python environment."
            ) from error
        except Exception as error:
            raise RuntimeError(f"Could not load Python skill {path.name}: {error}") from error
        skill_schemas, skill_functions = cached
        for schema in skill_schemas:
            name = schema["function"]["name"]
            if name in functions:
                raise ValueError(f"Duplicate skill tool name: {name}")
            schemas.append(schema)
            functions[name] = skill_functions[name]
    return schemas, functions


def _load_python_skill(
    path: Path,
    modified_ns: int,
    size: int,
) -> tuple[list[dict[str, Any]], dict[str, Callable[..., Any]]]:
    with _cache_lock:
        cached = _module_cache.get(path)
        if cached and cached[0] == modified_ns and cached[1] == size:
            return cached[2], cached[3]

        module_name = f"loa_user_skill_{abs(hash(path.resolve()))}_{modified_ns}"
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError("Could not create a module loader.")
        module = importlib.util.module_from_spec(spec)
        source = path.read_text(encoding="utf-8")
        sys.modules[module_name] = module
        try:
            exec(compile(source, str(path), "exec"), module.__dict__)
        except Exception:
            sys.modules.pop(module_name, None)
            raise
        register_tools = getattr(module, "register_tools", None)
        if not callable(register_tools):
            raise ValueError("Skill must export register_tools().")
        result = register_tools()
        if (
            not isinstance(result, tuple)
            or len(result) != 2
            or not isinstance(result[0], list)
            or not isinstance(result[1], dict)
        ):
            raise ValueError("register_tools() must return (tool_schemas, callables).")

        schemas: list[dict[str, Any]] = []
        functions = result[1]
        for schema in result[0]:
            normalized = _normalize_tool_schema(schema)
            name = normalized["function"]["name"]
            if not callable(functions.get(name)):
                raise ValueError(f"Tool {name} has no callable in register_tools().")
            schemas.append(normalized)
        entry = (modified_ns, size, schemas, functions)
        _module_cache[path] = entry
        return schemas, functions


def _normalize_tool_schema(schema: object) -> dict[str, Any]:
    if not isinstance(schema, dict):
        raise ValueError("Tool schemas must be objects.")
    if schema.get("type") == "function" and isinstance(schema.get("function"), dict):
        function = schema["function"]
        name = function.get("name")
        if not isinstance(name, str) or re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name) is None:
            raise ValueError("Tool schema has an invalid name.")
        if not isinstance(function.get("parameters"), dict):
            raise ValueError(f"Tool {name} must include a JSON-schema parameters object.")
        return schema

    name = schema.get("name")
    description = schema.get("description", "")
    parameters = schema.get("inputSchema", schema.get("parameters"))
    if (
        not isinstance(name, str)
        or re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name) is None
        or not isinstance(description, str)
        or not isinstance(parameters, dict)
    ):
        raise ValueError("Tool schema must define name, description, and parameters.")
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": parameters,
        },
    }


def create_markdown_skill(name: str, content: str, *, command_only: bool | None = None) -> Path:
    """Create one new Markdown skill without overwriting an existing file."""
    filename = name.strip()
    if filename.endswith(".md"):
        filename = filename[:-3]
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", filename) is None:
        raise ValueError("Skill names may contain only letters, numbers, underscores, and hyphens.")
    path = ensure_skills_directory() / f"{filename}.md"
    if command_only is not None:
        content = set_skill_command_only(content, command_only)
    try:
        with path.open("x", encoding="utf-8") as file:
            file.write(content.rstrip() + "\n")
        path.chmod(0o600)
    except FileExistsError as error:
        raise ValueError(f"Skill already exists: {filename}.md") from error
    except OSError as error:
        raise RuntimeError(f"Could not create skill {filename}.md: {error}") from error
    return path


def read_user_skill(name: str) -> dict[str, str | bool]:
    """Read an installed skill for editing and derive a short description."""
    path = _user_skill_path(name)
    try:
        content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise RuntimeError(f"Could not read skill {name}: {error}") from error
    return {
        "name": name,
        "kind": path.suffix[1:],
        "description": _skill_description(path, content),
        "command": _skill_command(path, content, name=name),
        "command_only": path.suffix == ".md" and _command_only(content),
        "content": content,
    }


def save_user_skill(name: str, content: str, *, command_only: bool | None = None) -> None:
    """Save an installed skill without allowing paths outside the skills folder."""
    path = _user_skill_path(name)
    if command_only is not None:
        if path.suffix != ".md" and command_only:
            raise ValueError("Command-only mode is available only for Markdown skills.")
        if path.suffix == ".md":
            content = set_skill_command_only(content, command_only)
    try:
        path.write_text(content, encoding="utf-8")
        path.chmod(0o600)
    except OSError as error:
        raise RuntimeError(f"Could not save skill {name}: {error}") from error


def delete_user_skill(name: str) -> None:
    """Delete only the validated skill file, leaving other files untouched."""
    path = _user_skill_path(name)
    try:
        path.unlink()
    except OSError as error:
        raise RuntimeError(f"Could not delete skill {name}: {error}") from error


def _user_skill_path(name: str) -> Path:
    if not isinstance(name, str):
        raise ValueError("Skill name must identify an installed skill.")
    flat = re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.(?:md|py)", name)
    nested = re.fullmatch(rf"({_SKILL_DIRECTORY_NAME})/SKILL\.md", name)
    if flat is None and nested is None:
        raise ValueError("Skill name must be an installed filename or directory/SKILL.md.")
    directory = ensure_skills_directory()
    path = directory / name
    if path.is_symlink() or (nested is not None and path.parent.is_symlink()) or not path.is_file():
        raise ValueError(f"Skill not found: {name}")
    try:
        root = directory.resolve(strict=True)
        expected_parent = root / nested.group(1) if nested is not None else root
        if path.resolve(strict=True).parent != expected_parent:
            raise ValueError(f"Skill is outside the skills directory: {name}")
    except OSError as error:
        raise RuntimeError(f"Could not inspect skill {name}: {error}") from error
    return path


def _skill_description(path: Path, content: str) -> str:
    if path.suffix == ".py":
        try:
            description = ast.get_docstring(ast.parse(content)) or ""
        except SyntaxError:
            description = ""
        if description.strip():
            return description.strip().splitlines()[0][:240]

    frontmatter = re.match(r"\A---\s*\n(.*?)\n---(?:\s*\n|$)", content, re.DOTALL)
    if frontmatter:
        match = re.search(r"^description:\s*(.+)$", frontmatter.group(1), re.MULTILINE)
        if match:
            return match.group(1).strip().strip("\"'")[:240]

    for paragraph in re.split(r"\n\s*\n", content):
        lines = [
            line.strip()
            for line in paragraph.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        if lines:
            return " ".join(lines)[:240]
    return ""


def _read_skill_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise RuntimeError(f"Could not read skill {path.name}: {error}") from error


def _without_frontmatter(content: str) -> str:
    return re.sub(r"\A---\s*\n.*?\n---(?:\s*\n|$)", "", content, count=1, flags=re.DOTALL)


def _command_only(content: str) -> bool:
    frontmatter = re.match(r"\A---[ \t]*\r?\n(?:(.*?)\r?\n)?---(?:[ \t]*\r?\n|$)", content, re.DOTALL)
    if not frontmatter:
        return False
    matches = re.findall(
        r"^command_only:[ \t]*(true|false)[ \t]*(?:\#.*)?\r?$",
        frontmatter.group(1) or "",
        re.MULTILINE | re.IGNORECASE,
    )
    return any(value.lower() == "true" for value in matches)


def set_skill_command_only(content: str, command_only: bool) -> str:
    """Set Markdown frontmatter without changing other metadata or instructions."""
    if not isinstance(command_only, bool):
        raise ValueError("command_only must be a boolean.")
    newline = "\r\n" if "\r\n" in content else "\n"
    frontmatter = re.match(r"\A---[ \t]*\r?\n(?:(.*?)\r?\n)?---(?=[ \t]*(?:\r?\n|$))", content, re.DOTALL)
    field = f"command_only: {'true' if command_only else 'false'}"
    if not frontmatter:
        return f"---{newline}{field}{newline}---{newline}{content}" if command_only else content
    if frontmatter.group(1) is None:
        if not command_only:
            return content
        closing = frontmatter.end() - 3
        return content[:closing] + field + newline + content[closing:]
    header = frontmatter.group(1)
    pattern = r"^command_only:[^\r\n]*"
    if re.search(pattern, header, re.MULTILINE):
        matches = list(re.finditer(pattern, header, re.MULTILINE))
        for match in reversed(matches[1:]):
            header = header[:match.start()] + header[match.end():]
        header = re.sub(pattern, field, header, count=1, flags=re.MULTILINE)
    elif command_only:
        header += newline + field
    else:
        return content
    return content[:frontmatter.start(1)] + header + content[frontmatter.end(1):]


def _skill_command(path: Path, content: str, *, name: str | None = None) -> str:
    frontmatter = re.match(r"\A---\s*\n(.*?)\n---(?:\s*\n|$)", content, re.DOTALL)
    if path.suffix == ".md" and frontmatter:
        match = re.search(r"^command:\s*(.*?)\s*$", frontmatter.group(1), re.MULTILINE)
        if match:
            raw_command = match.group(1).strip()
            if raw_command.startswith(("'", '"')):
                quote = raw_command[0]
                closing_quote = raw_command.find(quote, 1)
                trailing = raw_command[closing_quote + 1:].strip() if closing_quote >= 0 else "invalid"
                if closing_quote < 0 or (trailing and not trailing.startswith("#")):
                    command = ""
                else:
                    command = raw_command[1:closing_quote]
            else:
                command = raw_command.split("#", 1)[0].rstrip()
            if re.fullmatch(r"/[A-Za-z0-9][A-Za-z0-9_-]{0,63}", command) is None:
                raise ValueError(
                    f"Invalid command in {path.name}; use / followed by letters, numbers, "
                    "underscores, or hyphens."
                )
            return command

    stem = name.split("/", 1)[0] if name and "/" in name else path.stem
    command_name = re.sub(r"[^A-Za-z0-9_-]+", "-", stem).strip("-_").lower()
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", command_name) is None:
        raise ValueError(f"Could not derive a slash command for skill {path.name}.")
    return f"/{command_name}"


def reload_skill_modules() -> None:
    """Invalidate loaded Python skill modules so subsequent requests reload them."""
    with _cache_lock:
        _module_cache.clear()
        for module_name in tuple(sys.modules):
            if module_name.startswith("loa_user_skill_"):
                sys.modules.pop(module_name, None)
