"""Unit tests for the Cryptex overlay patch system."""

import hashlib
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import loa_cryptex


BASE_BINARY_SHA = "a" * 64
OTHER_BINARY_SHA = "b" * 64

FIXTURE_MODULE = "loa_cryptex_fixture"
BASE_VALUE = 'VALUE = "base"\n'
PATCHED_VALUE = 'VALUE = "patched"\n'


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class CryptexTestCase(unittest.TestCase):
    """Shared fixture: private Cryptex root plus overlay cleanup."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.root = self.home / ".loa" / "cryptex"
        self.root.mkdir(parents=True)
        self.root.chmod(0o700)

        module_patches = patch.multiple(
            loa_cryptex,
            cryptex_root=lambda: self.root,
        )
        module_patches.start()
        self.addCleanup(module_patches.stop)

        binary_patch = patch.object(
            loa_cryptex,
            "binary_sha256",
            side_effect=lambda: (BASE_BINARY_SHA, Path("/usr/local/bin/loa"), "binary"),
        )
        binary_patch.start()
        self.addCleanup(binary_patch.stop)

        self.addCleanup(loa_cryptex.detach_overlay)
        self.addCleanup(sys.modules.pop, FIXTURE_MODULE, None)
        self.addCleanup(self._restore_import_state)
        # Importing loa (in test_loa_cli) bootstraps once per process and
        # leaves a cached result behind; start every test from a clean slate.
        loa_cryptex.detach_overlay()

    def _restore_import_state(self):
        sys.modules.pop(FIXTURE_MODULE, None)
        loa_cryptex.detach_overlay()

    # -- helpers ---------------------------------------------------------

    def write_patch(
        self,
        patch_id="patch-1",
        *,
        files=None,
        base_binary_sha256=BASE_BINARY_SHA,
        manifest_overrides=None,
    ):
        """Create an installed patch directory and return its path."""
        files = files if files is not None else {FIXTURE_MODULE: PATCHED_VALUE}
        directory = self.root / "patches" / patch_id
        if directory.exists():
            import shutil

            shutil.rmtree(directory)
        directory.mkdir(parents=True)
        directory.chmod(0o700)
        manifest_files = {}
        for name, content in files.items():
            if name.endswith(".html") or name.startswith("web/"):
                relative = name if "/" in name else f"web/{name}"
            else:
                relative = name if "/" in name else f"py/{name}.py"
                content = content if content.endswith("\n") else content + "\n"
            target = directory / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            manifest_files[relative] = sha256_bytes(target.read_bytes())
        manifest = {
            "format": 1,
            "patch_id": patch_id,
            "created_at": "2026-12-23T00:00:00+00:00",
            "description": "test patch",
            "base_binary_sha256": base_binary_sha256,
            "files": manifest_files,
        }
        if manifest_overrides:
            manifest.update(manifest_overrides)
        (directory / "manifest.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
        return directory

    def write_state(self, **state):
        payload = {"format": 1, **state}
        path = self.root / "active.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        path.chmod(0o600)
        return payload

    def read_state(self):
        return json.loads((self.root / "active.json").read_text(encoding="utf-8"))

    def bootstrap(self, argv=None):
        return loa_cryptex.bootstrap(dev_mode=False, argv=argv or ["loa"])


class ManifestValidationTests(CryptexTestCase):
    def test_path_traversal_in_manifest_is_rejected(self):
        self.write_patch(
            files={},
            manifest_overrides={"files": {"py/../evil.py": BASE_BINARY_SHA}},
        )
        self.write_state(state="active", patch_id="patch-1")

        boot = self.bootstrap()

        self.assertFalse(boot.active)
        self.assertEqual(boot.reason, "path_rejected")
        self.assertEqual(self.read_state()["state"], "invalid")
        self.assertFalse(any(isinstance(entry, loa_cryptex.CryptexFinder)
                             for entry in sys.meta_path))

    def test_absolute_and_nested_paths_are_rejected(self):
        for key in ("/etc/passwd", "py/nested/loa_x.py", "web/other.js", "doc/readme.txt"):
            with self.subTest(key=key):
                loa_cryptex.detach_overlay()
                directory = self.write_patch(
                    files={},
                    manifest_overrides={"files": {key: BASE_BINARY_SHA}},
                )
                self.write_state(state="active", patch_id="patch-1")
                boot = self.bootstrap()
                self.assertFalse(boot.active)
                self.assertEqual(boot.reason, "path_rejected")
                del directory

    def test_symlinked_patch_file_is_rejected(self):
        directory = self.write_patch()
        outside = self.home / "outside.py"
        outside.write_text(PATCHED_VALUE, encoding="utf-8")
        target = directory / "py" / "loa_extra.py"
        target.symlink_to(outside)
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        manifest["files"]["py/loa_extra.py"] = sha256_bytes(outside.read_bytes())
        (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.write_state(state="active", patch_id="patch-1")

        boot = self.bootstrap()

        self.assertFalse(boot.active)
        self.assertEqual(boot.reason, "path_rejected")


class HashAndBinaryTests(CryptexTestCase):
    def test_file_hash_mismatch_disables_the_patch(self):
        directory = self.write_patch()
        (directory / "py" / f"{FIXTURE_MODULE}.py").write_text(
            'VALUE = "tampered"\n', encoding="utf-8"
        )
        self.write_state(state="active", patch_id="patch-1")

        boot = self.bootstrap()

        self.assertFalse(boot.active)
        self.assertEqual(boot.reason, "file_hash_mismatch")
        state = self.read_state()
        self.assertEqual(state["state"], "invalid")
        self.assertEqual(state["disabled"]["reason"], "file_hash_mismatch")
        self.assertIn("manifest expects", state["disabled"]["detail"])

    def test_binary_hash_mismatch_disables_the_patch(self):
        self.write_patch(base_binary_sha256=OTHER_BINARY_SHA)
        self.write_state(state="active", patch_id="patch-1")

        boot = self.bootstrap()

        self.assertFalse(boot.active)
        self.assertEqual(boot.reason, "binary_mismatch")
        state = self.read_state()
        self.assertEqual(state["state"], "incompatible")
        self.assertEqual(state["disabled"]["reason"], "binary_mismatch")
        self.assertIn(OTHER_BINARY_SHA, state["disabled"]["detail"])


class OverlayActivationTests(CryptexTestCase):
    def test_valid_patch_installs_finder_and_path_entry(self):
        directory = self.write_patch()
        self.write_state(state="active", patch_id="patch-1")

        boot = self.bootstrap()

        self.assertTrue(boot.active)
        self.assertEqual(boot.patch_id, "patch-1")
        self.assertIn("finder", dir(boot))
        self.assertEqual(sys.meta_path[0], boot.finder)
        self.assertEqual(sys.path[0], str(directory / "py"))
        self.assertEqual(self.read_state()["state"], "probation")

    def test_patched_module_is_imported_instead_of_the_builtin_one(self):
        self.write_patch()
        self.write_state(state="active", patch_id="patch-1")

        self.bootstrap()
        module = __import__(FIXTURE_MODULE)

        self.assertEqual(module.VALUE, "patched")
        self.assertTrue(
            Path(module.__file__).resolve().is_relative_to(self.root.resolve())
        )
        self.assertIsNone(loa_cryptex.resolve_web_asset("app.js"))

    def test_unlisted_module_is_not_served_by_the_finder(self):
        self.write_patch()
        self.write_state(state="active", patch_id="patch-1")
        self.bootstrap()

        finder = loa_cryptex.active_boot().finder
        self.assertIsNone(finder.find_spec("json"))
        self.assertIsNone(finder.find_spec("loa_not_in_manifest"))
        self.assertIsNotNone(finder.find_spec(FIXTURE_MODULE))


class WebAssetTests(CryptexTestCase):
    def test_patched_web_asset_wins_and_missing_asset_falls_back(self):
        self.write_patch(files={"web/app.js": "console.log('patched');\n",
                                FIXTURE_MODULE: PATCHED_VALUE})
        self.write_state(state="active", patch_id="patch-1")

        boot = self.bootstrap()
        asset = loa_cryptex.resolve_web_asset("app.js")

        self.assertIsNotNone(asset)
        self.assertEqual(asset, (boot.web_directory / "app.js").resolve())
        self.assertIsNone(loa_cryptex.resolve_web_asset("style.css"))
        self.assertIsNone(loa_cryptex.resolve_web_asset("../secret"))
        self.assertIsNone(loa_cryptex.resolve_web_asset("other.txt"))

    def test_web_directory_is_none_without_web_files(self):
        self.write_patch()
        self.write_state(state="active", patch_id="patch-1")

        boot = self.bootstrap()

        self.assertTrue(boot.active)
        self.assertIsNone(boot.web_directory)
        self.assertIsNone(loa_cryptex.resolve_web_asset("index.html"))


class RollbackTests(CryptexTestCase):
    def test_patch_activation_lifecycle(self):
        self.write_patch()

        activation = loa_cryptex.activate_patch("patch-1")
        self.assertEqual(activation["state"], "probation")
        self.assertEqual(self.read_state()["boot_attempts"], 0)

        first_boot = self.bootstrap()

        self.assertTrue(first_boot.active)
        self.assertEqual(first_boot.patch_id, "patch-1")
        self.assertEqual(self.read_state()["boot_attempts"], 1)
        self.assertTrue(loa_cryptex.mark_healthy())
        self.assertEqual(self.read_state()["state"], "active")

        loa_cryptex.detach_overlay()
        loa_cryptex.activate_patch("patch-1")
        retry_boot = loa_cryptex.bootstrap(dev_mode=False, argv=["loa"])
        self.assertTrue(retry_boot.active)
        self.assertEqual(self.read_state()["boot_attempts"], 1)
        loa_cryptex.detach_overlay()

        unconfirmed_boot = loa_cryptex.bootstrap(dev_mode=False, argv=["loa"])

        self.assertFalse(unconfirmed_boot.active)
        self.assertEqual(unconfirmed_boot.reason, "boot_not_confirmed")
        state = self.read_state()
        self.assertEqual(state["state"], "disabled")
        self.assertEqual(state["disabled"]["reason"], "boot_not_confirmed")

    def test_unconfirmed_boot_is_rolled_back_on_the_next_start(self):
        self.write_patch()
        self.write_state(state="probation", patch_id="patch-1", boot_attempts=1)

        boot = self.bootstrap()

        self.assertFalse(boot.active)
        self.assertEqual(boot.reason, "boot_not_confirmed")
        state = self.read_state()
        self.assertEqual(state["state"], "disabled")
        self.assertEqual(state["disabled"]["reason"], "boot_not_confirmed")
        self.assertEqual(state["boot_attempts"], 1)
        self.assertFalse(any(isinstance(entry, loa_cryptex.CryptexFinder)
                             for entry in sys.meta_path))

    def test_mark_healthy_confirms_the_patch(self):
        self.write_patch()
        self.write_state(state="active", patch_id="patch-1")

        self.bootstrap()
        self.assertEqual(self.read_state()["state"], "probation")
        self.assertTrue(loa_cryptex.mark_healthy())

        state = self.read_state()
        self.assertEqual(state["state"], "active")
        self.assertIn("confirmed_at", state)

    def test_same_boot_reports_the_rollback_and_stays_inactive(self):
        self.write_patch()
        self.write_state(state="probation", patch_id="patch-1", boot_attempts=1)

        first = self.bootstrap()
        second = loa_cryptex.bootstrap()

        self.assertFalse(first.active)
        self.assertIs(first, second)

    def test_report_boot_failure_disables_the_overlay(self):
        self.write_patch()
        self.write_state(state="active", patch_id="patch-1")
        boot = self.bootstrap()
        self.assertTrue(boot.active)

        self.assertTrue(loa_cryptex.report_boot_failure("boot_error", "ImportError: boom"))

        state = self.read_state()
        self.assertEqual(state["state"], "disabled")
        self.assertEqual(state["disabled"]["reason"], "boot_error")
        self.assertEqual(state["disabled"]["detail"], "ImportError: boom")
        self.assertNotIn(boot.finder, sys.meta_path)


class ModeTests(CryptexTestCase):
    def test_management_flags_keep_the_bootstrap_read_only(self):
        flags = (
            "--patch-status",
            "--apply-patch",
            "--rollback-patch",
            "--status",
            "--web-service-status",
            "--version",
            "-h",
            "--help",
        )
        self.write_patch()

        for flag in flags:
            with self.subTest(flag=flag):
                loa_cryptex.detach_overlay()
                self.write_state(state="probation", patch_id="patch-1", boot_attempts=2)
                boot = self.bootstrap(argv=["loa", flag])

                self.assertFalse(boot.active)
                self.assertTrue(boot.read_only)
                state = self.read_state()
                self.assertEqual(state["state"], "probation")
                self.assertEqual(state["boot_attempts"], 2)

    def test_development_mode_skips_the_overlay_by_default(self):
        self.write_patch()
        self.write_state(state="active", patch_id="patch-1")

        boot = loa_cryptex.bootstrap(dev_mode=True, argv=["loa"])

        self.assertFalse(boot.active)
        self.assertEqual(boot.reason, "dev_mode")


class SourceTests(CryptexTestCase):
    def test_official_source_is_default_and_can_be_removed(self):
        sources = loa_cryptex.read_sources()["sources"]
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]["id"], loa_cryptex.OFFICIAL_PATCH_SOURCE_ID)
        self.assertEqual(sources[0]["location"], loa_cryptex.OFFICIAL_PATCH_SOURCE_URL)

        loa_cryptex.remove_source(loa_cryptex.OFFICIAL_PATCH_SOURCE_ID)
        self.assertEqual(loa_cryptex.list_sources(), [])

    def test_sources_can_be_added_listed_and_removed(self):
        local = self.home / "patches"
        local.mkdir()

        entry = loa_cryptex.add_source(str(local))
        self.assertEqual(entry["type"], "local")
        self.assertEqual(len(loa_cryptex.list_sources()), 2)

        with self.assertRaises(loa_cryptex.CryptexError):
            loa_cryptex.add_source(str(local))
        with self.assertRaises(loa_cryptex.CryptexError):
            loa_cryptex.add_source("http://example.com/index.json")

        remote = loa_cryptex.add_source("https://example.com/index.json")
        self.assertEqual(remote["type"], "http")
        self.assertEqual(len(loa_cryptex.list_sources()), 3)

        loa_cryptex.remove_source(entry["id"])
        self.assertEqual(
            [item["id"] for item in loa_cryptex.list_sources()],
            [loa_cryptex.OFFICIAL_PATCH_SOURCE_ID, remote["id"]],
        )

    def test_local_source_patches_are_discovered(self):
        source_dir = self.home / "source"
        source_dir.mkdir()
        directory = self.write_patch(patch_id="from-source")
        target = source_dir / "local-patch"
        target.mkdir()
        (target / "manifest.json").write_text(
            (directory / "manifest.json").read_text(encoding="utf-8"), encoding="utf-8"
        )
        (target / "py").mkdir()
        source_module = directory / "py" / f"{FIXTURE_MODULE}.py"
        (target / "py" / source_module.name).write_bytes(source_module.read_bytes())
        manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
        manifest["patch_id"] = "local-patch"
        (target / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        loa_cryptex.add_source(str(source_dir))
        patches = loa_cryptex.list_available_patches(include_remote=False)

        self.assertIn("from-source", [entry["patch_id"] for entry in patches])
        self.assertIn("local-patch", [entry["patch_id"] for entry in patches])


class InstallAndDeleteTests(CryptexTestCase):
    def build_archive(self, patch_id="archived-patch") -> Path:
        payload = PATCHED_VALUE.encode("utf-8")
        manifest = {
            "format": 1,
            "patch_id": patch_id,
            "base_binary_sha256": BASE_BINARY_SHA,
            "files": {f"py/{FIXTURE_MODULE}.py": sha256_bytes(payload)},
        }
        archive = self.home / "patch.loapatch"
        with tarfile.open(archive, "w:gz") as bundle:
            for name, data in (
                ("manifest.json", json.dumps(manifest).encode("utf-8")),
                (f"py/{FIXTURE_MODULE}.py", payload),
            ):
                source = self.home / name.replace("/", "_")
                source.write_bytes(data)
                bundle.add(source, arcname=name)
        return archive

    def test_archive_install_activates_the_patch_for_the_next_boot(self):
        archive = self.build_archive()

        result = loa_cryptex.install_patch_archive(archive)

        self.assertEqual(result["patch_id"], "archived-patch")
        self.assertTrue(result["restart_required"])
        self.assertEqual(self.read_state()["state"], "probation")
        self.assertTrue((self.root / "patches" / "archived-patch" / "manifest.json").is_file())

    def test_archive_with_traversal_member_is_rejected(self):
        archive = self.home / "evil.loapatch"
        with tarfile.open(archive, "w:gz") as bundle:
            source = self.home / "evil.py"
            source.write_text(PATCHED_VALUE, encoding="utf-8")
            bundle.add(source, arcname="../escape.py")

        with self.assertRaises(loa_cryptex.CryptexError) as context:
            loa_cryptex.install_patch_archive(archive)

        self.assertEqual(context.exception.code, "path_rejected")
        self.assertFalse((self.home / "escape.py").exists())

    def test_delete_requires_a_deactivated_patch(self):
        self.write_patch()
        self.write_state(state="active", patch_id="patch-1")

        with self.assertRaises(loa_cryptex.CryptexError) as context:
            loa_cryptex.delete_patch("patch-1")
        self.assertEqual(context.exception.code, "patch_active")

        loa_cryptex.deactivate_patch()
        result = loa_cryptex.delete_patch("patch-1")

        self.assertTrue(result["deleted"])
        self.assertFalse((self.root / "patches" / "patch-1").exists())


class StatusReportTests(CryptexTestCase):
    def test_status_report_exposes_the_disable_reason(self):
        self.write_patch(base_binary_sha256=OTHER_BINARY_SHA)
        self.write_state(state="active", patch_id="patch-1")
        self.bootstrap()

        report = loa_cryptex.patch_status_report()

        self.assertEqual(report["state"], "incompatible")
        self.assertEqual(report["disabled_reason"], "binary_mismatch")
        self.assertIn("base binary", report["disabled_detail"])
        self.assertEqual(report["patch_id"], "patch-1")
        self.assertEqual(
            [entry["patch_id"] for entry in report["patches"]], ["patch-1"]
        )
        self.assertEqual(report["patches"][0]["compatibility"], "binary_mismatch")


if __name__ == "__main__":
    unittest.main()
