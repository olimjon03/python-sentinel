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
from datetime import datetime, timezone
from sentinel.egress import HTTPSResult
from sentinel.postgres import create_monitor, record_result


class WorkspaceAPI(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        db = psycopg.connect(os.environ["SENTINEL_TEST_DSN"])
        self.addCleanup(db.close)
        self.addCleanup(db.rollback)
        root = Path(__file__).resolve().parents[1] / "migrations"
        for name in sorted(root.glob("00[1-9]_*.sql")):
            db.execute(name.read_text())
        db.execute((root / "010_traffic.sql").read_text())
        db.execute((root / "011_status.sql").read_text())
        db.execute((root / "012_admin.sql").read_text())
        self.db = db
        self.owner = uuid4()
        self.ws = start_workspace(db, self.owner, "Demo")
        url = "https://demo.example"
        self.monitor = monitor = create_monitor(db, self.ws, url)
        record_result(db, self.ws, monitor, HTTPSResult(url, True, 200, 2.0, None,
                                                          datetime(2030, 1, 1, tzinfo=timezone.utc)))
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
                expiry = datetime.fromisoformat(response.json()[0]["tls_expires_at"])
                self.assertEqual(expiry, datetime(2030, 1, 1, tzinfo=timezone.utc))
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

    async def test_monitor_lifecycle(self):
        target = self.db.execute(
            "INSERT INTO sentinel.approved_targets(workspace_id,target) VALUES (%s,%s) RETURNING id",
            (self.ws, "https://service.example/status"),
        ).fetchone()[0]
        path = self.path.split("/monitors/")[0] + "/monitors"
        args = self.db, self.ws, self.owner
        _, write = issue_key(*args, "monitors:write")
        _, read = issue_key(*args, "monitors:read")
        body = {"target_id": str(target), "interval_seconds": 60}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                     base_url="http://test") as client:
            client.headers["Authorization"] = "Bearer " + read
            self.assertEqual((await client.post(path, json=body)).status_code, 403)
            client.headers["Authorization"] = "Bearer " + write
            self.assertEqual((await client.post(path, json=dict(body, target_id=str(uuid4())))).status_code, 403)
            self.assertEqual((await client.post(path, json=dict(body, target="https://other.example"))).status_code, 422)
            created = await client.post(path, json=body)
            self.assertEqual(created.status_code, 201)
            self.assertTrue(created.json()["paused"])
            item = path + "/" + created.json()["id"]
            for paused in (False, True):
                state = await client.put(item + "/paused", params={"paused": paused})
                self.assertEqual(state.json(), {"paused": paused})
            self.assertEqual((await client.patch(item, json={"interval_seconds": 30})).status_code, 200)
            client.headers["Authorization"] = "Bearer " + read
            rows = (await client.get(path)).json()
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(r["domain_status"] == "unknown" for r in rows))
            for days, state in [(-1, "expired"), (10, "due_soon"), (60, "valid")]:
                self.db.execute("""UPDATE sentinel.approved_targets
                                   SET domain_expires_at=now()+make_interval(days => %s)
                                   WHERE id=%s""", (days, target))
                rows = (await client.get(path)).json()
                self.assertEqual(next(r for r in rows if r["id"] == created.json()["id"])["domain_status"], state)
            self.assertEqual(next(r for r in rows if r["id"] == created.json()["id"])["interval_seconds"], 30)
            client.headers["Authorization"] = "Bearer " + write
            self.assertEqual((await client.delete(item)).status_code, 204)
            self.assertEqual((await client.patch(item, json={"interval_seconds": 60})).status_code, 404)
            client.headers["Authorization"] = "Bearer " + read
            self.assertEqual(len((await client.get(path)).json()), 1)
            self.db.execute(
                """INSERT INTO sentinel.monitors(workspace_id,target,interval_seconds)
                   SELECT %s,'https://demo.example',60 FROM generate_series(1,99)""", (self.ws,))
            client.headers["Authorization"] = "Bearer " + write
            self.assertEqual((await client.post(path, json=body)).status_code, 409)
        self.auth.assert_not_called()

    @patch("sentinel.egress.socket.getaddrinfo", side_effect=TimeoutError)
    def test_dispatch_requires_active_monitor_and_current_approval(self, dns):
        from sentinel.egress import check_monitor, DestinationDenied

        url = "https://service.example/health"
        monitor = create_monitor(self.db, self.ws, url)
        args = self.db, self.ws, monitor, frozenset({"93.184.216.34"})
        self.db.execute("INSERT INTO sentinel.approved_targets(workspace_id,target) VALUES (%s,%s)",
                        (self.ws, url))
        with self.assertRaises(DestinationDenied):
            check_monitor(*args)
        dns.assert_not_called()
        self.db.execute("UPDATE sentinel.monitors SET paused=false WHERE id=%s", (monitor,))
        self.assertEqual(check_monitor(*args).error, "timeout")
        self.db.execute("UPDATE sentinel.approved_targets SET target=%s WHERE workspace_id=%s",
                        (url + "/new", self.ws))
        with self.assertRaises(DestinationDenied):
            check_monitor(*args)
        self.db.execute("UPDATE sentinel.approved_targets SET target=%s WHERE workspace_id=%s",
                        (url, self.ws))
        self.db.execute("UPDATE sentinel.monitors SET paused=true, archived_at=now() WHERE id=%s",
                        (monitor,))
        with self.assertRaises(DestinationDenied):
            check_monitor(*args)
        dns.assert_called_once()

    async def test_readiness_checks_schema_and_redacts_failures(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                     base_url="http://test") as client:
            result = await client.get("/ready")
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json(), {"status": "ready"})
            with patch("sentinel.workspace_api.psycopg.connect",
                       side_effect=psycopg.OperationalError("private fixture details")):
                failed = await client.get("/ready")
                self.assertEqual(failed.status_code, 503)
                self.assertEqual(failed.json(), {"status": "unavailable"})
                self.assertEqual(failed.headers["cache-control"], "no-store")
                self.assertEqual((await client.get("/health")).status_code, 200)
        self.auth.assert_not_called()

    async def test_saved_sample_assertions(self):
        _, key = issue_key(self.db, self.ws, self.owner, "results:read")
        self.path = self.path.removesuffix("results") + "assertions"
        self.assertEqual((await self.get()).status_code, 401)
        self.assertTrue((await self.get(key)).json()["passed"])
        self.path += "?expected_status=204&max_ms=1"
        failed = (await self.get(key)).json()
        self.assertFalse(failed["passed"])
        self.assertEqual(failed["checks"], {
            "healthy": True, "status_matches": False, "within_latency": False,
        })
        self.path = f"/workspaces/{self.ws}/monitors/{uuid4()}/assertions"
        self.assertIsNone((await self.get(key)).json()["passed"])
        self.path = f"/workspaces/{uuid4()}/monitors/{uuid4()}/assertions"
        self.assertEqual((await self.get(key)).status_code, 403)
        self.auth.assert_not_called()

    async def test_incident_lifecycle(self):
        args = self.db, self.ws, self.owner
        _, read = issue_key(*args, "results:read")
        _, write = issue_key(*args, "monitors:write")
        self.path = self.path.removesuffix("results") + "incidents"
        self.assertEqual((await self.get(read)).json(), [])

        def sample(ok):
            record_result(self.db, self.ws, self.monitor, HTTPSResult(
                "https://demo.example", ok, 200 if ok else 503, 9.0,
                None if ok else "http_error"))

        sample(False)
        sample(False)
        incident, = (await self.get(read)).json()
        self.assertEqual(incident["failures"], 2)
        self.assertIsNone(incident["acknowledged_at"])
        path = self.path + "/" + incident["id"] + "/acknowledge"
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                     base_url="http://test") as client:
            async def ack(token):
                return await client.put(path, headers={"Authorization": "Bearer " + token})

            self.assertEqual((await ack(read)).status_code, 403)
            first = await ack(write)
            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.json(), (await ack(write)).json())
            sample(True)
            sample(True)
            self.assertEqual((await ack(write)).status_code, 404)
        sample(False)
        new, old = (await self.get(read)).json()
        self.assertNotEqual(new["id"], old["id"])
        self.assertIsNone(new["recovered_at"])
        self.assertIsNotNone(old["recovered_at"])
        self.assertEqual(old["acknowledged_at"], first.json()["acknowledged_at"])

    async def test_notification_settings(self):
        args = self.db, self.ws, self.owner
        _, read = issue_key(*args, "monitors:read")
        _, write = issue_key(*args, "monitors:write")
        self.path = self.path.removesuffix("results") + "notifications"
        defaults = (await self.get(read)).json()
        self.assertEqual(len(defaults), 5)
        self.assertEqual({r["channel"] for r in defaults if r["enabled"]}, {"email", "telegram"})
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                     base_url="http://test") as client:
            async def save(token, seconds):
                return await client.put(self.path + "/slack",
                                        headers={"Authorization": "Bearer " + token},
                                        json={"enabled": True, "cooldown_seconds": seconds})
            self.assertEqual((await save(read, 30)).status_code, 403)
            self.assertEqual((await save(write, 86401)).status_code, 422)
            self.assertEqual((await save(write, 30)).status_code, 200)
        self.assertIn({"channel": "slack", "enabled": True, "cooldown_seconds": 30},
                      (await self.get(read)).json())
        self.path = self.path.replace(str(self.monitor), str(uuid4()))
        self.assertEqual((await self.get(read)).status_code, 404)

    async def test_analysis_scope(self):
        args = self.db, self.ws, self.owner
        _, read = issue_key(*args, "results:read")
        _, wrong = issue_key(*args, "monitors:read")
        self.path = self.path.removesuffix("results") + "analysis"
        self.assertEqual((await self.get(wrong)).status_code, 403)
        result = await self.get(read)
        self.assertEqual(result.json()["latest"], "passed")
        self.assertEqual(result.json()["checks"], 1)
        self.assertIn("no-store", result.headers["cache-control"])
        self.assertNotIn("demo.example", result.text)
        self.path = self.path.replace(str(self.ws), str(uuid4()))
        self.assertEqual((await self.get(read)).status_code, 403)

    async def test_traffic_window(self):
        args = self.db, self.ws, self.owner
        _, read = issue_key(*args, "results:read")
        _, write = issue_key(*args, "monitors:write")
        base = self.path.removesuffix("results")
        self.path = base + "analysis"
        now = self.db.execute("SELECT floor(extract(epoch FROM now())/60)::bigint").fetchone()[0]
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                     base_url="http://test") as client:
            async def put(age, count, token=write):
                result = await client.put(base + "traffic", headers={"Authorization": "Bearer " + token},
                                          json={"minute": now - age, "requests": count})
                return result.status_code

            self.assertEqual(await put(1, 300, read), 403)
            for age, count in [(0, 0), (61, 0), (1, -1), (1, True)]:
                self.assertEqual(await put(age, count), 422)
            for age in range(1, 26):
                if age != 10:
                    self.assertEqual(await put(age, 300 if age <= 5 else 100), 200)
            self.assertEqual(await put(1, 300), 200)
            self.assertEqual(await put(1, 301), 409)
            self.assertIsNone((await self.get(read)).json()["anomalies"]["requests_per_minute"])
            self.assertEqual(await put(10, 0), 200)
            report = (await self.get(read)).json()
            self.assertEqual(report["checks"], 1)
            self.assertEqual(report["anomalies"]["requests_per_minute"],
                             {"direction": "high", "baseline": 100, "recent": 300})

    async def test_status_opt_in(self):
        self.auth.return_value = httpx.Response(200, json={"id": str(self.owner)},
                                                request=httpx.Request("GET", "https://fixture.example"))
        _, write = issue_key(self.db, self.ws, self.owner, "monitors:write")
        route = self.path.removesuffix("results") + "status-page"
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                     base_url="http://test") as client:
            async def change(label, token="session.fixture"):
                return await client.put(route, params={"label": label},
                                        headers={"Authorization": "Bearer " + token})
            self.assertEqual((await change("API", write)).status_code, 403)
            self.assertEqual((await change("private.example")).status_code, 422)
            self.assertEqual((await client.get(f"/status/{uuid4()}")).status_code, 404)
            path = (await change("API")).json()["path"]
            record_result(self.db, self.ws, self.monitor,
                          HTTPSResult("https://demo.example", False, None, 1234, "timeout"))
            page = await client.get(path)
            self.assertEqual(page.status_code, 200)
            self.assertIn("no-store", page.headers["cache-control"])
            for value in ("API", "Paused", "Ongoing"):
                self.assertIn(value, page.text)
            for value in ("demo.example", "timeout", str(self.ws), str(self.monitor)):
                self.assertNotIn(value, page.text)
            self.assertEqual((await change("Hidden")).status_code, 200)
            self.assertEqual((await client.get(path)).status_code, 404)

    async def test_admin_controls(self):
        base = f"/workspaces/{self.ws}/admin"
        member = uuid4()
        key, old = issue_key(self.db, self.ws, self.owner, "results:read")

        def login(user):
            self.auth.return_value = httpx.Response(200, json={"id": str(user)},
                                                    request=httpx.Request("GET", "https://fixture.example"))

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                     headers={"Authorization": "Bearer session.fixture"},
                                     base_url="http://test") as client:
            for role in ("viewer", "editor"):
                login(self.owner)
                self.assertEqual((await client.put(f"{base}/members/{member}?role={role}")).status_code, 200)
                login(member)
                self.assertEqual((await client.get(base)).status_code, 403)
                self.assertEqual((await client.post(f"{base}/keys/{key}/rotate")).status_code, 403)
            login(self.owner)
            self.assertEqual((await client.put(f"{base}/members/{self.owner}?role=viewer")).status_code, 409)
            self.assertEqual((await client.put(base + "/audit-window?days=7")).status_code, 200)
            rotation = await client.post(f"{base}/keys/{key}/rotate")
            self.assertIn("no-store", rotation.headers["cache-control"])
            token = rotation.json()["token"]
            self.assertEqual((await self.get(old)).status_code, 403)
            self.assertEqual((await self.get(token)).status_code, 200)
            self.assertEqual((await client.post(f"{base}/keys/{key}/rotate")).status_code, 404)
            replacement = rotation.json()["id"]
            self.assertEqual((await client.post(f"{base}/keys/{replacement}/revoke")).status_code, 200)
            self.assertEqual((await self.get(token)).status_code, 403)
            result = await client.get(base)
            self.assertNotIn("snt_", result.text)
            self.assertNotIn("digest", result.text)
            self.assertEqual(result.json()["visible_days"], 7)
            self.assertEqual([r["action"] for r in result.json()["events"]],
                             ["revoke", "rotate", "retention", "editor", "viewer"])
            self.db.execute("UPDATE sentinel.admin_events SET occurred_at=now()-interval '8 days'")
            self.assertEqual((await client.get(base)).json()["events"], [])

    def fixture_worker(self):
        self.enterContext(patch.dict(os.environ, SENTINEL_ALLOWED_IPV4="192.0.2.1",
                                     SENTINEL_NOTIFICATION_PREVIEW="1"))
        self.enterContext(patch("sentinel.worker.connect", return_value=nullcontext(self.db)))
        return self.enterContext(patch("sentinel.worker.run_check.apply_async"))

    async def test_outage_through_recovery(self):
        from sentinel.worker import notification_preview, run_check, tick

        dispatch = self.fixture_worker()
        url = "https://fixture.example/check"
        target = self.db.execute(
            "INSERT INTO sentinel.approved_targets(workspace_id,target) VALUES (%s,%s) RETURNING id",
            (self.ws, url),
        ).fetchone()[0]
        down = HTTPSResult(url, False, 503, 90.0, "http_error")
        up = HTTPSResult(url, True, 200, 10.0, None)
        probe = self.enterContext(patch("sentinel.worker.check_monitor", side_effect=[down, down, up]))
        self.auth.return_value = httpx.Response(200, json={"id": str(self.owner)},
                                                request=httpx.Request("GET", "https://fixture.example"))
        collection = f"/workspaces/{self.ws}/monitors"
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                     base_url="http://test") as client:
            client.headers["Authorization"] = "Bearer session.fixture"
            created = await client.post(collection, json={"target_id": str(target), "interval_seconds": 30})
            monitor = created.json()["id"]
            item = collection + "/" + monitor
            self.assertEqual(tick(), 0)
            page = (await client.put(item + "/status-page?label=API")).json()["path"]
            self.assertEqual((await client.put(item + "/paused?paused=false")).status_code, 200)

            for index, expected in enumerate(("Disrupted", "Disrupted", "Operational")):
                if index:
                    self.db.execute("""UPDATE sentinel.monitors
                        SET last_started_at=clock_timestamp()-interval '31 seconds' WHERE id=%s""",
                                    (monitor,))
                self.assertEqual(tick(), 1)
                args = dispatch.call_args.kwargs["args"]
                self.assertEqual(args, (str(self.ws), monitor))
                self.assertEqual(run_check(*args), "saved")
                self.assertEqual(run_check(*args), "skipped")
                self.assertEqual(notification_preview(), (2, 0, 2)[index])
                snapshot = await client.get(page)
                self.assertIn(expected, snapshot.text)
                self.assertNotIn("fixture.example", snapshot.text)
                incident, = (await client.get(item + "/incidents")).json()
                if index == 0:
                    original = incident["id"]
                    ack = await client.put(item + "/incidents/" + original + "/acknowledge")
                    self.assertEqual(ack.status_code, 200)
                self.assertEqual(incident["id"], original)
                self.assertEqual(incident["recovered_at"] is not None, index == 2)

            self.assertEqual(probe.call_count, 3)
            self.assertEqual(incident["failures"], 2)
            self.assertIsNotNone(incident["acknowledged_at"])
            report = (await client.get(item + "/analysis")).json()
            self.assertEqual((report["checks"], report["failures"], report["latest"]), (3, 2, "passed"))
            self.assertEqual((await client.get(item + "/results?limit=101")).status_code, 422)
            client.headers.clear()
            self.assertEqual((await client.get(item + "/results")).status_code, 401)
            self.assertEqual((await client.get(page)).status_code, 200)

    async def test_scheduler_batch_bound(self):
        from sentinel.worker import tick

        dispatch = self.fixture_worker()
        self.db.execute("""INSERT INTO sentinel.approved_targets(workspace_id,target)
            SELECT %s, 'https://fixture.example/' || n FROM generate_series(1,101) AS n""", (self.ws,))
        self.db.execute("""INSERT INTO sentinel.monitors(workspace_id,target,interval_seconds,paused)
            SELECT workspace_id,target,60,false FROM sentinel.approved_targets""")
        self.assertEqual(tick(), 100)
        self.assertEqual(dispatch.call_count, 100)
        self.assertEqual(len({call.kwargs["args"] for call in dispatch.call_args_list}), 100)
