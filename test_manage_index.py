"""Tests for the Cryptex patch index management script."""

import hashlib
import json
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parent / "patches" / "manage_index.py"


class ManageIndexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.index = self.root / "index.json"
        self.archive_path = self.root / "demo.loapatch"
        manifest = {
            "format": 1,
            "patch_id": "demo-patch",
            "description": "Demo patch",
            "created_at": "2026-12-23T00:00:00+00:00",
            "base_binary_sha256": "a" * 64,
            "files": {"py/loa_demo.py": "b" * 64},
        }
        manifest_path = self.root / "manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with tarfile.open(self.archive_path, "w:gz") as archive:
            archive.add(manifest_path, arcname="manifest.json")

    def run_script(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--index", str(self.index), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_add_records_archive_hash_and_manifest_data(self):
        result = self.run_script(
            "add", str(self.archive_path), "--url", "https://example.com/demo.loapatch"
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        entry = json.loads(self.index.read_text(encoding="utf-8"))["patches"][0]
        expected_hash = hashlib.sha256(self.archive_path.read_bytes()).hexdigest()
        self.assertEqual(entry["patch_id"], "demo-patch")
        self.assertEqual(entry["archive_sha256"], expected_hash)
        self.assertEqual(entry["base_binary_sha256"], "a" * 64)

    def test_remove_deletes_existing_patch(self):
        added = self.run_script(
            "add", str(self.archive_path), "--url", "https://example.com/demo.loapatch"
        )
        self.assertEqual(added.returncode, 0, added.stderr)

        removed = self.run_script("remove", "demo-patch")

        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertEqual(json.loads(self.index.read_text(encoding="utf-8"))["patches"], [])

    def test_add_rejects_non_https_url_without_changing_index(self):
        result = self.run_script("add", str(self.archive_path), "--url", "http://example.com/demo")

        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.index.exists())


if __name__ == "__main__":
    unittest.main()
