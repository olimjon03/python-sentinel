import json
import os
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from sentinel.workspace_api import install_routes


class AnalysisRouteTests(unittest.TestCase):
    def setUp(self):
        self.url = f"/workspaces/{uuid4()}/monitors/{uuid4()}/analysis"
        self.enterContext(patch.dict(os.environ, SENTINEL_DATABASE_URL="dbname=postgres",
                                     SENTINEL_SUPABASE_URL="https://fixture.supabase.co",
                                     SENTINEL_SUPABASE_PUBLISHABLE_KEY="sb_publishable_fixture"))
        self.connection = self.enterContext(patch("sentinel.workspace_api.psycopg.connect"))
        self.connection.return_value.__enter__.return_value.execute.return_value.fetchall.return_value = []
        self.key = self.enterContext(patch("sentinel.workspace_api.require_key"))
        self.rows = self.enterContext(patch("sentinel.workspace_api.recent_results", return_value=[
            {"healthy": False, "error": "timeout", "url": "private.example"},
            {"healthy": False, "status_code": 503, "error": "private data"},
        ]))

    def client(self, **config):
        app = FastAPI()
        install_routes(app, **config)
        return self.enterContext(TestClient(app, headers={"Authorization": "Bearer snt_fixture"}))

    def test_provider_receives_counts_after_connection_release(self):
        for provider in ("openai", "deepseek"):
            self.connection.reset_mock()
            chat = MagicMock()
            client = self.client(analyst_provider=provider, analyst_model="fixture", analyst_client=chat)
            choice = MagicMock(finish_reason="stop")
            choice.message.content = "server_error"
            choice.message.refusal = None
            send = chat.chat.completions.create
            send.return_value.choices = [choice]
            released = []
            send.side_effect = lambda **kw: released.append(
                self.connection.return_value.__exit__.called) or send.return_value
            response = client.get(self.url)
            self.assertEqual(released, [True])
            self.assertEqual(response.json()["source"], provider)
            self.assertEqual(response.json()["priority"], "server_error")
            messages = send.call_args.kwargs["messages"]
            self.assertEqual(json.loads(messages[1]["content"]), {"server_error": 1, "timeout": 1})
            self.assertNotIn("private", str(messages) + response.text)
            self.assertIn("no-store", response.headers["cache-control"])

    def test_offline_default_and_denied_access(self):
        client = self.client()
        expected = client.get(self.url + "?provider=openai&model=fixture").json()
        self.assertEqual(expected["source"], "offline")
        chat = MagicMock()
        send = chat.chat.completions.create
        send.side_effect = TimeoutError("private data")
        client = self.client(analyst_provider="deepseek", analyst_model="fixture", analyst_client=chat)
        self.assertEqual(client.get(self.url).json(), expected)
        send.assert_called_once()
        self.key.side_effect = PermissionError
        self.rows.reset_mock()
        self.assertEqual(client.get(self.url).status_code, 403)
        self.rows.assert_not_called()
        send.assert_called_once()
