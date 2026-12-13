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


if __name__ == "__main__":
    unittest.main()
