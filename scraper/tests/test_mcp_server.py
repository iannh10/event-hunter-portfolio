import asyncio
import base64
from io import BytesIO
import json
import os
import tempfile
import threading
import time
import unittest
from urllib.parse import parse_qs, urlencode, urlsplit
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

import db
from scraper import mcp_server


class McpServerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "conferences.db"
        self.db_path.touch()
        self.original_mcp_db_path = mcp_server.DB_PATH
        self.original_export_path = mcp_server.DEFAULT_EXPORT_PATH
        self.original_db_path = db.DB_PATH
        mcp_server.DB_PATH = self.db_path
        mcp_server.DEFAULT_EXPORT_PATH = Path(self.temp_dir.name) / "Event Hunter.xlsx"
        db.DB_PATH = self.db_path
        db.init_db()

    def tearDown(self):
        mcp_server.DB_PATH = self.original_mcp_db_path
        mcp_server.DEFAULT_EXPORT_PATH = self.original_export_path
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

    def test_profile_scans_persist_profile_id_in_job_status(self):
        profile_id = mcp_server.create_targeting_profile(
            "Healthcare Northeast", ["healthcare"], target_states=["NY"]
        )

        with patch.object(mcp_server, "_scan_worker"):
            response = json.loads(mcp_server.start_scan(profile_id=profile_id))

        self.assertEqual(response["profile_id"], profile_id)
        status = json.loads(mcp_server.get_scan_status(response["job_id"]))
        self.assertEqual(status["profile_id"], profile_id)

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

    def test_dashboard_scan_routes_require_basic_auth_and_reuse_running_job(self):
        async def downstream(scope, receive, send):
            await send({"type": "http.response.start", "status": 204, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        async def invoke(path, method, headers):
            messages = []

            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(message):
                messages.append(message)

            scope = {
                "type": "http",
                "method": method,
                "path": path,
                "headers": headers,
            }
            await mcp_server.DashboardMiddleware(
                downstream,
                Path(self.temp_dir.name) / "dashboard.html",
            )(scope, receive, send)
            return messages

        encoded = base64.b64encode(b"siara:correct-horse").decode("ascii")
        auth_headers = [(b"authorization", f"Basic {encoded}".encode("ascii"))]
        credentials = {
            "MCP_DOWNLOAD_USERNAME": "siara",
            "MCP_DOWNLOAD_PASSWORD": "correct-horse",
        }
        with patch.dict(os.environ, credentials, clear=False):
            unauthorized = asyncio.run(invoke(mcp_server.SCAN_START_PATH, "POST", []))
            self.assertEqual(unauthorized[0]["status"], 401)

            worker_called = threading.Event()

            def fake_worker(job_id, with_aggregators):
                worker_called.set()

            with patch.object(mcp_server, "_scan_worker", side_effect=fake_worker) as worker:
                started = asyncio.run(invoke(mcp_server.SCAN_START_PATH, "POST", auth_headers))
                self.assertTrue(worker_called.wait(1))
                worker.assert_called_once()
            self.assertEqual(started[0]["status"], 200)
            started_payload = json.loads(started[1]["body"])
            self.assertEqual(started_payload["status"], "running")

            repeated = asyncio.run(invoke(mcp_server.SCAN_START_PATH, "POST", auth_headers))
            repeated_payload = json.loads(repeated[1]["body"])
            self.assertEqual(repeated_payload, started_payload)

            status_path = f"{mcp_server.SCAN_STATUS_PREFIX}{started_payload['job_id']}"
            unauthorized_status = asyncio.run(invoke(status_path, "GET", []))
            self.assertEqual(unauthorized_status[0]["status"], 401)
            status = asyncio.run(invoke(status_path, "GET", auth_headers))
            status_payload = json.loads(status[1]["body"])
            self.assertEqual(status_payload["job_id"], started_payload["job_id"])
            self.assertEqual(status_payload["status"], "running")

    def test_workbook_download_requires_basic_auth_and_serves_attachment(self):
        async def downstream(scope, receive, send):
            await send({"type": "http.response.start", "status": 204, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        async def invoke(headers):
            messages = []

            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(message):
                messages.append(message)

            scope = {
                "type": "http",
                "method": "GET",
                "path": mcp_server.DOWNLOAD_PATH,
                "headers": headers,
            }
            await mcp_server.DashboardMiddleware(
                downstream,
                Path(self.temp_dir.name) / "dashboard.html",
            )(scope, receive, send)
            return messages

        credentials = {
            "MCP_DOWNLOAD_USERNAME": "siara",
            "MCP_DOWNLOAD_PASSWORD": "correct-horse",
        }
        with patch.dict(os.environ, credentials, clear=False):
            unauthorized = asyncio.run(invoke([]))
            self.assertEqual(unauthorized[0]["status"], 401)

            encoded = base64.b64encode(b"siara:correct-horse").decode("ascii")
            authorized = asyncio.run(invoke([(b"authorization", f"Basic {encoded}".encode("ascii"))]))
            self.assertEqual(authorized[0]["status"], 200)
            response_headers = dict(authorized[0]["headers"])
            self.assertEqual(response_headers[b"content-type"], b"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.assertEqual(response_headers[b"content-disposition"], b'attachment; filename="Event_Hunter.xlsx"')
            workbook_bytes = b"".join(
                message["body"]
                for message in authorized
                if message["type"] == "http.response.body"
            )
            workbook = load_workbook(BytesIO(workbook_bytes), read_only=True)
            self.assertEqual(
                workbook.sheetnames,
                ["Events Calendar", "Speaker Leads", "Exhibitor Leads", "Change Log"],
            )
            workbook.close()
            self.assertFalse(mcp_server.DEFAULT_EXPORT_PATH.exists())

    def test_oauth_discovery_and_pkce_flow(self):
        async def downstream(scope, receive, send):
            await send({"type": "http.response.start", "status": 204, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        async def invoke(path, method="GET", query="", body=b"", headers=None):
            messages = []
            sent = False

            async def receive():
                nonlocal sent
                if sent:
                    return {"type": "http.request", "body": b"", "more_body": False}
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}

            async def send(message):
                messages.append(message)

            scope = {
                "type": "http",
                "method": method,
                "path": path,
                "query_string": query.encode("utf-8"),
                "headers": headers or [],
            }
            await mcp_server.OAuthMiddleware(downstream)(scope, receive, send)
            return messages

        with patch.dict(
            os.environ,
            {
                "MCP_PUBLIC_URL": "https://event-hunter.example",
                "MCP_OAUTH_USERNAME": "siara",
                "MCP_OAUTH_PASSWORD": "correct-horse",
            },
            clear=False,
        ):
            metadata = asyncio.run(invoke("/.well-known/oauth-authorization-server"))
            self.assertEqual(metadata[0]["status"], 200)
            metadata_body = json.loads(metadata[1]["body"])
            self.assertEqual(metadata_body["registration_endpoint"], "https://event-hunter.example/oauth/register")
            self.assertEqual(metadata_body["code_challenge_methods_supported"], ["S256"])

            client_metadata = {
                "client_name": "Claude",
                "redirect_uris": ["https://claude.ai/api/mcp/auth_callback"],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            }
            registered = asyncio.run(
                invoke(
                    "/oauth/register",
                    method="POST",
                    body=json.dumps(client_metadata).encode("utf-8"),
                    headers=[(b"content-type", b"application/json")],
                )
            )
            self.assertEqual(registered[0]["status"], 201)
            client = json.loads(registered[1]["body"])

            verifier = "a" * 64
            authorize_params = {
                "response_type": "code",
                "client_id": client["client_id"],
                "redirect_uri": client_metadata["redirect_uris"][0],
                "code_challenge": mcp_server._pkce_challenge(verifier),
                "code_challenge_method": "S256",
                "scope": "mcp:tools offline_access",
                "resource": "https://event-hunter.example/mcp",
                "state": "state-123",
            }
            login_page = asyncio.run(
                invoke("/oauth/authorize", query=urlencode(authorize_params))
            )
            self.assertEqual(login_page[0]["status"], 200)
            self.assertIn(b"Sign in to Event Hunter", login_page[1]["body"])

            authorize_params.update(
                {"username": "siara", "password": "correct-horse", "consent": "allow"}
            )
            authorized = asyncio.run(
                invoke(
                    "/oauth/authorize",
                    method="POST",
                    body=urlencode(authorize_params).encode("utf-8"),
                    headers=[(b"content-type", b"application/x-www-form-urlencoded")],
                )
            )
            self.assertEqual(authorized[0]["status"], 302)
            location = dict(authorized[0]["headers"])[b"location"].decode("utf-8")
            redirect_values = parse_qs(urlsplit(location).query)
            self.assertEqual(redirect_values["state"], ["state-123"])

            token_params = {
                "grant_type": "authorization_code",
                "code": redirect_values["code"][0],
                "redirect_uri": client_metadata["redirect_uris"][0],
                "client_id": client["client_id"],
                "code_verifier": verifier,
            }
            tokens = asyncio.run(
                invoke(
                    "/oauth/token",
                    method="POST",
                    body=urlencode(token_params).encode("utf-8"),
                    headers=[(b"content-type", b"application/x-www-form-urlencoded")],
                )
            )
            self.assertEqual(tokens[0]["status"], 200)
            token_body = json.loads(tokens[1]["body"])
            self.assertEqual(token_body["token_type"], "Bearer")
            self.assertTrue(token_body["refresh_token"])
            self.assertTrue(
                mcp_server._oauth_row_token_valid("oauth_access_tokens", token_body["access_token"])
            )

    def test_oauth_bearer_token_is_accepted_by_mcp_auth(self):
        token = "oauth-token"
        with patch.object(mcp_server, "_oauth_row_token_valid", return_value=True):
            messages = []

            async def downstream(scope, receive, send):
                await send({"type": "http.response.start", "status": 204, "headers": []})

            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(message):
                messages.append(message)

            asyncio.run(
                mcp_server.BearerTokenMiddleware(downstream, expected_token="static-secret")(
                    {"type": "http", "headers": [(b"authorization", f"Bearer {token}".encode())]},
                    receive,
                    send,
                )
            )
            self.assertEqual(messages[0]["status"], 204)


if __name__ == "__main__":
    unittest.main()
