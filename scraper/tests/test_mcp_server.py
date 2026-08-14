import asyncio
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import db
from scraper import mcp_server


class McpServerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "conferences.db"
        self.db_path.touch()
        self.original_mcp_db_path = mcp_server.DB_PATH
        self.original_db_path = db.DB_PATH
        mcp_server.DB_PATH = self.db_path
        db.DB_PATH = self.db_path
        db.init_db()

    def tearDown(self):
        mcp_server.DB_PATH = self.original_mcp_db_path
        db.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def test_start_scan_returns_job_id_without_blocking(self):
        worker_called = threading.Event()

        def fake_worker(job_id, with_aggregators):
            worker_called.set()

        started_at = time.perf_counter()
        with patch.object(mcp_server, "_scan_worker", side_effect=fake_worker):
            response = json.loads(mcp_server.start_scan())
        elapsed = time.perf_counter() - started_at

        self.assertLess(elapsed, 0.5)
        self.assertEqual(response["status"], "running")
        self.assertTrue(response["job_id"])
        self.assertTrue(worker_called.wait(1))

    def test_get_scan_status_returns_known_row(self):
        expected, created = db.claim_scan_job("known-job")
        self.assertTrue(created)

        response = json.loads(mcp_server.get_scan_status("known-job"))

        self.assertEqual(response["job_id"], expected["job_id"])
        self.assertEqual(response["status"], "running")
        self.assertIn("started_at", response)
        self.assertIn("finished_at", response)
        self.assertIn("events_found", response)
        self.assertIn("error", response)

    def test_running_scan_is_reused_instead_of_started_again(self):
        db.claim_scan_job("existing-job")

        with patch.object(mcp_server, "_scan_worker") as worker:
            response = json.loads(mcp_server.start_scan())

        self.assertEqual(response, {"job_id": "existing-job", "status": "running"})
        worker.assert_not_called()

    def test_auth_middleware_rejects_missing_or_wrong_token(self):
        async def downstream(scope, receive, send):
            await send({"type": "http.response.start", "status": 204, "headers": []})

        async def invoke(headers):
            messages = []

            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(message):
                messages.append(message)

            scope = {"type": "http", "headers": headers}
            await mcp_server.BearerTokenMiddleware(
                downstream, expected_token="secret"
            )(scope, receive, send)
            return messages

        missing = asyncio.run(invoke([]))
        wrong = asyncio.run(invoke([(b"authorization", b"Bearer wrong")]))

        self.assertEqual(missing[0]["status"], 401)
        self.assertEqual(wrong[0]["status"], 401)

    def test_dashboard_route_is_viewable_without_mcp_token(self):
        dashboard_path = Path(self.temp_dir.name) / "dashboard.html"
        dashboard_path.write_text("<html><body>Event Hunter</body></html>", encoding="utf-8")

        async def downstream(scope, receive, send):
            await send({"type": "http.response.start", "status": 204, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        async def invoke(path):
            messages = []

            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(message):
                messages.append(message)

            scope = {"type": "http", "method": "GET", "path": path, "headers": []}
            await mcp_server.DashboardMiddleware(downstream, dashboard_path)(scope, receive, send)
            return messages

        messages = asyncio.run(invoke("/dashboard.html"))
        self.assertEqual(messages[0]["status"], 200)
        self.assertEqual(messages[1]["body"], b"<html><body>Event Hunter</body></html>")


if __name__ == "__main__":
    unittest.main()
