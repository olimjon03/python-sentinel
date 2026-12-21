import os
from pathlib import Path
import unittest
from uuid import uuid4

import psycopg

from sentinel.access import (add_member, issue_key, require_key, require_member,
                             revoke_key, start_workspace)


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.db = psycopg.connect(os.environ["SENTINEL_TEST_DSN"])
        self.addCleanup(self.db.close)
        self.addCleanup(self.db.rollback)
        root = Path(__file__).resolve().parents[1] / "migrations"
        for migration in ("001_monitoring.sql", "002_access.sql"):
            self.db.execute((root / migration).read_text())
        self.owner, self.viewer, self.editor = uuid4(), uuid4(), uuid4()
        self.ws = start_workspace(self.db, self.owner, "Demo")
        self.other = start_workspace(self.db, self.viewer, "Other")
        add_member(self.db, self.ws, self.owner, self.viewer, "viewer")
        add_member(self.db, self.ws, self.owner, self.editor, "editor")

    def test_roles_are_workspace_specific(self):
        require_member(self.db, self.ws, self.viewer, "results:read")
        require_member(self.db, self.ws, self.editor, "monitors:write")
        for ws, actor, action in [
            (self.ws, self.viewer, "monitors:write"),
            (self.other, self.owner, "results:read"),
            (self.ws, self.owner, "unknown"),
        ]:
            with self.assertRaises(PermissionError):
                require_member(self.db, ws, actor, action)
        with self.assertRaises(PermissionError):
            add_member(self.db, self.ws, self.editor, uuid4(), "editor")
        with self.assertRaises(PermissionError):
            issue_key(self.db, self.ws, self.viewer, "results:read")
        with self.assertRaises(ValueError):
            issue_key(self.db, self.ws, self.owner, "team:manage")

    def test_key_scope_and_revocation(self):
        key, token = issue_key(self.db, self.ws, self.owner, "results:read")
        require_key(self.db, self.ws, token, "results:read")
        for ws, value, action in [
            (self.other, token, "results:read"),
            (self.ws, token, "monitors:write"),
            (self.ws, "snt_" + "x" * 43, "results:read"),
        ]:
            with self.assertRaises(PermissionError):
                require_key(self.db, ws, value, action)
        with self.assertRaises(PermissionError):
            revoke_key(self.db, self.ws, self.editor, key)
        revoke_key(self.db, self.ws, self.owner, key)
        with self.assertRaises(PermissionError):
            require_key(self.db, self.ws, token, "results:read")

    def test_owner_demotion_disables_key(self):
        _, token = issue_key(self.db, self.ws, self.owner, "monitors:write")
        self.db.execute("UPDATE sentinel.memberships SET role='viewer' WHERE user_id=%s",
                        (self.owner,))
        with self.assertRaises(PermissionError):
            require_key(self.db, self.ws, token, "monitors:write")
