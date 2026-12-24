import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from sentinel.api import create_app


class StreamTests(unittest.TestCase):
    def setUp(self):
        with patch.dict("os.environ", SENTINEL_DATABASE_URL="fixture",
                        SENTINEL_SUPABASE_URL="https://fixture.supabase.co",
                        SENTINEL_SUPABASE_PUBLISHABLE_KEY="sb_publishable_fixture"):
            self.client = TestClient(create_app())
        self.workspace, self.monitor = uuid4(), uuid4()
        self.path = f"/workspaces/{self.workspace}/monitors/{self.monitor}/stream"

    def connect(self):
        return self.client.websocket_connect(self.path, headers={"origin": "http://127.0.0.1:3000"})

    def test_origin_and_bad_frame(self):
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect(self.path):
                self.fail()
        with self.connect() as socket:
            socket.send_text("invalid")
            self.assertEqual(socket.receive()["code"], 1008)

    @patch("sentinel.workspace_api.psycopg.connect")
    @patch("sentinel.workspace_api.require_key")
    @patch("sentinel.workspace_api.recent_results")
    def test_reconnect_and_revocation(self, recent, check, connect):
        db = connect.return_value.__enter__.return_value
        for snapshot in ([], [{"id": 3}]):
            recent.return_value = snapshot
            with self.connect() as socket:
                socket.send_text("Bearer snt_fixture")
                self.assertEqual(socket.receive_json(), snapshot)
                check.assert_called_with(db, self.workspace, "snt_fixture", "results:read")
                recent.assert_called_with(db, self.workspace, self.monitor, 100)
        check.side_effect = PermissionError
        with self.connect() as socket:
            socket.send_text("Bearer snt_fixture")
            self.assertEqual(socket.receive()["code"], 1008)
        self.assertEqual(recent.call_count, 2)
