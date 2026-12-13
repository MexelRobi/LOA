import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

import loa


class CliWebEntryPointTests(unittest.TestCase):
    def test_web_host_and_port_are_forwarded_to_the_server(self):
        with (
            patch.object(sys, "argv", ["loa", "--web", "--host", "127.0.0.1", "--port", "9123"]),
            patch.object(loa, "load_config", return_value={"model": "test"}),
            patch("loa_web.run_web_server") as run_web_server,
        ):
            self.assertEqual(loa.main(), 0)

        run_web_server.assert_called_once_with(
            {"model": "test"},
            host="127.0.0.1",
            port=9123,
            reset_password=False,
            certfile=None,
            keyfile=None,
        )

    def test_help_is_available_without_loading_runtime_configuration(self):
        with (
            patch.object(sys, "argv", ["loa", "--help"]),
            patch.object(loa, "load_config") as load_config,
            self.assertRaises(SystemExit) as result,
        ):
            loa.main()

        self.assertEqual(result.exception.code, 0)
        load_config.assert_not_called()

    def test_version_is_available_without_loading_runtime_configuration(self):
        output = StringIO()
        with (
            patch.object(sys, "argv", ["loa", "--version"]),
            patch.object(loa, "load_config") as load_config,
            redirect_stdout(output),
            self.assertRaises(SystemExit) as result,
        ):
            loa.main()

        self.assertEqual(result.exception.code, 0)
        self.assertIn("LOA version", output.getvalue())
        load_config.assert_not_called()

    def test_status_alias_checks_the_web_service(self):
        with (
            patch.object(sys, "argv", ["loa", "--status"]),
            patch.object(loa, "load_config", return_value={"model": "test"}),
            patch("loa_service.web_service_status", return_value="not installed") as status,
            redirect_stdout(StringIO()),
        ):
            self.assertEqual(loa.main(), 0)

        status.assert_called_once_with()

    def test_bare_loa_opens_the_running_service_url_on_macos(self):
        output = StringIO()
        url = "https://127.0.0.1:9443/"
        with (
            patch.object(sys, "argv", ["loa"]),
            patch.object(loa, "load_config") as load_config,
            patch.object(sys, "platform", "darwin"),
            patch("loa_service.running_web_service_url", return_value=url),
            patch.object(loa.subprocess, "run") as run,
            redirect_stdout(output),
        ):
            self.assertEqual(loa.main(), 0)

        run.assert_called_once_with(["/usr/bin/open", url], check=False)
        self.assertEqual(output.getvalue(), f"Opened LOA WebUI at {url}\n")
        load_config.assert_not_called()

    def test_bare_loa_uses_the_default_browser_off_macos(self):
        output = StringIO()
        url = "http://127.0.0.1:8765/"
        with (
            patch.object(sys, "argv", ["loa"]),
            patch.object(loa, "load_config") as load_config,
            patch.object(sys, "platform", "linux"),
            patch("loa_service.running_web_service_url", return_value=url),
            patch.object(loa.webbrowser, "open") as open_browser,
            redirect_stdout(output),
        ):
            self.assertEqual(loa.main(), 0)

        open_browser.assert_called_once_with(url)
        self.assertEqual(output.getvalue(), f"Opened LOA WebUI at {url}\n")
        load_config.assert_not_called()

    def test_bare_loa_prints_install_instructions_when_service_is_not_running(self):
        output = StringIO()
        with (
            patch.object(sys, "argv", ["loa"]),
            patch.object(loa, "load_config") as load_config,
            patch("loa_service.running_web_service_url", return_value=None),
            redirect_stdout(output),
        ):
            self.assertEqual(loa.main(), 1)

        self.assertEqual(
            output.getvalue(),
            "LOA web background service is not running.\n"
            "Install and start it first with: loa --install-web-service\n"
            "Check its status anytime with: loa --web-service-status\n",
        )
        load_config.assert_not_called()

    def test_bare_loa_handles_unsupported_platform_as_no_running_service(self):
        output = StringIO()
        with (
            patch.object(sys, "argv", ["loa"]),
            patch.object(loa, "load_config") as load_config,
            patch.object(sys, "platform", "linux"),
            patch("loa_service.running_web_service_url", side_effect=RuntimeError("macOS only")),
            patch.object(loa.webbrowser, "open") as open_browser,
            redirect_stdout(output),
        ):
            self.assertEqual(loa.main(), 1)

        self.assertIn("loa --install-web-service", output.getvalue())
        open_browser.assert_not_called()
        load_config.assert_not_called()


if __name__ == "__main__":
    unittest.main()
