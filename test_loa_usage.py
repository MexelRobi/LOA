import concurrent.futures
import json
import sqlite3
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
import loa_storage
import loa_usage


class UsageAccountingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        patcher = patch.object(
            loa_storage, "config_file_path", return_value=Path(directory.name) / "config.json"
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_persistent_session_and_overall_counts_with_rate_snapshots(self):
        rates = {
            "model": {
                "context_limit": 1000,
                "usd_per_million": {"prompt": 10, "cached_prompt": 2, "completion": 20},
                "credits_per_million": {"prompt": 100, "cached_prompt": 20, "completion": 200},
            }
        }
        with patch.object(loa_usage, "SERVER_SESSION_ID", "first"):
            message = loa_usage.record_usage(
                "model", "chat-a",
                {"prompt_tokens": 100, "cached_tokens": 40, "completion_tokens": 50},
                rates,
            )
            self.assertAlmostEqual(message["cost_usd"], 0.00168)
            self.assertAlmostEqual(message["credits"], 0.0168)
            self.assertEqual(message["context_limit"], 1000)
            self.assertFalse(message["context_estimated"])
        with patch.object(loa_usage, "SERVER_SESSION_ID", "second"):
            loa_usage.record_usage(
                "local", "chat-b", {"prompt_tokens": 20, "completion_tokens": 10}, {}
            )
            totals = loa_usage.usage_totals("chat-a")
        self.assertEqual(totals["chat"]["total_tokens"], 150)
        self.assertAlmostEqual(totals["chat"]["cost_usd"], 0.00168)
        self.assertEqual(totals["chat"]["current_prompt_tokens"], 100)
        self.assertEqual(totals["session"]["total_tokens"], 30)
        self.assertEqual(totals["overall"]["total_tokens"], 180)
        self.assertIsNone(totals["overall"]["cached_tokens"])
        self.assertIsNone(totals["overall"]["cost_usd"])
        self.assertEqual(totals["overall"]["requests"], 2)

    def test_unknown_cached_count_and_free_rates(self):
        usage = {"prompt_tokens": 100, "completion_tokens": 10}
        settings = {"model": {"usd_per_million": {
            "prompt": 10, "cached_prompt": 1, "completion": 20,
        }}}
        priced = loa_usage.record_usage("model", "chat", usage, settings)
        self.assertIsNone(priced["cost_usd"])
        free = loa_usage.record_usage("free", "other", usage, {
            "free": {"usd_per_million": {"prompt": 0, "cached_prompt": 0, "completion": 0}}
        })
        self.assertEqual(free["cost_usd"], 0)
        self.assertTrue(free["context_estimated"])
        self.assertEqual(free["context_limit"], loa_usage.DEFAULT_CONTEXT_LIMIT)

    def test_concurrent_requests_are_recorded_once(self):
        def record(_):
            loa_usage.record_usage(
                "model", "chat", {"prompt_tokens": 4, "completion_tokens": 2}, {}
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(record, range(16)))
        totals = loa_usage.usage_totals("chat")
        self.assertEqual(totals["chat"]["requests"], 16)
        self.assertEqual(totals["chat"]["total_tokens"], 96)
        self.assertEqual(totals["session"]["total_tokens"], 96)
        self.assertEqual(totals["overall"]["total_tokens"], 96)

    def test_chat_totals_use_a_chat_id_index(self):
        loa_usage.record_usage(
            "model", "chat-indexed", {"prompt_tokens": 4, "completion_tokens": 2}, {}
        )
        database = loa_storage.config_file_path().parent / "usage.sqlite3"
        with sqlite3.connect(database) as connection:
            plan = connection.execute(
                "EXPLAIN QUERY PLAN SELECT COUNT(*) FROM usage_events WHERE chat_id = ?",
                ("chat-indexed",),
            ).fetchall()
        self.assertTrue(any("usage_chat_idx" in row[3] for row in plan))

    def test_invalid_rate_and_context_settings_are_rejected(self):
        for settings in (
            {"model": {"context_limit": 0}},
            {"model": {"context_limit": True}},
            {"model": {"usd_per_million": {"prompt": -1, "cached_prompt": 0, "completion": 0}}},
            {"model": {"credits_per_million": {"prompt": float("nan"), "cached_prompt": 0, "completion": 0}}},
            {"model": {"usd_per_million": {"prompt": 1}}},
        ):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                loa_usage.validate_model_usage(settings)

    def test_detected_context_is_recorded_and_configured_limit_takes_precedence(self):
        usage = {"prompt_tokens": 16000, "completion_tokens": 2}
        detected = loa_usage.record_usage("cloud", "chat", usage, {}, 131072)
        self.assertAlmostEqual(detected["context_fill_percentage"], 16000 / 131072 * 100)
        self.assertFalse(detected["context_estimated"])
        self.assertEqual(loa_usage.usage_totals("chat")["chat"]["context_limit"], 131072)
        configured = loa_usage.record_usage(
            "cloud", "other", usage, {"cloud": {"context_limit": 32000}}, 131072
        )
        self.assertEqual(configured["context_limit"], 32000)
        self.assertEqual(configured["context_fill_percentage"], 50)


class OllamaContextTests(unittest.TestCase):
    def setUp(self):
        with loa_usage._context_cache_lock:
            loa_usage._context_cache.clear()
        self.addCleanup(loa_usage._context_cache.clear)

    def test_show_model_info_is_cached_per_host_and_model(self):
        client = Mock()
        client._request_raw.return_value.json.return_value = {
            "model_info": {"general.architecture": "glm", "glm.context_length": 131072}
        }
        with patch.object(loa_usage.ollama, "Client", return_value=client) as factory:
            self.assertEqual(loa_usage.ollama_context_limit("http://one", "glm:cloud"), 131072)
            self.assertEqual(loa_usage.ollama_context_limit("http://one", "glm:cloud"), 131072)
            self.assertEqual(loa_usage.ollama_context_limit("http://two", "glm:cloud"), 131072)
            self.assertEqual(loa_usage.ollama_context_limit("http://one", "other"), 131072)
        self.assertEqual(factory.call_count, 3)
        self.assertEqual(client.close.call_count, 3)

    def test_real_client_posts_to_show_endpoint(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                requests.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                metadata = (
                    {"parameters": "num_ctx 32768"}
                    if requests[-1][1]["model"] == "parameter-only"
                    else {"model_info": {"glm.context_length": 131072}}
                )
                body = json.dumps(metadata).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            host = f"http://127.0.0.1:{server.server_port}"
            self.assertEqual(loa_usage.ollama_context_limit(host, "glm-5.3-flash:cloud"), 131072)
            self.assertEqual(loa_usage.ollama_context_limit(host, "glm-5.3-flash:cloud"), 131072)
            self.assertEqual(loa_usage.ollama_context_limit(host, "parameter-only"), 32768)
            self.assertEqual(requests, [
                ("/api/show", {"model": "glm-5.3-flash:cloud"}),
                ("/api/show", {"model": "parameter-only"}),
            ])
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

    def test_num_ctx_takes_precedence_and_invalid_limits_fall_back(self):
        client = Mock()
        client._request_raw.return_value.json.side_effect = [
            {"parameters": "temperature 0.8\nnum_ctx 32768\n", "model_info": {"x.context_length": 131072}},
            {"parameters": "num_ctx 0", "model_info": {"x.context_length": True}},
            {"parameters": {"num_ctx": 64000}},
        ]
        with patch.object(loa_usage.ollama, "Client", return_value=client):
            self.assertEqual(loa_usage.ollama_context_limit("host", "a"), 32768)
            self.assertIsNone(loa_usage.ollama_context_limit("host", "b"))
            self.assertEqual(loa_usage.ollama_context_limit("host", "c"), 64000)

    def test_show_failure_logs_and_temporarily_caches_fallback(self):
        client = Mock()
        client._request_raw.side_effect = httpx.ConnectError("unavailable")
        with patch.object(loa_usage.ollama, "Client", return_value=client):
            with self.assertLogs("loa_usage", level="WARNING"):
                self.assertIsNone(loa_usage.ollama_context_limit("host", "model"))
            self.assertIsNone(loa_usage.ollama_context_limit("host", "model"))
        client._request_raw.assert_called_once_with("POST", "/api/show", json={"model": "model"})
        client.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
