"""Cryptex overlay patching for LOA.

This module loads hash-verified patch overlays from ``~/.loa/cryptex`` on top
of the Nuitka-compiled and code-signed LOA binary. The executable itself is
never modified: patched ``loa_*.py`` modules are imported from the overlay and
patched WebUI files are served by the web server instead of the bundled ones.

Only the Python standard library is imported here. ``bootstrap()`` runs during
``__main__`` startup, before any ``loa_*`` module is imported, so importing one
of those modules here would defeat the purpose of the overlay.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterator
from urllib.parse import urlsplit

CRYPTEX_FORMAT = 1

PATCH_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,64}")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
MODULE_FILE_PATTERN = re.compile(r"loa_[a-z0-9_]+\.py")

WEB_ASSET_NAMES = frozenset(
    {"index.html", "app.js", "style.css", "favicon.ico", "apple-touch-icon.png"}
)

MODULE_DIRECTORY = "py"
WEB_DIRECTORY = "web"
MANIFEST_NAME = "manifest.json"
ACTIVE_STATE_NAME = "active.json"
SOURCES_STATE_NAME = "sources.json"
OFFICIAL_PATCH_SOURCE_ID = "official"
OFFICIAL_PATCH_SOURCE_URL = (
    "https://raw.githubusercontent.com/MexelRobi/LOA/main/patches/index.json"
)

MAX_MANIFEST_BYTES = 256 * 1024
MAX_INDEX_BYTES = 256 * 1024
MAX_PATCH_FILE_BYTES = 2 * 1024 * 1024
MAX_ARCHIVE_BYTES = 8 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 256
REMOTE_TIMEOUT_SECONDS = 10.0

LOCAL_HTTP_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})

_MANAGEMENT_FLAGS = (
    "--patch-status",
    "--apply-patch",
    "--rollback-patch",
    "--status",
    "--web-service-status",
    "--version",
    "-h",
    "--help",
)

ACTIVE_STATES = frozenset({"active", "probation"})

PROTECTED_PATCH_MODULES = frozenset({"loa_cryptex"})


class CryptexError(RuntimeError):
    """A Cryptex operation failed with a stable, user-facing reason code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.detail = message

    def to_dict(self) -> dict[str, Any]:
        return {"error": self.detail, "reason": self.code}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _mkdir_private(path: Path) -> Path:
    """Create ``path`` as a private directory when it does not exist yet."""
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            path.chmod(0o700)
        except OSError:
            pass
    return path


def _read_json_limited(path: Path, limit: int, label: str) -> Any:
    """Read and parse a small JSON document, refusing oversized payloads."""
    try:
        size = path.stat().st_size
    except OSError as error:
        raise CryptexError(label, f"Could not read {path}: {error}") from error
    if size > limit:
        raise CryptexError(label, f"{path} exceeds the {limit} byte limit.")
    try:
        with path.open("rb") as handle:
            raw = handle.read(limit + 1)
    except OSError as error:
        raise CryptexError(label, f"Could not read {path}: {error}") from error
    if len(raw) > limit:
        raise CryptexError(label, f"{path} exceeds the {limit} byte limit.")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CryptexError(label, f"Could not parse {path.name}: {error}") from error


def _atomic_write_json(path: Path, data: Any) -> None:
    """Write JSON atomically with private permissions."""
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    try:
        temporary.write_text(
            json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temporary.chmod(0o600)
        os.replace(temporary, path)
    except OSError as error:
        raise CryptexError("state_write_failed", f"Could not write {path}: {error}") from error
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------


def cryptex_root() -> Path:
    """Return the per-user Cryptex directory below the LOA home folder."""
    return Path.home() / ".loa" / "cryptex"


def patches_directory() -> Path:
    return cryptex_root() / "patches"


def patch_directory(patch_id: str) -> Path:
    """Return the directory of one installed patch after validating its id."""
    return patches_directory() / _require_patch_id(patch_id)


def active_file_path() -> Path:
    return cryptex_root() / ACTIVE_STATE_NAME


def sources_file_path() -> Path:
    return cryptex_root() / SOURCES_STATE_NAME


def staging_directory() -> Path:
    return cryptex_root() / "tmp"


def _require_private_root() -> Path:
    """Prepare the Cryptex root for writing and reject unsafe permissions."""
    root = _mkdir_private(cryptex_root())
    try:
        info = root.stat()
    except OSError as error:
        raise CryptexError(
            "insecure_directory", f"Could not inspect {root}: {error}"
        ) from error
    if info.st_uid != os.getuid():
        raise CryptexError(
            "insecure_directory", f"{root} is owned by another user."
        )
    if info.st_mode & 0o022:
        raise CryptexError(
            "insecure_directory",
            f"{root} is writable by group or others; run: chmod 700 {root}",
        )
    return root


# ---------------------------------------------------------------------------
# Identifier, path and manifest validation
# ---------------------------------------------------------------------------


def _require_patch_id(value: object) -> str:
    if (
        not isinstance(value, str)
        or value in {".", ".."}
        or not PATCH_ID_PATTERN.fullmatch(value)
    ):
        raise CryptexError("path_rejected", f"Invalid patch id: {value!r}")
    return value


def _validate_relative_key(value: object) -> str:
    """Normalise and validate one manifest key such as ``py/loa_web.py``."""
    if not isinstance(value, str) or not value:
        raise CryptexError("path_rejected", f"Invalid patch path: {value!r}")
    if value.startswith(("/", "\\")) or "\\" in value or "\0" in value:
        raise CryptexError("path_rejected", f"Invalid patch path: {value!r}")
    parts = PurePosixPath(value).parts
    if len(parts) != 2 or any(part in {"", ".", ".."} for part in parts):
        raise CryptexError(
            "path_rejected",
            f"Patch path must be py/<module>.py or web/<asset>: {value!r}",
        )
    folder, name = parts
    if folder == MODULE_DIRECTORY:
        if not MODULE_FILE_PATTERN.fullmatch(name):
            raise CryptexError(
                "path_rejected",
                f"Patched modules must be named loa_*.py: {value!r}",
            )
        if name[: -len(".py")] in PROTECTED_PATCH_MODULES:
            raise CryptexError(
                "path_rejected", f"{value!r} cannot be overridden by a patch."
            )
    elif folder == WEB_DIRECTORY:
        if name not in WEB_ASSET_NAMES:
            raise CryptexError(
                "path_rejected", f"Unknown web asset: {value!r}"
            )
    else:
        raise CryptexError(
            "path_rejected", f"Patch paths must start with py/ or web/: {value!r}"
        )
    return f"{folder}/{name}"


def _validate_archive_name(value: str) -> str:
    """Validate one archive member name, allowing a root ``manifest.json``."""
    name = value.replace("\\", "/")
    if name.startswith("./"):
        name = name[2:]
    if "\0" in name or name.startswith("/"):
        raise CryptexError("path_rejected", f"Invalid archive member: {value!r}")
    if name == MANIFEST_NAME:
        return name
    return _validate_relative_key(name)


def _require_sha256(value: object, label: str) -> str:
    if not isinstance(value, str) or not SHA256_PATTERN.fullmatch(value):
        raise CryptexError(
            "manifest_invalid", f"{label} must be a lowercase SHA-256 hex digest."
        )
    return value


def _validate_manifest(data: object, *, expected_patch_id: str | None = None) -> dict[str, Any]:
    """Validate the decoded manifest and return a normalised copy."""
    if not isinstance(data, dict):
        raise CryptexError("manifest_invalid", "manifest.json must contain a JSON object.")
    if data.get("format") != CRYPTEX_FORMAT:
        raise CryptexError(
            "manifest_invalid",
            f"Unsupported manifest format: {data.get('format')!r}",
        )
    patch_id = _require_patch_id(data.get("patch_id"))
    if expected_patch_id is not None and patch_id != expected_patch_id:
        raise CryptexError(
            "manifest_invalid",
            f"manifest.json declares patch {patch_id!r}, expected {expected_patch_id!r}.",
        )
    base_binary_sha256 = _require_sha256(
        data.get("base_binary_sha256"), "base_binary_sha256"
    )
    raw_files = data.get("files")
    if not isinstance(raw_files, dict) or not raw_files:
        raise CryptexError("manifest_invalid", "manifest.json needs a non-empty files map.")
    if len(raw_files) > MAX_ARCHIVE_MEMBERS:
        raise CryptexError(
            "manifest_invalid",
            f"manifest.json lists more than {MAX_ARCHIVE_MEMBERS} files.",
        )
    files: dict[str, str] = {}
    for key, value in raw_files.items():
        relative = _validate_relative_key(key)
        if relative in files:
            raise CryptexError("path_rejected", f"Duplicate manifest entry: {relative}")
        files[relative] = _require_sha256(value, f"files[{relative!r}]")
    description = data.get("description")
    created_at = data.get("created_at")
    return {
        "format": CRYPTEX_FORMAT,
        "patch_id": patch_id,
        "base_binary_sha256": base_binary_sha256,
        "files": dict(sorted(files.items())),
        "description": description if isinstance(description, str) else "",
        "created_at": created_at if isinstance(created_at, str) else "",
    }


def _load_manifest(patch_id: str, base_directory: Path | None = None) -> dict[str, Any]:
    """Load and validate ``manifest.json`` from a patch directory."""
    directory = base_directory if base_directory is not None else patch_directory(patch_id)
    if directory.is_symlink():
        raise CryptexError("path_rejected", f"Refusing symlinked patch directory: {directory}")
    manifest_path = directory / MANIFEST_NAME
    if manifest_path.is_symlink():
        raise CryptexError("path_rejected", f"Refusing symlinked manifest: {manifest_path}")
    if not manifest_path.is_file():
        raise CryptexError("manifest_missing", f"Missing {manifest_path}")
    data = _read_json_limited(manifest_path, MAX_MANIFEST_BYTES, "manifest_invalid")
    return _validate_manifest(
        data,
        expected_patch_id=None if base_directory is not None else patch_id,
    )


def _verify_manifest_files(
    base_directory: Path, manifest: dict[str, Any]
) -> dict[str, Path]:
    """Verify every manifest file by hash and reject paths outside the patch."""
    try:
        root = base_directory.resolve(strict=True)
    except OSError as error:
        raise CryptexError(
            "path_rejected", f"Patch directory is unavailable: {error}"
        ) from error
    verified: dict[str, Path] = {}
    for relative, expected in manifest["files"].items():
        current = base_directory
        for part in relative.split("/"):
            current = current / part
            if current.is_symlink():
                raise CryptexError(
                    "path_rejected", f"Refusing symlinked patch component: {relative}"
                )
        try:
            target = current.resolve(strict=True)
        except OSError as error:
            raise CryptexError(
                "file_missing", f"Missing patch file {relative}: {error}"
            ) from error
        if not _is_relative_to(target, root):
            raise CryptexError(
                "path_rejected", f"Patch file escapes its directory: {relative}"
            )
        if not target.is_file():
            raise CryptexError("file_missing", f"Patch file is not a regular file: {relative}")
        try:
            size = target.stat().st_size
        except OSError as error:
            raise CryptexError("file_missing", f"Could not stat {relative}: {error}") from error
        if size > MAX_PATCH_FILE_BYTES:
            raise CryptexError(
                "file_too_large",
                f"{relative} exceeds the {MAX_PATCH_FILE_BYTES} byte limit.",
            )
        try:
            actual = _sha256_file(target)
        except OSError as error:
            raise CryptexError("file_missing", f"Could not read {relative}: {error}") from error
        if actual != expected:
            raise CryptexError(
                "file_hash_mismatch",
                f"{relative}: manifest expects {expected}, file has {actual}.",
            )
        verified[relative] = target
    return verified


def _module_overrides(verified: dict[str, Path]) -> dict[str, Path]:
    """Map ``py/loa_web.py`` to the importable module name ``loa_web``."""
    overrides: dict[str, Path] = {}
    for relative, path in verified.items():
        if not relative.startswith(f"{MODULE_DIRECTORY}/"):
            continue
        overrides[path.stem] = path
    return dict(sorted(overrides.items()))


# ---------------------------------------------------------------------------
# Binary identity
# ---------------------------------------------------------------------------


def is_compiled() -> bool:
    """Return whether this process runs inside the compiled LOA binary."""
    if getattr(sys, "frozen", False):
        return True
    if "__compiled__" in globals():
        return True
    module = sys.modules.get("__main__")
    return bool(module is not None and getattr(module, "__compiled__", False))


def binary_path() -> tuple[Path, str]:
    """Resolve the signed binary that the patch manifest must match.

    ``sys.executable`` points at Nuitka's unpacked onefile clone inside the
    cache directory, so the manifest hash is compared against the launched
    binary instead. The second element names the source of the path so status
    output can flag the fallback case.
    """
    if is_compiled():
        argv0 = sys.argv[0] if sys.argv else ""
        if argv0:
            candidate = Path(shutil.which(argv0) or argv0)
            try:
                if candidate.is_file():
                    return candidate.resolve(), "binary"
            except OSError:
                pass
        try:
            executable = Path(sys.executable)
            if executable.is_file():
                return executable.resolve(), "sys.executable"
        except OSError:
            pass
    try:
        return Path(sys.executable).resolve(), "sys.executable"
    except OSError:
        return Path(sys.executable), "sys.executable"


def binary_sha256() -> tuple[str | None, Path, str]:
    """Return the current binary digest, its path and the digest source."""
    path, source = binary_path()
    try:
        if not path.is_file():
            return None, path, source
        return _sha256_file(path), path, source
    except OSError:
        return None, path, source


def _check_binary(manifest: dict[str, Any]) -> tuple[bool, str | None]:
    """Compare the manifest's base binary hash against the running binary."""
    actual, path, source = binary_sha256()
    if actual is None:
        return False, f"Could not hash the LOA binary at {path}."
    expected = manifest["base_binary_sha256"]
    if actual != expected:
        suffix = " (fallback digest source)" if source != "binary" else ""
        return False, (
            f"Patch expects base binary {expected}, current binary is {actual} "
            f"({path}){suffix}."
        )
    return True, None


# ---------------------------------------------------------------------------
# Patch state (~/.loa/cryptex/active.json)
# ---------------------------------------------------------------------------


def default_state() -> dict[str, Any]:
    return {"format": CRYPTEX_FORMAT, "state": "none", "patch_id": None}


def read_state() -> dict[str, Any]:
    """Read the active patch state, tolerating a missing or damaged file."""
    path = active_file_path()
    if not path.is_file():
        return default_state()
    try:
        data = _read_json_limited(path, MAX_INDEX_BYTES, "state_invalid")
    except CryptexError as error:
        return {**default_state(), "_error": error.detail}
    if not isinstance(data, dict):
        return {**default_state(), "_error": f"{path} is not a JSON object."}
    state = dict(data)
    state["format"] = CRYPTEX_FORMAT
    state.setdefault("state", "none")
    patch_id = state.get("patch_id")
    if patch_id is not None:
        try:
            state["patch_id"] = _require_patch_id(patch_id)
        except CryptexError as error:
            state["patch_id"] = None
            state["_error"] = error.detail
    return state


def write_state(state: dict[str, Any]) -> None:
    """Persist the active patch state atomically."""
    payload = {key: value for key, value in state.items() if not key.startswith("_")}
    payload["format"] = CRYPTEX_FORMAT
    _mkdir_private(active_file_path().parent)
    _atomic_write_json(active_file_path(), payload)


def _write_state(state_name: str, patch_id: str | None, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "format": CRYPTEX_FORMAT,
        "state": state_name,
        "patch_id": patch_id,
    }
    payload.update({key: value for key, value in extra.items() if value is not None})
    try:
        write_state(payload)
    except CryptexError:
        raise
    return payload


def _record_disabled(
    patch_id: str | None,
    reason: str,
    detail: str,
    *,
    state_name: str = "disabled",
    boot_attempts: int = 0,
) -> dict[str, Any]:
    return _write_state(
        state_name,
        patch_id,
        boot_attempts=boot_attempts,
        disabled={"reason": reason, "detail": detail, "at": _now_iso()},
    )


# ---------------------------------------------------------------------------
# Import overlay
# ---------------------------------------------------------------------------


class CryptexFinder:
    """Meta path finder that serves only manifest-listed patched modules."""

    def __init__(self, module_files: dict[str, Path]) -> None:
        self.module_files = dict(module_files)

    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> Any:
        if path is not None or target is not None:
            return None
        if "." in fullname:
            return None
        source = self.module_files.get(fullname)
        if source is None:
            return None
        return importlib.util.spec_from_file_location(fullname, source)

    def invalidate_caches(self) -> None:
        return None


class CryptexBoot:
    """Outcome of the Cryptex boot check for the current process."""

    __slots__ = (
        "active",
        "patch_id",
        "state",
        "reason",
        "detail",
        "module_overrides",
        "web_directory",
        "dev_mode",
        "read_only",
        "warnings",
        "finder",
        "_previous_dont_write_bytecode",
    )

    def __init__(
        self,
        *,
        active: bool,
        patch_id: str | None,
        state: str,
        reason: str | None,
        detail: str | None,
        module_overrides: dict[str, Path],
        web_directory: Path | None,
        dev_mode: bool,
        read_only: bool,
        warnings: list[str],
    ) -> None:
        self.active = active
        self.patch_id = patch_id
        self.state = state
        self.reason = reason
        self.detail = detail
        self.module_overrides = module_overrides
        self.web_directory = web_directory
        self.dev_mode = dev_mode
        self.read_only = read_only
        self.warnings = list(warnings)
        self.finder: CryptexFinder | None = None
        self._previous_dont_write_bytecode: bool | None = None

    def __bool__(self) -> bool:
        return self.active

    def summary(self) -> dict[str, Any]:
        return {
            "active": self.active,
            "patch_id": self.patch_id,
            "state": self.state,
            "reason": self.reason,
            "detail": self.detail,
            "dev_mode": self.dev_mode,
            "read_only": self.read_only,
            "modules": sorted(self.module_overrides),
            "web_directory": str(self.web_directory) if self.web_directory else None,
            "warnings": list(self.warnings),
        }


_ACTIVE_BOOT: CryptexBoot | None = None


def _is_management_argument(argument: str) -> bool:
    return any(
        argument == flag or argument.startswith(f"{flag}=")
        for flag in _MANAGEMENT_FLAGS
    )


def _inactive_boot(
    *,
    reason: str,
    detail: str | None,
    state: str,
    patch_id: str | None,
    dev_mode: bool,
    read_only: bool,
    warnings: list[str],
) -> CryptexBoot:
    return CryptexBoot(
        active=False,
        patch_id=patch_id,
        state=state,
        reason=reason,
        detail=detail,
        module_overrides={},
        web_directory=None,
        dev_mode=dev_mode,
        read_only=read_only,
        warnings=warnings,
    )


def bootstrap(
    *,
    dev_mode: bool | None = None,
    argv: list[str] | None = None,
) -> CryptexBoot:
    """Validate the active patch and install its import overlay.

    Never raises: a broken patch must not keep LOA from starting. The returned
    object carries the reason why the overlay is inactive.
    """
    global _ACTIVE_BOOT
    if _ACTIVE_BOOT is not None:
        return _ACTIVE_BOOT

    arguments = list(sys.argv if argv is None else argv)
    read_only = any(_is_management_argument(argument) for argument in arguments)
    resolved_dev_mode = (not is_compiled()) if dev_mode is None else bool(dev_mode)
    warnings: list[str] = []

    def finish(boot: CryptexBoot) -> CryptexBoot:
        global _ACTIVE_BOOT
        _ACTIVE_BOOT = boot
        return boot

    if os.environ.get("LOA_CRYPTEX_DISABLE", "") == "1":
        return finish(
            _inactive_boot(
                reason="disabled_by_env",
                detail="LOA_CRYPTEX_DISABLE=1 is set.",
                state="none",
                patch_id=None,
                dev_mode=resolved_dev_mode,
                read_only=read_only,
                warnings=warnings,
            )
        )

    if resolved_dev_mode and os.environ.get("LOA_CRYPTEX_DEV", "") != "1":
        return finish(
            _inactive_boot(
                reason="dev_mode",
                detail=(
                    "Running from source; repository files take precedence. "
                    "Set LOA_CRYPTEX_DEV=1 to test an overlay in development mode."
                ),
                state="none",
                patch_id=None,
                dev_mode=True,
                read_only=read_only,
                warnings=warnings,
            )
        )

    state = read_state()
    if state.get("_error"):
        warnings.append(f"active.json: {state['_error']}")

    patch_id = state.get("patch_id")
    current_state = str(state.get("state") or "none")
    if patch_id is None:
        return finish(
            _inactive_boot(
                reason=None,
                detail=None,
                state=current_state,
                patch_id=None,
                dev_mode=resolved_dev_mode,
                read_only=read_only,
                warnings=warnings,
            )
        )

    if current_state not in ACTIVE_STATES:
        # A disabled or incompatible patch must stay off until re-activated.
        detail = (
            f"Patch {patch_id} is in state {current_state!r}, so the overlay is "
            "not loaded. Re-activate it to retry."
        )
        return finish(
            _inactive_boot(
                reason=current_state,
                detail=detail,
                state=current_state,
                patch_id=patch_id,
                dev_mode=resolved_dev_mode,
                read_only=read_only,
                warnings=warnings,
            )
        )

    if (
        current_state == "probation"
        and int(state.get("boot_attempts") or 0) >= 1
        and not read_only
    ):
        detail = (
            "The previous start with this patch never confirmed a healthy boot, "
            "so the overlay stays disabled. Re-activate it to retry."
        )
        try:
            _record_disabled(
                patch_id, "boot_not_confirmed", detail, boot_attempts=state.get("boot_attempts", 0)
            )
        except CryptexError as error:
            warnings.append(f"Could not record the rollback: {error.detail}")
        warnings.append(f"Rolled back patch {patch_id}: {detail}")
        return finish(
            _inactive_boot(
                reason="boot_not_confirmed",
                detail=detail,
                state="disabled",
                patch_id=patch_id,
                dev_mode=resolved_dev_mode,
                read_only=read_only,
                warnings=warnings,
            )
        )

    try:
        directory = patch_directory(patch_id)
        manifest = _load_manifest(patch_id)
        binary_matches = True
        binary_detail: str | None = None
        if resolved_dev_mode:
            warnings.append(
                "Development mode skips the base_binary_sha256 check "
                "(LOA_CRYPTEX_DEV=1)."
            )
        else:
            binary_matches, binary_detail = _check_binary(manifest)
        if not binary_matches:
            raise CryptexError("binary_mismatch", binary_detail or "Binary hash mismatch.")
        verified = _verify_manifest_files(directory, manifest)
    except CryptexError as error:
        recorded_state = (
            "incompatible" if error.code == "binary_mismatch" else "invalid"
        )
        if not read_only:
            try:
                _record_disabled(
                    patch_id,
                    error.code,
                    error.detail,
                    state_name=recorded_state,
                    boot_attempts=state.get("boot_attempts", 0),
                )
            except CryptexError as write_error:
                warnings.append(f"Could not record the rollback: {write_error.detail}")
        return finish(
            _inactive_boot(
                reason=error.code,
                detail=error.detail,
                state=recorded_state,
                patch_id=patch_id,
                dev_mode=resolved_dev_mode,
                read_only=read_only,
                warnings=warnings,
            )
        )

    overrides = _module_overrides(verified)
    web_root = directory / WEB_DIRECTORY
    web_directory = web_root if web_root.is_dir() else None

    boot = CryptexBoot(
        active=True,
        patch_id=patch_id,
        state=current_state,
        reason=None,
        detail=None,
        module_overrides=overrides,
        web_directory=web_directory,
        dev_mode=resolved_dev_mode,
        read_only=read_only,
        warnings=warnings,
    )

    if overrides and not read_only:
        module_directory = directory / MODULE_DIRECTORY
        sys.path.insert(0, str(module_directory))
        boot.finder = CryptexFinder(overrides)
        sys.meta_path.insert(0, boot.finder)
        boot._previous_dont_write_bytecode = sys.dont_write_bytecode
        sys.dont_write_bytecode = True

    if read_only:
        boot.active = False
        boot.detail = (
            "Management command: the patch was validated but its overlay "
            "was not applied to this process."
        )
        return finish(boot)

    if not read_only:
        attempts = int(state.get("boot_attempts") or 0) + 1
        try:
            _write_state(
                "probation",
                patch_id,
                boot_attempts=attempts,
                activated_at=state.get("activated_at"),
                last_boot_started_at=_now_iso(),
            )
        except CryptexError as error:
            warnings.append(
                "Could not mark the boot as pending; automatic rollback is "
                f"unavailable for this start: {error.detail}"
            )
        boot.state = "probation"

    return finish(boot)


def active_boot() -> CryptexBoot | None:
    return _ACTIVE_BOOT


def mark_healthy() -> bool:
    """Confirm the running patch after a clean startup."""
    boot = _ACTIVE_BOOT
    if boot is None or not boot.active or boot.read_only or boot.patch_id is None:
        return False
    state = read_state()
    try:
        _write_state(
            "active",
            boot.patch_id,
            boot_attempts=int(state.get("boot_attempts") or 0),
            activated_at=state.get("activated_at"),
            last_boot_started_at=state.get("last_boot_started_at"),
            confirmed_at=_now_iso(),
        )
    except CryptexError:
        return False
    boot.state = "active"
    return True


def report_boot_failure(reason: str, detail: str = "") -> bool:
    """Disable the overlay immediately after an unhandled startup error."""
    boot = _ACTIVE_BOOT
    if boot is None or not boot.active or boot.patch_id is None:
        return False
    try:
        _record_disabled(boot.patch_id, reason, detail or reason)
    except CryptexError:
        return False
    detach_overlay()
    return True


def detach_overlay() -> None:
    """Remove the import overlay from this process (used by tests)."""
    global _ACTIVE_BOOT
    boot = _ACTIVE_BOOT
    if boot is not None and boot.finder is not None:
        try:
            sys.meta_path.remove(boot.finder)
        except ValueError:
            pass
        directory = str(boot.module_overrides and Path(
            next(iter(boot.module_overrides.values()))
        ).parent or "")
        if directory:
            while directory in sys.path:
                sys.path.remove(directory)
        if boot._previous_dont_write_bytecode is not None:
            sys.dont_write_bytecode = boot._previous_dont_write_bytecode
        boot.finder = None
    _ACTIVE_BOOT = None


# ---------------------------------------------------------------------------
# WebUI assets
# ---------------------------------------------------------------------------


def active_patch_directory() -> Path | None:
    boot = _ACTIVE_BOOT
    if boot is None or not boot.active or boot.patch_id is None:
        return None
    return patch_directory(boot.patch_id)


def resolve_web_asset(name: str) -> Path | None:
    """Resolve one web asset from the active overlay, if it provides it."""
    boot = _ACTIVE_BOOT
    if boot is None or not boot.active or boot.web_directory is None:
        return None
    if name not in WEB_ASSET_NAMES:
        return None
    candidate = boot.web_directory / name
    if candidate.is_symlink():
        return None
    try:
        root = boot.web_directory.resolve(strict=True)
        target = candidate.resolve(strict=True)
    except OSError:
        return None
    if not _is_relative_to(target, root) or not target.is_file():
        return None
    return target


# ---------------------------------------------------------------------------
# Patch sources (~/.loa/cryptex/sources.json)
# ---------------------------------------------------------------------------


def _default_sources() -> dict[str, Any]:
    return {
        "format": CRYPTEX_FORMAT,
        "sources": [
            {
                "id": OFFICIAL_PATCH_SOURCE_ID,
                "type": "http",
                "location": OFFICIAL_PATCH_SOURCE_URL,
                "enabled": True,
            }
        ],
    }


def read_sources() -> dict[str, Any]:
    """Read configured patch sources, tolerating a damaged file."""
    path = sources_file_path()
    if not path.is_file():
        return _default_sources()
    try:
        data = _read_json_limited(path, MAX_INDEX_BYTES, "sources_invalid")
    except CryptexError as error:
        return {**_default_sources(), "_error": error.detail}
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        return {**_default_sources(), "_error": f"{path} has no sources list."}
    sources: list[dict[str, Any]] = []
    for entry in data["sources"]:
        if not isinstance(entry, dict):
            continue
        source_id = entry.get("id")
        source_type = entry.get("type")
        location = entry.get("location")
        if not isinstance(source_id, str) or not PATCH_ID_PATTERN.fullmatch(source_id):
            continue
        if source_type not in {"local", "http"} or not isinstance(location, str):
            continue
        sources.append(
            {
                "id": source_id,
                "type": source_type,
                "location": location,
                "enabled": entry.get("enabled", True) is not False,
            }
        )
    return {"format": CRYPTEX_FORMAT, "sources": sources}


def write_sources(sources: list[dict[str, Any]]) -> None:
    _mkdir_private(sources_file_path().parent)
    _atomic_write_json(
        sources_file_path(), {"format": CRYPTEX_FORMAT, "sources": sources}
    )


def _validate_source_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme == "https" and parts.hostname:
        return url
    if parts.scheme == "http" and parts.hostname in LOCAL_HTTP_HOSTS:
        return url
    raise CryptexError(
        "source_invalid",
        "Patch sources must use https:// (http:// is allowed for localhost only).",
    )


def _slugify(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-.")
    return slug[:48] or "source"


def add_source(
    location: str,
    *,
    source_type: str | None = None,
    source_id: str | None = None,
) -> dict[str, Any]:
    """Register a local directory or an https index URL as a patch source."""
    if not isinstance(location, str) or not location.strip():
        raise CryptexError("source_invalid", "A source location is required.")
    location = location.strip()
    if source_type is None:
        source_type = "http" if location.startswith(("http://", "https://")) else "local"
    if source_type not in {"local", "http"}:
        raise CryptexError("source_invalid", "Source type must be local or http.")
    if source_type == "http":
        location = _validate_source_url(location)
        default_id = _slugify(urlsplit(location).hostname or "remote")
    else:
        location = str(Path(location).expanduser())
        if not Path(location).is_absolute():
            raise CryptexError("source_invalid", "Local sources need an absolute path.")
        default_id = _slugify(Path(location).name or "local")

    current = read_sources()
    if current.get("_error"):
        raise CryptexError("sources_invalid", current["_error"])
    sources = list(current["sources"])
    for entry in sources:
        if entry["type"] == source_type and entry["location"] == location:
            raise CryptexError(
                "source_exists", f"Source already configured: {location}"
            )

    chosen_id = _slugify(source_id) if source_id else default_id
    if source_id and not PATCH_ID_PATTERN.fullmatch(source_id):
        raise CryptexError("source_invalid", f"Invalid source id: {source_id!r}")
    existing_ids = {entry["id"] for entry in sources}
    if chosen_id in existing_ids:
        index = 2
        while f"{chosen_id}-{index}" in existing_ids:
            index += 1
        chosen_id = f"{chosen_id}-{index}"

    entry = {
        "id": chosen_id,
        "type": source_type,
        "location": location,
        "enabled": True,
    }
    sources.append(entry)
    write_sources(sources)
    return entry


def remove_source(source_id: str) -> dict[str, Any]:
    current = read_sources()
    if current.get("_error"):
        raise CryptexError("sources_invalid", current["_error"])
    sources = [entry for entry in current["sources"] if entry["id"] != source_id]
    if len(sources) == len(current["sources"]):
        raise CryptexError("source_missing", f"Unknown source: {source_id}")
    write_sources(sources)
    return {"id": source_id, "removed": True}


def set_source_enabled(source_id: str, enabled: bool) -> dict[str, Any]:
    current = read_sources()
    if current.get("_error"):
        raise CryptexError("sources_invalid", current["_error"])
    updated = False
    sources = []
    for entry in current["sources"]:
        if entry["id"] == source_id:
            entry = {**entry, "enabled": bool(enabled)}
            updated = True
        sources.append(entry)
    if not updated:
        raise CryptexError("source_missing", f"Unknown source: {source_id}")
    write_sources(sources)
    return {"id": source_id, "enabled": bool(enabled)}


def list_sources() -> list[dict[str, Any]]:
    """Return configured sources with a local availability flag."""
    current = read_sources()
    result = []
    for entry in current["sources"]:
        item = dict(entry)
        if entry["type"] == "local":
            item["available"] = Path(entry["location"]).is_dir()
        else:
            item["available"] = True
        result.append(item)
    return result


# ---------------------------------------------------------------------------
# Remote and local patch indexes
# ---------------------------------------------------------------------------


def _validate_download_url(source_location: str, download_url: str) -> str:
    target = _validate_source_url(download_url)
    source_host = urlsplit(source_location).hostname
    if source_host and urlsplit(target).hostname != source_host:
        raise CryptexError(
            "source_invalid",
            f"Download host must match the source host: {download_url}",
        )
    return target


def _fetch_bytes(url: str, limit: int) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "LOA-Cryptex/1"})
    try:
        with urllib.request.urlopen(request, timeout=REMOTE_TIMEOUT_SECONDS) as response:
            payload = response.read(limit + 1)
    except (urllib.error.URLError, OSError, ValueError) as error:
        raise CryptexError("source_unreachable", f"Could not fetch {url}: {error}") from error
    if len(payload) > limit:
        raise CryptexError("file_too_large", f"{url} exceeds the {limit} byte limit.")
    return payload


def _validate_index(data: object) -> list[dict[str, Any]]:
    if not isinstance(data, dict):
        raise CryptexError("index_invalid", "Patch index must be a JSON object.")
    if data.get("format") != CRYPTEX_FORMAT:
        raise CryptexError(
            "index_invalid", f"Unsupported index format: {data.get('format')!r}"
        )
    entries = data.get("patches")
    if not isinstance(entries, list):
        raise CryptexError("index_invalid", "Patch index needs a patches list.")
    if len(entries) > MAX_ARCHIVE_MEMBERS:
        raise CryptexError(
            "index_invalid", f"Patch index lists more than {MAX_ARCHIVE_MEMBERS} patches."
        )
    patches = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        try:
            patch_id = _require_patch_id(entry.get("patch_id"))
        except CryptexError:
            continue
        base_sha = entry.get("base_binary_sha256")
        if not isinstance(base_sha, str) or not SHA256_PATTERN.fullmatch(base_sha):
            base_sha = None
        archive_sha = entry.get("archive_sha256")
        if not isinstance(archive_sha, str) or not SHA256_PATTERN.fullmatch(archive_sha):
            archive_sha = None
        download_url = entry.get("download_url")
        archive = entry.get("archive")
        patches.append(
            {
                "patch_id": patch_id,
                "description": entry.get("description")
                if isinstance(entry.get("description"), str)
                else "",
                "created_at": entry.get("created_at")
                if isinstance(entry.get("created_at"), str)
                else "",
                "base_binary_sha256": base_sha,
                "download_url": download_url if isinstance(download_url, str) else None,
                "archive": archive if isinstance(archive, str) else None,
                "archive_sha256": archive_sha,
            }
        )
    return patches


def _local_source_patches(source: dict[str, Any]) -> list[dict[str, Any]]:
    location = Path(source["location"])
    if not location.is_dir():
        raise CryptexError(
            "source_unreachable", f"Local source is missing: {location}"
        )
    index_path = location / "index.json"
    if index_path.is_file():
        data = _read_json_limited(index_path, MAX_INDEX_BYTES, "index_invalid")
        return _validate_index(data)
    patches = []
    for child in sorted(location.iterdir()):
        if child.is_symlink() or not child.is_dir():
            continue
        try:
            manifest = _load_manifest(child.name, base_directory=child)
        except CryptexError:
            continue
        patches.append(
            {
                "patch_id": manifest["patch_id"],
                "description": manifest["description"],
                "created_at": manifest["created_at"],
                "base_binary_sha256": manifest["base_binary_sha256"],
                "download_url": None,
                "archive": None,
                "archive_sha256": None,
            }
        )
    return patches


def _remote_source_patches(source: dict[str, Any]) -> list[dict[str, Any]]:
    url = _validate_source_url(source["location"])
    payload = _fetch_bytes(url, MAX_INDEX_BYTES)
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CryptexError("index_invalid", f"Could not parse {url}: {error}") from error
    return _validate_index(data)


def _compatibility(
    base_binary_sha256: str | None, current_binary_sha256: str | None
) -> str:
    if not base_binary_sha256:
        return "unknown"
    if not current_binary_sha256:
        return "unknown"
    return "compatible" if base_binary_sha256 == current_binary_sha256 else "binary_mismatch"


def _installed_patches(current_binary_sha256: str | None) -> list[dict[str, Any]]:
    state = read_state()
    active_id = state.get("patch_id")
    directory = patches_directory()
    if not directory.is_dir():
        return []
    patches = []
    for child in sorted(directory.iterdir()):
        if child.is_symlink() or not child.is_dir():
            continue
        try:
            manifest = _load_manifest(child.name, base_directory=child)
            compatibility = _compatibility(
                manifest["base_binary_sha256"], current_binary_sha256
            )
            error = None
            file_count = len(manifest["files"])
        except CryptexError as manifest_error:
            manifest = {
                "patch_id": child.name,
                "description": "",
                "created_at": "",
                "base_binary_sha256": None,
            }
            compatibility = "invalid"
            error = manifest_error.detail
            file_count = 0
        patches.append(
            {
                "patch_id": manifest["patch_id"],
                "description": manifest["description"],
                "created_at": manifest["created_at"],
                "base_binary_sha256": manifest["base_binary_sha256"],
                "compatibility": compatibility,
                "installed": True,
                "active": manifest["patch_id"] == active_id,
                "origin": "installed",
                "source_id": None,
                "source_type": None,
                "download_url": None,
                "archive": None,
                "archive_sha256": None,
                "file_count": file_count,
                "error": error,
            }
        )
    return patches


def _collect_patches(
    *, include_remote: bool = True, binary_sha256_value: str | None = None
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    errors: list[dict[str, str]] = []
    installed = _installed_patches(binary_sha256_value)
    by_id = {entry["patch_id"]: entry for entry in installed}

    for source in list_sources():
        if not source.get("enabled", True):
            continue
        if source["type"] == "http" and not include_remote:
            continue
        try:
            entries = (
                _local_source_patches(source)
                if source["type"] == "local"
                else _remote_source_patches(source)
            )
        except CryptexError as error:
            errors.append(
                {"source_id": source["id"], "reason": error.code, "detail": error.detail}
            )
            continue
        for entry in entries:
            patch_id = entry["patch_id"]
            existing = by_id.get(patch_id)
            if existing is not None:
                existing["source_id"] = existing["source_id"] or source["id"]
                existing["source_type"] = existing["source_type"] or source["type"]
                existing["download_url"] = existing["download_url"] or entry["download_url"]
                existing["archive"] = existing["archive"] or entry["archive"]
                existing["archive_sha256"] = (
                    existing["archive_sha256"] or entry["archive_sha256"]
                )
                continue
            by_id[patch_id] = {
                "patch_id": patch_id,
                "description": entry["description"],
                "created_at": entry["created_at"],
                "base_binary_sha256": entry["base_binary_sha256"],
                "compatibility": _compatibility(
                    entry["base_binary_sha256"], binary_sha256_value
                ),
                "installed": False,
                "active": False,
                "origin": "remote" if source["type"] == "http" else "local",
                "source_id": source["id"],
                "source_type": source["type"],
                "download_url": entry["download_url"],
                "archive": entry["archive"],
                "archive_sha256": entry["archive_sha256"],
                "file_count": 0,
                "error": None,
            }

    return [by_id[key] for key in sorted(by_id)], errors


def list_available_patches(*, include_remote: bool = True) -> list[dict[str, Any]]:
    """List installed patches and patches offered by configured sources."""
    _, _, _ = (False, None, None)
    current_sha, _, _ = binary_sha256()
    patches, _ = _collect_patches(
        include_remote=include_remote, binary_sha256_value=current_sha
    )
    return patches


# ---------------------------------------------------------------------------
# Installation
# ---------------------------------------------------------------------------


def _extract_archive(archive: Path, destination: Path) -> None:
    """Extract a .loapatch/.tar.gz/.zip archive member by member, validated."""
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as bundle:
            infos = bundle.infolist()
            if len(infos) > MAX_ARCHIVE_MEMBERS:
                raise CryptexError(
                    "archive_invalid",
                    f"Archive has more than {MAX_ARCHIVE_MEMBERS} members.",
                )
            total = 0
            seen: set[str] = set()
            for info in infos:
                if info.is_dir():
                    continue
                mode = (info.external_attr >> 16) & 0o170000
                if mode not in (0, stat.S_IFREG):
                    raise CryptexError(
                        "path_rejected",
                        f"Archive member is not a regular file: {info.filename}",
                    )
                name = _validate_archive_name(info.filename)
                if name in seen:
                    raise CryptexError("archive_invalid", f"Duplicate member: {name}")
                seen.add(name)
                if info.file_size > MAX_PATCH_FILE_BYTES:
                    raise CryptexError(
                        "file_too_large", f"Member {name} exceeds the file size limit."
                    )
                with bundle.open(info) as handle:
                    payload = handle.read(MAX_PATCH_FILE_BYTES + 1)
                if len(payload) > MAX_PATCH_FILE_BYTES:
                    raise CryptexError(
                        "file_too_large", f"Member {name} exceeds the file size limit."
                    )
                total += len(payload)
                if total > MAX_ARCHIVE_BYTES:
                    raise CryptexError(
                        "archive_invalid", "Archive exceeds the uncompressed size limit."
                    )
                _write_patch_member(destination, name, payload)
        return

    if tarfile.is_tarfile(archive):
        with tarfile.open(archive, "r:*") as bundle:
            members = []
            seen: set[str] = set()
            for member in bundle:
                if member.isdir():
                    continue
                if not member.isfile():
                    raise CryptexError(
                        "path_rejected",
                        f"Archive member is not a regular file: {member.name}",
                    )
                name = _validate_archive_name(member.name)
                if name in seen:
                    raise CryptexError("archive_invalid", f"Duplicate member: {name}")
                seen.add(name)
                if member.size > MAX_PATCH_FILE_BYTES:
                    raise CryptexError(
                        "file_too_large", f"Member {name} exceeds the file size limit."
                    )
                members.append((member, name))
            if len(members) > MAX_ARCHIVE_MEMBERS:
                raise CryptexError(
                    "archive_invalid",
                    f"Archive has more than {MAX_ARCHIVE_MEMBERS} members.",
                )
            total = 0
            for member, name in members:
                handle = bundle.extractfile(member)
                if handle is None:
                    raise CryptexError("archive_invalid", f"Could not read {name}.")
                with handle:
                    payload = handle.read(MAX_PATCH_FILE_BYTES + 1)
                if len(payload) > MAX_PATCH_FILE_BYTES:
                    raise CryptexError(
                        "file_too_large", f"Member {name} exceeds the file size limit."
                    )
                total += len(payload)
                if total > MAX_ARCHIVE_BYTES:
                    raise CryptexError(
                        "archive_invalid", "Archive exceeds the uncompressed size limit."
                    )
                _write_patch_member(destination, name, payload)
        return

    raise CryptexError(
        "archive_invalid", f"{archive} is neither a zip nor a tar archive."
    )


def _write_patch_member(destination: Path, name: str, payload: bytes) -> None:
    target = destination / name
    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    resolved_parent = parent.resolve()
    if not _is_relative_to(resolved_parent, destination.resolve()):
        raise CryptexError("path_rejected", f"Archive member escapes the patch: {name}")
    if target.exists():
        raise CryptexError("archive_invalid", f"Duplicate member: {name}")
    with target.open("xb") as handle:
        handle.write(payload)
    target.chmod(0o600)


def _copy_patch_tree(
    source_directory: Path, manifest: dict[str, Any], destination: Path
) -> None:
    """Copy only the manifest and its verified files into ``destination``."""
    verified = _verify_manifest_files(source_directory, manifest)
    destination.mkdir(parents=True, exist_ok=False, mode=0o700)
    destination.chmod(0o700)
    for relative, path in verified.items():
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        shutil.copyfile(path, target)
        target.chmod(0o600)
    manifest_path = destination / MANIFEST_NAME
    _atomic_write_json(manifest_path, manifest)


def _publish_patch(
    *, patch_id: str, prepared_directory: Path, force: bool
) -> Path:
    """Move a prepared patch tree into ``patches/<patch_id>``."""
    patches_directory().mkdir(parents=True, exist_ok=True, mode=0o700)
    destination = patch_directory(patch_id)
    if destination.exists():
        if not force:
            raise CryptexError(
                "patch_exists",
                f"Patch {patch_id} is already installed; remove it or use force.",
            )
        if destination.is_symlink():
            raise CryptexError(
                "path_rejected", f"Refusing symlinked patch directory: {destination}"
            )
        backup = staging_directory() / f"replaced-{patch_id}-{time.time_ns()}"
        _mkdir_private(staging_directory())
        os.replace(destination, backup)
        try:
            os.replace(prepared_directory, destination)
        except OSError as error:
            os.replace(backup, destination)
            raise CryptexError(
                "install_failed", f"Could not install {patch_id}: {error}"
            ) from error
        shutil.rmtree(backup, ignore_errors=True)
        return destination
    try:
        os.replace(prepared_directory, destination)
    except OSError as error:
        raise CryptexError(
            "install_failed", f"Could not install {patch_id}: {error}"
        ) from error
    return destination


def _activate_installed(patch_id: str, manifest: dict[str, Any]) -> dict[str, Any]:
    """Mark a freshly installed patch as the overlay for the next boot."""
    _write_state(
        "probation",
        patch_id,
        boot_attempts=0,
        activated_at=_now_iso(),
        activated_by="install",
    )
    return {
        "patch_id": patch_id,
        "state": "probation",
        "files": sorted(manifest["files"]),
        "restart_required": True,
    }


def install_patch_directory(
    directory: str | Path, *, force: bool = False
) -> dict[str, Any]:
    """Install a patch from an unpacked directory, verifying all hashes."""
    _require_private_root()
    source = Path(directory).expanduser()
    if not source.is_dir():
        raise CryptexError("source_unreachable", f"Patch directory is missing: {source}")
    manifest = _load_manifest(source.name, base_directory=source)
    patch_id = manifest["patch_id"]
    _mkdir_private(staging_directory())
    prepared = Path(
        tempfile.mkdtemp(prefix=f"install-{patch_id}-", dir=staging_directory())
    )
    try:
        staging_target = prepared / "patch"
        _copy_patch_tree(source, manifest, staging_target)
        _publish_patch(patch_id=patch_id, prepared_directory=staging_target, force=force)
    finally:
        shutil.rmtree(prepared, ignore_errors=True)
    return _activate_installed(patch_id, manifest)


def install_patch_archive(
    archive: str | Path, *, force: bool = False
) -> dict[str, Any]:
    """Install a .loapatch/.tar.gz/.zip archive after verifying its manifest."""
    _require_private_root()
    path = Path(archive).expanduser()
    if not path.is_file():
        raise CryptexError("archive_missing", f"Patch archive is missing: {path}")
    if path.stat().st_size > MAX_ARCHIVE_BYTES:
        raise CryptexError(
            "file_too_large", f"{path} exceeds the {MAX_ARCHIVE_BYTES} byte limit."
        )
    _mkdir_private(staging_directory())
    workdir = Path(tempfile.mkdtemp(prefix="archive-", dir=staging_directory()))
    published = False
    try:
        _extract_archive(path, workdir)
        manifest = _load_manifest(workdir.name, base_directory=workdir)
        _verify_manifest_files(workdir, manifest)
        _publish_patch(
            patch_id=manifest["patch_id"],
            prepared_directory=workdir,
            force=force,
        )
        published = True
        return _activate_installed(manifest["patch_id"], manifest)
    finally:
        if not published:
            shutil.rmtree(workdir, ignore_errors=True)


def install_patch_from_source(
    source_id: str, patch_id: str, *, force: bool = False
) -> dict[str, Any]:
    """Install one patch offered by a configured source."""
    _require_patch_id(patch_id)
    sources = {entry["id"]: entry for entry in list_sources()}
    source = sources.get(source_id)
    if source is None:
        raise CryptexError("source_missing", f"Unknown source: {source_id}")

    if source["type"] == "local":
        directory = Path(source["location"]) / patch_id
        if directory.is_dir():
            return install_patch_directory(directory, force=force)
        entries = {
            entry["patch_id"]: entry for entry in _local_source_patches(source)
        }
        entry = entries.get(patch_id)
        if entry is None:
            raise CryptexError(
                "patch_missing", f"Source {source_id} does not offer {patch_id}."
            )
        archive_name = entry.get("archive")
        if not archive_name:
            raise CryptexError(
                "patch_missing", f"Source {source_id} has no archive for {patch_id}."
            )
        candidate = (Path(source["location"]) / archive_name).resolve()
        if not _is_relative_to(candidate, Path(source["location"]).resolve()):
            raise CryptexError("path_rejected", "Archive path escapes its source.")
        return install_patch_archive(candidate, force=force)

    entries = {entry["patch_id"]: entry for entry in _remote_source_patches(source)}
    entry = entries.get(patch_id)
    if entry is None:
        raise CryptexError(
            "patch_missing", f"Source {source_id} does not offer {patch_id}."
        )
    download_url = entry.get("download_url")
    if not download_url:
        raise CryptexError(
            "patch_missing", f"Source {source_id} has no download URL for {patch_id}."
        )
    target_url = _validate_download_url(source["location"], download_url)
    payload = _fetch_bytes(target_url, MAX_ARCHIVE_BYTES)
    expected = entry.get("archive_sha256")
    if expected and _sha256_bytes(payload) != expected:
        raise CryptexError(
            "file_hash_mismatch",
            f"Downloaded archive does not match archive_sha256 ({expected}).",
        )
    _mkdir_private(staging_directory())
    suffix = ".zip" if payload[:2] == b"PK" else ".tar.gz"
    handle = tempfile.NamedTemporaryFile(
        prefix=f"{patch_id}-", suffix=suffix, dir=staging_directory(), delete=False
    )
    try:
        with handle:
            handle.write(payload)
        return install_patch_archive(Path(handle.name), force=force)
    finally:
        try:
            Path(handle.name).unlink(missing_ok=True)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Activation, rollback and removal
# ---------------------------------------------------------------------------


def activate_patch(patch_id: str) -> dict[str, Any]:
    """Activate an installed patch for the next start."""
    _require_private_root()
    _require_patch_id(patch_id)
    directory = patch_directory(patch_id)
    if directory.is_symlink() or not directory.is_dir():
        raise CryptexError("patch_missing", f"Patch {patch_id} is not installed.")
    manifest = _load_manifest(patch_id)
    if not is_compiled() and os.environ.get("LOA_CRYPTEX_DEV", "") != "1":
        _verify_manifest_files(directory, manifest)
    else:
        matches, detail = _check_binary(manifest)
        if not matches:
            raise CryptexError("binary_mismatch", detail or "Binary hash mismatch.")
        _verify_manifest_files(directory, manifest)
    _write_state(
        "probation",
        patch_id,
        boot_attempts=0,
        activated_at=_now_iso(),
        activated_by="cli",
    )
    return {
        "patch_id": patch_id,
        "state": "probation",
        "files": sorted(manifest["files"]),
        "restart_required": True,
    }


def deactivate_patch(*, reason: str = "deactivated_by_user") -> dict[str, Any]:
    """Disable the active overlay; the patch stays installed on disk."""
    _require_private_root()
    state = read_state()
    patch_id = state.get("patch_id")
    if patch_id is None:
        return {"patch_id": None, "state": "none", "restart_required": False}
    _record_disabled(patch_id, reason, "Patch overlay disabled; base binary is used.")
    return {"patch_id": patch_id, "state": "disabled", "restart_required": True}


def delete_patch(patch_id: str) -> dict[str, Any]:
    """Remove an installed patch directory that is not currently in use."""
    _require_private_root()
    _require_patch_id(patch_id)
    state = read_state()
    if state.get("patch_id") == patch_id and str(state.get("state")) in ACTIVE_STATES:
        raise CryptexError(
            "patch_active",
            f"Patch {patch_id} is active; deactivate it before deleting.",
        )
    directory = patch_directory(patch_id)
    if directory.is_symlink():
        raise CryptexError(
            "path_rejected", f"Refusing symlinked patch directory: {directory}"
        )
    if not directory.is_dir():
        raise CryptexError("patch_missing", f"Patch {patch_id} is not installed.")
    shutil.rmtree(directory)
    if state.get("patch_id") == patch_id:
        _record_disabled(patch_id, "patch_deleted", f"Patch {patch_id} was deleted.")
    return {"patch_id": patch_id, "deleted": True, "restart_required": True}


# ---------------------------------------------------------------------------
# Status report
# ---------------------------------------------------------------------------


def patch_status_report(*, include_remote: bool = False) -> dict[str, Any]:
    """Collect everything the CLI and the WebUI need to display patch state."""
    state = read_state()
    current_sha, binary, binary_source = binary_sha256()
    boot = _ACTIVE_BOOT
    warnings: list[str] = []
    if state.get("_error"):
        warnings.append(f"active.json: {state['_error']}")
    if binary_source != "binary":
        warnings.append(
            "Manifest hashes are compared against sys.executable; run the "
            "compiled binary for a stable base_binary_sha256."
        )
    if boot is not None:
        warnings.extend(warning for warning in boot.warnings if warning not in warnings)
        dev_mode = boot.dev_mode
        overlay_active = boot.active
        boot_reason = boot.reason
        boot_detail = boot.detail
    else:
        dev_mode = not is_compiled()
        overlay_active = False
        boot_reason = None
        boot_detail = None
        if dev_mode:
            warnings.append(
                "Running from source; the Cryptex overlay is inactive in "
                "development mode unless LOA_CRYPTEX_DEV=1 is set."
            )

    patches, source_errors = _collect_patches(
        include_remote=include_remote, binary_sha256_value=current_sha
    )
    disabled = state.get("disabled") if isinstance(state.get("disabled"), dict) else {}
    return {
        "format": CRYPTEX_FORMAT,
        "cryptex_root": str(cryptex_root()),
        "dev_mode": dev_mode,
        "overlay_active": overlay_active,
        "state": str(state.get("state") or "none"),
        "patch_id": state.get("patch_id"),
        "boot_attempts": int(state.get("boot_attempts") or 0),
        "activated_at": state.get("activated_at"),
        "last_boot_started_at": state.get("last_boot_started_at"),
        "confirmed_at": state.get("confirmed_at"),
        "disabled_reason": disabled.get("reason"),
        "disabled_detail": disabled.get("detail"),
        "disabled_at": disabled.get("at"),
        "boot_reason": boot_reason,
        "boot_detail": boot_detail,
        "binary_path": str(binary),
        "binary_sha256": current_sha,
        "binary_hash_source": binary_source,
        "patches": patches,
        "sources": list_sources(),
        "source_errors": source_errors,
        "warnings": warnings,
    }
