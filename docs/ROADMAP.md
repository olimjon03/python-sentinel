# Daily development roadmap

Keep each increment small, testable and useful. This is a backlog, not a promise of a contribution every calendar day.

- [x] Day 1: one-shot Python checker, sanitized diagnostics, CLI, network-free tests and CI.
- [x] Day 2: opt-in `--save` persists check results in project-local SQLite, with UTC timestamps, append-only writes and mocked regression tests.
- [x] Day 3: read-only history reader and `--history` CLI with bounded rows, no network requests and missing/corrupt database handling.
- [ ] Add a read-only local dashboard using the history reader.
- [ ] Add accessibility and responsive layouts; clearly label demo data.
- [ ] Add mocked outage and recovery history with chart/table alternatives.
- [ ] Build a static demonstration dashboard for free GitHub Pages deployment. A static demo will not perform live checks.
- [ ] Investigate authenticated live monitoring hosting separately; no paid service without approval.
- [ ] Add bounded concurrent checks and manual stop controls.
- [ ] Add opt-in notifications only after explicit recipient/channel approval.

## Release gate

A normal daily change uses a feature branch and a pull request. Merge only after current-head CI passes, preserve unrelated work and never force push. Deploy only an existing verified demo to the already approved free hosting target. Do not pretend a static demo is a continuously running Python service.
