#!/usr/bin/env python3
"""Manage the published Cryptex patch index."""

import argparse
import hashlib
import json
import os
import re
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit


FORMAT = 1
PATCH_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,64}")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
MANIFEST_LIMIT = 256 * 1024


def read_index(path: Path) -> dict:
    if not path.exists():
        return {"format": FORMAT, "patches": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Could not read {path}: {error}") from error
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError(f"{path} must be a format-{FORMAT} JSON object.")
    if not isinstance(data.get("patches"), list):
        raise ValueError(f"{path} must contain a patches list.")
    return data


def write_index(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            json.dump(data, temporary, ensure_ascii=False, indent=2)
            temporary.write("\n")
        os.replace(temporary_path, path)
    except OSError as error:
        raise ValueError(f"Could not write {path}: {error}") from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def archive_manifest(archive_path: Path) -> dict:
    try:
        with tarfile.open(archive_path, "r:*") as archive:
            member = archive.getmember("manifest.json")
            if not member.isfile() or member.size > MANIFEST_LIMIT:
                raise ValueError("manifest.json must be a regular, small archive file.")
            handle = archive.extractfile(member)
            if handle is None:
                raise ValueError("Could not read manifest.json from the archive.")
            manifest = json.loads(handle.read(MANIFEST_LIMIT + 1).decode("utf-8"))
    except (OSError, tarfile.TarError, KeyError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Could not read archive manifest: {error}") from error
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise ValueError("Archive manifest must be a format-1 JSON object.")
    patch_id = manifest.get("patch_id")
    if not isinstance(patch_id, str) or not PATCH_ID_PATTERN.fullmatch(patch_id):
        raise ValueError("Archive manifest has an invalid patch_id.")
    base_sha = manifest.get("base_binary_sha256")
    if not isinstance(base_sha, str) or not SHA256_PATTERN.fullmatch(base_sha):
        raise ValueError("Archive manifest has an invalid base_binary_sha256.")
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError("Archive manifest must contain a non-empty files map.")
    return manifest


def add_entry(data: dict, archive_path: Path, download_url: str) -> dict:
    parts = urlsplit(download_url)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("Download URL must use https:// and include a hostname.")
    manifest = archive_manifest(archive_path)
    patch_id = manifest["patch_id"]
    if any(entry.get("patch_id") == patch_id for entry in data["patches"] if isinstance(entry, dict)):
        raise ValueError(f"Patch {patch_id!r} is already in the index.")
    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    entry = {
        "patch_id": patch_id,
        "description": manifest.get("description", ""),
        "created_at": manifest.get("created_at")
        or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "base_binary_sha256": manifest["base_binary_sha256"],
        "archive": archive_path.name,
        "archive_sha256": digest,
        "download_url": download_url,
    }
    data["patches"].append(entry)
    return entry


def main() -> int:
    default_index = Path(__file__).with_name("index.json")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=default_index, help="index file path")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list indexed patches")
    add_parser = commands.add_parser("add", help="add a .loapatch archive")
    add_parser.add_argument("archive", type=Path)
    add_parser.add_argument("--url", required=True, help="HTTPS download URL for the archive")
    remove_parser = commands.add_parser("remove", help="remove a patch by ID")
    remove_parser.add_argument("patch_id")
    args = parser.parse_args()

    try:
        data = read_index(args.index)
        if args.command == "list":
            for entry in data["patches"]:
                if isinstance(entry, dict):
                    print(f"{entry.get('patch_id', '?')}\t{entry.get('description', '')}")
            return 0
        if args.command == "add":
            entry = add_entry(data, args.archive, args.url)
            write_index(args.index, data)
            print(f"Added {entry['patch_id']} to {args.index}.")
            return 0

        updated = [
            entry for entry in data["patches"]
            if not isinstance(entry, dict) or entry.get("patch_id") != args.patch_id
        ]
        if len(updated) == len(data["patches"]):
            raise ValueError(f"Patch {args.patch_id!r} is not in the index.")
        data["patches"] = updated
        write_index(args.index, data)
        print(f"Removed {args.patch_id} from {args.index}.")
        return 0
    except (OSError, ValueError) as error:
        print(f"Index operation failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
