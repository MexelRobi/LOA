import plistlib
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import loa_runtime
import loa_service


class ExecutablePathTests(unittest.TestCase):
    def test_compiled_path_resolves_the_invoked_binary_from_path(self):
        with (
            patch.object(loa_runtime.sys, "argv", ["/tmp/loa-cache/loa"]),
            patch("loa_runtime.shutil.which", return_value="/usr/local/bin/loa"),
        ):
            self.assertEqual(
                loa_runtime.resolve_executable_path(compiled=True),
                Path("/usr/local/bin/loa"),
            )

    def test_development_path_resolves_the_python_interpreter(self):
        with patch.object(loa_runtime.sys, "executable", "/usr/bin/python3"):
            self.assertEqual(
                loa_runtime.resolve_executable_path(compiled=False),
                Path("/usr/bin/python3"),
            )

    def test_development_service_launch_uses_resolved_python_interpreter(self):
        executable = Path("/workspace/loa.py")
        command = loa_service._program_arguments(executable, "127.0.0.1", 8765, None, None)

        self.assertEqual(command[:2], [str(Path(sys.executable).resolve()), str(executable)])

    def test_web_service_uses_resolved_nuitka_binary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            service_path = root / "Library" / "LaunchAgents" / loa_service.SERVICE_FILENAME
            with (
                patch.object(loa_service.sys, "platform", "darwin"),
                patch.object(loa_service, "__compiled__", True, create=True),
                patch.object(loa_runtime.sys, "argv", ["/tmp/loa-cache/loa"]),
                patch("loa_runtime.shutil.which", return_value="/usr/local/bin/loa"),
                patch("loa_service._ensure_web_password"),
                patch("loa_service.config_file_path", return_value=root / "config.toml"),
                patch("loa_service.launch_agent_path", return_value=service_path),
                patch("loa_service._service_is_loaded", return_value=False),
                patch("loa_service._launchctl"),
            ):
                loa_service.install_web_service()

            with service_path.open("rb") as file:
                service = plistlib.load(file)
            self.assertEqual(service["ProgramArguments"][0], "/usr/local/bin/loa")
            self.assertEqual(service["WorkingDirectory"], "/usr/local/bin")
            self.assertEqual(service["SoftResourceLimits"]["NumberOfFiles"], 8192)
            self.assertEqual(service["HardResourceLimits"]["NumberOfFiles"], 8192)


class RunningWebServiceUrlTests(unittest.TestCase):
    def test_running_service_uses_default_url_when_plist_is_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            missing_path = Path(directory) / loa_service.SERVICE_FILENAME
            with (
                patch.object(loa_service.sys, "platform", "darwin"),
                patch.object(loa_service, "launch_agent_path", return_value=missing_path),
                patch.object(
                    loa_service,
                    "_launchctl",
                    return_value=SimpleNamespace(
                        returncode=0,
                        stdout="gui/501/com.loa.web = {\n\tstate = running\n}",
                    ),
                ),
            ):
                self.assertEqual(
                    loa_service.running_web_service_url(),
                    "http://127.0.0.1:8765/",
                )

    def test_running_service_uses_configured_port_and_tls(self):
        with tempfile.TemporaryDirectory() as directory:
            plist_path = Path(directory) / loa_service.SERVICE_FILENAME
            plist_path.write_bytes(plistlib.dumps({
                "ProgramArguments": [
                    "/usr/local/bin/loa",
                    "--web",
                    "--port",
                    "9443",
                    "--certfile",
                    "/path/to/certificate.pem",
                    "--keyfile",
                    "/path/to/key.pem",
                ],
            }))
            with (
                patch.object(loa_service.sys, "platform", "darwin"),
                patch.object(loa_service, "launch_agent_path", return_value=plist_path),
                patch.object(
                    loa_service,
                    "_launchctl",
                    return_value=SimpleNamespace(returncode=0, stdout="state = running"),
                ),
            ):
                self.assertEqual(
                    loa_service.running_web_service_url(),
                    "https://127.0.0.1:9443/",
                )

    def test_stopped_or_uninstalled_service_has_no_url(self):
        with tempfile.TemporaryDirectory() as directory:
            plist_path = Path(directory) / loa_service.SERVICE_FILENAME
            with (
                patch.object(loa_service.sys, "platform", "darwin"),
                patch.object(loa_service, "launch_agent_path", return_value=plist_path),
                patch.object(
                    loa_service,
                    "_launchctl",
                    return_value=SimpleNamespace(returncode=0, stdout="state = waiting"),
                ),
            ):
                self.assertIsNone(loa_service.running_web_service_url())

            with (
                patch.object(loa_service.sys, "platform", "darwin"),
                patch.object(
                    loa_service,
                    "_launchctl",
                    return_value=SimpleNamespace(returncode=113, stdout=""),
                ),
            ):
                self.assertIsNone(loa_service.running_web_service_url())

    def test_non_macos_platform_is_unsupported(self):
        with patch.object(loa_service.sys, "platform", "linux"):
            with self.assertRaises(RuntimeError):
                loa_service.running_web_service_url()


if __name__ == "__main__":
    unittest.main()
