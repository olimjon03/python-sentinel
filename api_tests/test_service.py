import json
import os
import socket
import threading
import time
import unittest
from http.client import HTTPConnection
from unittest.mock import patch

import uvicorn

from sentinel.api import VERSION, create_app


class ServiceTests(unittest.TestCase):
    @patch.dict(os.environ, {"SENTINEL_API_SCHEMA": "invalid"})
    def test_invalid_settings_fail_before_serving(self):
        with self.assertRaisesRegex(ValueError, "SENTINEL_API_SCHEMA"):
            create_app()

    @patch.dict(os.environ, {"SENTINEL_API_SCHEMA": "1"})
    def test_opt_in_schema(self):
        app = create_app()
        self.assertEqual(app.openapi_url, "/openapi.json")
        self.assertEqual(app.openapi()["info"]["version"], VERSION)

    def test_local_server(self):
        with patch.dict(os.environ, {}, clear=True):
            app = create_app()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            host, port = sock.getsockname()
            server = uvicorn.Server(uvicorn.Config(app, log_level="error", loop="asyncio"))
            worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            worker.start()
            try:
                deadline = time.monotonic() + 5
                while worker.is_alive() and not server.started and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue(server.started)
                for method, path, status, expected in [
                    ("GET", "/health", 200, {"status": "ok"}),
                    ("GET", "/version", 200, {"version": VERSION}),
                    ("POST", "/health", 405, None),
                    ("GET", "/openapi.json", 404, None),
                    ("GET", "/missing", 404, None),
                ]:
                    with self.subTest(method=method, path=path):
                        conn = HTTPConnection(host, port, timeout=3)
                        try:
                            conn.request(method, path)
                            response = conn.getresponse()
                            self.assertEqual(response.status, status)
                            body = json.loads(response.read())
                            if expected is not None:
                                self.assertEqual(body, expected)
                        finally:
                            conn.close()
            finally:
                server.should_exit = True
                worker.join(5)
                self.assertFalse(worker.is_alive())
