# Sentinel dashboard

With Node 22 or 24, run `npm ci`, `npm run build` and `npm start` in web/.
Open http://127.0.0.1:3000. With no public settings the dashboard runs
a synthetic demo. Its controls only change in-memory examples.

For local workspace mode, start the configured FastAPI service on
127.0.0.1:8000. Set these public build variables in web/.env.local and rebuild.

- NEXT_PUBLIC_SUPABASE_URL
- NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
- NEXT_PUBLIC_WORKSPACE_ID (the UUID of a provisioned workspace)

Use the same project as FastAPI. Configure the exact dashboard origin plus
/auth/callback as an allowed Google sign-in redirect. Use only the public
publishable key here. Never put a database URL or service key in this app.

Workspace requests use the local /api/workspaces rewrite. An operator must
approve a target and supply its UUID before creation. New monitors start
paused. Resume enables checks if a worker is running. Archive retains results.
Domain badges use operator-supplied registration dates. Use Refresh to reload.
