from contextlib import nullcontext
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx
import psycopg

from sentinel.access import issue_key, revoke_key, start_workspace
from sentinel.api import create_app
from sentinel.checker import CheckResult
from sentinel.postgres import create_monitor, record_result


class WorkspaceAPI(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        db = psycopg.connect(os.environ["SENTINEL_TEST_DSN"])
        self.addCleanup(db.close)
        self.addCleanup(db.rollback)
        for name in ("001_monitoring.sql", "002_access.sql"):
            db.execute((Path(__file__).resolve().parents[1] / "migrations" / name).read_text())
        self.db = db
        self.owner = uuid4()
        self.ws = start_workspace(db, self.owner, "Demo")
        url = "https://demo.example"
        monitor = create_monitor(db, self.ws, url)
        record_result(db, self.ws, monitor, CheckResult(url, True, 200, 2.0, None))
        self.path = f"/workspaces/{self.ws}/monitors/{monitor}/results"
        with patch.dict(os.environ, SENTINEL_DATABASE_URL="fixture",
                        SENTINEL_SUPABASE_URL="https://fixture.supabase.co",
                        SENTINEL_SUPABASE_PUBLISHABLE_KEY="sb_publishable_fixture"):
            self.app = create_app()
        self.auth = self.enterContext(patch("sentinel.workspace_api.httpx.get"))
        self.enterContext(patch("sentinel.workspace_api.psycopg.connect", return_value=nullcontext(db)))

    async def get(self, token=None):
        headers = {"Authorization": "Bearer " + token} if token else {}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                     base_url="http://test") as client:
            return await client.get(self.path, headers=headers)

    async def test_session(self):
        self.assertEqual((await self.get()).status_code, 401)
        self.auth.assert_not_called()
        for user, expected in [(self.owner, 200), (uuid4(), 403)]:
            self.auth.return_value = httpx.Response(200, json={"id": str(user)},
                                                    request=httpx.Request("GET", "https://fixture.example"))
            response = await self.get("session.fixture")
            self.assertEqual(response.status_code, expected)
            if expected == 200:
                self.assertTrue(response.json()[0]["healthy"])
                self.assertIn("no-store", response.headers["cache-control"])
        self.auth.return_value = httpx.Response(401)
        self.assertEqual((await self.get("invalid")).status_code, 401)
        self.auth.side_effect = httpx.TimeoutException("private")
        response = await self.get("session.fixture")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private", response.text)

    async def test_scoped_key(self):
        args = self.db, self.ws, self.owner
        key, token = issue_key(*args, "results:read")
        self.assertEqual((await self.get(token)).status_code, 200)
        revoke_key(*args, key)
        self.assertEqual((await self.get(token)).status_code, 403)
        _, wrong = issue_key(*args, "monitors:write")
        self.assertEqual((await self.get(wrong)).status_code, 403)
        self.auth.assert_not_called()
