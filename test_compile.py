import os
import plistlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).parent


class CompileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.root / ".venv/bin").mkdir(parents=True)
        (self.root / "loa_sd_runner").mkdir()
        (self.root / "loa_sd_runner/APPLE_ML_STABLE_DIFFUSION_LICENSE.md").write_text("license")
        shutil.copy(ROOT / "compile", self.root / "compile")
        shutil.copy(ROOT / "entitlements.plist", self.root / "entitlements.plist")
        self.command("uname", 'case "$1" in -s) echo "$TEST_PLATFORM";; -m) echo "$TEST_ARCH";; esac\n')
        self.command("security", 'echo "security $*" >> "$TEST_LOG"\nprintf "%s\\n" "$TEST_IDENTITIES"\n')
        self.command("swift", 'echo "swift $*" >> "$TEST_LOG"\n')
        self.command("codesign", 'echo "codesign $*" >> "$TEST_LOG"\n[ "${TEST_FAIL_SIGN:-0}" != 1 ]\n')
        python = self.root / ".venv/bin/python"
        python.write_text(
            '#!/bin/sh\n'
            'echo "python $*" >> "$TEST_LOG"\n'
            'if [ "$2" = nuitka ]; then mkdir -p dist; touch dist/loa; fi\n'
        )
        python.chmod(0o755)
        self.log = self.root / "commands"
        self.env = {
            **os.environ,
            "PATH": f"{self.bin}:/usr/bin:/bin",
            "TEST_LOG": str(self.log),
            "TEST_PLATFORM": "Darwin",
            "TEST_ARCH": "arm64",
            "TEST_IDENTITIES": (
                '  1) ABC "Apple Development: Example"\n'
                '  2) DEF "Developer ID Application: Example (TEAM)"\n'
                '  3) GHI "Developer ID Application: Other (TEAM)"'
            ),
        }
        self.env.pop("APPLE_SIGN_IDENTITY", None)

    def command(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)

    def run_compile(self, **env):
        result = subprocess.run(
            [str(self.root / "compile")],
            cwd=self.root,
            env={**self.env, **env},
            text=True,
            capture_output=True,
        )
        return result, self.log.read_text().splitlines() if self.log.exists() else []

    def test_detects_identity_and_signs_in_order(self):
        result, commands = self.run_compile()
        self.assertEqual(result.returncode, 0, result.stderr)
        identity = "Developer ID Application: Example (TEAM)"
        swift = commands.index("swift build --configuration release --product loa-sd-runner")
        helper = commands.index(
            f"codesign --force --timestamp --options runtime --identifier com.loa.sd-runner "
            f"--sign {identity} .build/release/loa-sd-runner"
        )
        helper_verify = commands.index(
            "codesign --verify --strict --verbose=2 .build/release/loa-sd-runner"
        )
        compiler = next(i for i, command in enumerate(commands) if " -m nuitka " in command)
        final = commands.index(
            f"codesign --force --timestamp --options runtime --entitlements entitlements.plist "
            f"--identifier com.loa.cli --sign {identity} dist/loa"
        )
        verify = commands.index("codesign --verify --strict --verbose=2 dist/loa")
        self.assertLess(swift, helper)
        self.assertLess(helper, helper_verify)
        self.assertLess(helper_verify, compiler)
        self.assertIn("--onefile", commands[compiler])
        self.assertIn("--nofollow-import-to=torch", commands[compiler])
        self.assertIn("--include-data-dir=web=web", commands[compiler])
        self.assertIn(
            "--include-data-files=loa_sd_runner/.build/release/loa-sd-runner=loa-sd-runner",
            commands[compiler],
        )
        self.assertLess(compiler, final)
        self.assertLess(final, verify)

    def test_explicit_identity_on_intel_mac(self):
        result, commands = self.run_compile(APPLE_SIGN_IDENTITY="Custom Identity", TEST_ARCH="x86_64")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any(command.startswith(("security ", "swift ")) for command in commands))
        self.assertTrue(any("--identifier com.loa.cli --sign Custom Identity" in command for command in commands))
        self.assertFalse(any("com.loa.sd-runner" in command or "--add-binary" in command for command in commands))

    def test_missing_identity_or_non_macos_skips_signing(self):
        for env in (
            {"TEST_IDENTITIES": '  1) ABC "Apple Development: Example"'},
            {"TEST_PLATFORM": "Linux", "APPLE_SIGN_IDENTITY": "Ignored"},
        ):
            with self.subTest(env=env):
                self.log.unlink(missing_ok=True)
                result, commands = self.run_compile(**env)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("skipping code signing", result.stderr)
                self.assertFalse(any(command.startswith("codesign ") for command in commands))
                self.assertFalse(any("--identifier com.loa.cli" in command for command in commands))

    def test_signing_failure_stops_build(self):
        result, commands = self.run_compile(TEST_FAIL_SIGN="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(" -m nuitka " in command for command in commands))

    def test_entitlements(self):
        with (ROOT / "entitlements.plist").open("rb") as file:
            self.assertEqual(
                plistlib.load(file),
                {
                    "com.apple.security.cs.allow-jit": True,
                    "com.apple.security.cs.allow-unsigned-executable-memory": True,
                    "com.apple.security.cs.disable-library-validation": True,
                },
            )


if __name__ == "__main__":
    unittest.main()
