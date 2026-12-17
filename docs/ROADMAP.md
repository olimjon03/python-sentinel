# Daily development roadmap

Keep each increment small, testable and useful. This is a backlog, not a promise of a contribution every calendar day.

- [x] Day 1: one-shot Python checker, sanitized diagnostics, CLI, network-free tests and CI.
- [x] Day 2: opt-in `--save` persists check results in project-local SQLite, with UTC timestamps, append-only writes and mocked regression tests.
- [x] Day 3: read-only history reader and `--history` CLI with bounded rows, no network requests and missing/corrupt database handling.
- [x] Day 4: read-only local dashboard on IPv4 loopback, backed by the history reader; GET-only routes, Host/Origin validation, bounded rows, and no background checks.
- [x] Add accessible labels and focus states, responsive narrow-screen layout, reduced-motion support, and clear local-only/read-only status text.
- [x] Add a clearly labeled synthetic outage/recovery demo, accessible chart and equivalent results table; demo data never runs or claims real checks.
- [x] Build a static demonstration dashboard in `docs/demo` suitable for GitHub Pages. It uses synthetic data only and performs no live checks.
- [x] Investigate authenticated live monitoring hosting separately. See [design](live-monitoring-design.md); hosted execution remains deferred.
- [x] Add opt-in bounded one-shot batch checks with a stop event. In-flight requests finish using the existing socket timeout.
- [ ] Add opt-in notifications only after explicit recipient/channel approval.

## Release gate

A normal daily change uses a feature branch and a pull request. Merge only after current-head CI passes, preserve unrelated work and never force push. Deploy only an existing verified demo to the already approved free hosting target. Do not pretend a static demo is a continuously running Python service.
