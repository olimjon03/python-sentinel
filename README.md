# Python Sentinel

> **Website & API Monitoring · Incident Management · AI-assisted Diagnostics**

[**Open live demo**](https://python-sentinel.vercel.app) · [한국어](README.ko.md) · [Local setup](docs/RELEASE.md) · [Technical reference](docs/OPERATOR_REFERENCE.md)

| Product | Frontend | Backend | Infrastructure |
|---|---|---|---|
| Local release candidate | Next.js · TypeScript | Python · FastAPI | PostgreSQL · Redis · Celery |

---

## 1. Project overview

Python Sentinel is a full-stack reliability monitoring project designed to help developers and operations teams understand whether their authorized websites and APIs are reachable, how quickly they respond, and how failures evolve into incidents.

Instead of checking individual URLs manually, the workspace architecture brings monitor scheduling, check history, incident acknowledgement and recovery, diagnostic signals, and notification previews into a single dashboard. A standalone Python CLI also works without the web stack or paid APIs.

**Who is it for?** Developers maintaining personal projects, small engineering teams, and learners building practical experience with observability, secure API design, asynchronous jobs, and incident response.

> [!NOTE]
> The public Vercel site is an interactive portfolio demo using synthetic data. It does not run checks against real websites, sign users in, send messages, or expose the workspace API. The separate local workspace implementation is tested using disposable infrastructure. Production hosting of the monitoring backend remains unverified.

## 2. Explore the web dashboard

| Dashboard area | What you can explore in the public demo |
|---|---|
| Monitor overview | Active and paused monitors, domain expiry indicators, and summary counts |
| Monitor controls | Search, filter, change intervals, pause/resume, and archive sample monitors |
| History | View response-time bars, recent pass rate, peak latency, and sampling gaps |
| Incidents | Inspect a sample outage/recovery timeline and acknowledge an open incident |
| Notification settings | Change channel preferences and cooldowns for each sample monitor |
| Reset demo | Restore the original synthetic state; changes do not persist outside the session |

Open [python-sentinel.vercel.app](https://python-sentinel.vercel.app), choose **History** on a monitor, inspect the charts and incident timeline, acknowledge an incident, and use **Reset demo** to repeat the workflow.

## 3. System architecture

```mermaid
flowchart TB
    subgraph Public["Public portfolio deployment"]
        Visitor["Visitor / mobile or desktop"] --> Demo["Vercel · Next.js<br/>Synthetic demo only"]
        Demo --> Fixture["In-memory sample data"]
    end
    subgraph Private["Separately configured local workspace"]
        Operator["Authorized operator"] --> Dashboard["Next.js workspace dashboard"]
        Dashboard -->|REST + WebSocket| API["FastAPI · access control"]
        Auth["Supabase Auth / Google adapter"] --> API
        API <--> DB[("PostgreSQL<br/>Monitors · results · incidents")]
        Beat["Celery Beat"] --> Broker[("Private Redis")]
        DB --> Beat
        Broker --> Worker["Celery worker<br/>Approval + egress checks"]
        Worker --> Target["Approved HTTPS target"]
        Worker --> DB
        DB --> Analyst["Offline diagnostic + anomaly analysis"]
        Analyst --> API
        DB --> Outbox["Notification outbox<br/>Preview only"]
        API --> Metrics["Opt-in Prometheus metrics"]
        Metrics --> Grafana["Local Grafana dashboard"]
    end
    subgraph CLI["Independent local tool"]
        Shell["Python CLI"] --> Check["Single / bounded batch check"]
        Check --> SQLite[("Optional SQLite history")]
        SQLite --> LocalUI["Read-only local dashboard"]
    end
    classDef demo fill:#0f766e,color:#fff,stroke:#0f766e
    classDef core fill:#1d4ed8,color:#fff,stroke:#1d4ed8
    class Demo,Fixture demo
    class API,Worker,DB core
```

The public demo has no connection to the private workspace. The CLI is an independent trust boundary and must only be used by an authorized operator. The metrics sandbox is separately configured and does not automatically start the worker or frontend.

## 4. Feature map

| Capability | What it does | Availability |
|---|---|---|
| HTTP monitoring | Status, response-header latency, UP/DOWN, sanitized timeout, connection and TLS errors | CLI + configured worker |
| Endpoint assertions | Compare the latest recorded response with an expected status and latency ceiling | Workspace API |
| TLS & domain expiry | Record verified HTTPS leaf-certificate expiry; display operator-supplied registrar dates | Workspace |
| Scheduling | 30 s, 1 m, 5 m or 10 m intervals; pause/resume; bounded dispatch and row locking | Configured worker |
| Monitor management | Workspace-scoped creation, rescheduling and archive; approved targets only | Workspace; sample controls in demo |
| Result streaming | WebSocket history refresh with reconnect; response times and sample pass rates | Workspace; sample charts in demo |
| Incident lifecycle | Record failures, acknowledge open incidents, preserve recovery history and suppress duplicate transitions | Workspace; sample timeline in demo |
| Notifications | Transactional outbox, bounded retries, cooldowns and preferences for Telegram, email, Slack, Discord and Web Push | Simulated delivery only |
| AI-assisted diagnostics | Summarize observed failure categories and suggest the next diagnostic check; optional injected OpenAI/DeepSeek-compatible ranking | Offline by default; adapter tested with mocks |
| Anomaly signals | Compare recent latency and optional traffic counts against prior observations; flag recent failure risk | Workspace; statistical heuristics |
| Status page | Owner chooses components and labels; published snapshot omits private targets and raw logs | Local API, opt-in |
| Administration | Owner-managed viewer/editor membership, scoped API key rotation/revocation and audit history | Configured workspace |
| Observability & recovery | Prometheus, Grafana, disposable Compose tests, database persistence and restore rehearsal | Local sandbox |

Sample pass rate means the share of recorded successful checks, not time-weighted uptime. Application traffic requires an authorized collector and completed minute counts; probe frequency is not customer traffic. Risk indicators are heuristics, not calibrated predictions or guaranteed root-cause diagnoses.

## 5. How monitoring works

```mermaid
flowchart LR
    A["Approve target<br/>and configure interval"] --> B["Scheduler selects due monitor"]
    B --> C["Worker checks approval,<br/>destination and pause state"]
    C --> D["HTTP / HTTPS check"]
    D --> E["Store sanitized result"]
    E --> F["Update history and incident state"]
    F --> G["Dashboard / WebSocket"]
    F --> H["Outbox preview"]
    F --> I["Diagnostic signals"]
    classDef action fill:#1d4ed8,color:#fff,stroke:#1d4ed8
    class C,E,F action
```

### Incident lifecycle

```mermaid
stateDiagram-v2
    [*] --> Healthy
    Healthy --> Open: failed check
    Open --> Open: additional failure
    Open --> Acknowledged: operator acknowledges
    Acknowledged --> Acknowledged: additional failure
    Open --> Recovered: healthy check
    Acknowledged --> Recovered: healthy check
    Recovered --> Healthy: continue monitoring
```

An outage is preserved as historical evidence after recovery. Repeated acknowledgement does not rewrite the original acknowledgement timestamp. Scheduling intervals are minimum start gaps, subject to queue capacity; a crashed worker may repeat a check.

## 6. Technology stack

| Layer | Technologies | Responsibilities |
|---|---|---|
| Frontend | Next.js, React, TypeScript, CSS | Responsive dashboard and sample workflows |
| API | Python, FastAPI, Uvicorn, WebSocket | Validated routes, access control, saved results and streaming |
| Storage | PostgreSQL, SQLite | Workspace data and optional local CLI history |
| Background jobs | Redis, Celery, Celery Beat | Scheduling, worker dispatch and preview processing |
| Identity | Supabase Auth, Google sign-in adapter | Verified sessions and scoped workspace access |
| Analysis | Python statistics, optional model client interface | Evidence-limited diagnostics and anomaly signals |
| DevOps | Docker Compose, Prometheus, Grafana, GitHub Actions | Local observability, automated tests and restore checks |
| Hosting | Vercel | Public synthetic frontend demo |

## 7. Quick start

### A. Independent Python CLI

Requires Python 3.11+; no third-party packages or paid API required for this mode.

```sh
git clone https://github.com/olimjon03/python-sentinel.git
cd python-sentinel
python3 -m sentinel --help
python3 -m sentinel https://example.com --timeout 10 --json
python3 -m sentinel https://example.com --json --save
python3 -m sentinel --history --summary --limit 50 --json
python3 -m sentinel --dashboard
```

Open [localhost:8765](http://127.0.0.1:8765). Replace the example URL with a target you own or are authorized to check. For CLI storage, filters, exit codes and batch checks, see the [technical reference](docs/OPERATOR_REFERENCE.md). Keep the CLI dashboard on loopback.

### B. Interactive Next.js demo

Requires Node.js 22 or 24. From the repository root:

```sh
cd web
npm ci
npm run build
npm start
```

Open [localhost:3000](http://127.0.0.1:3000). Leave workspace environment variables unset to use synthetic data.

### C. Optional local API and infrastructure

Use a dedicated Python virtual environment, the configured PostgreSQL database and private Redis. Follow the [local release guide](docs/RELEASE.md), [workspace setup](web/README.md), [worker guide](docs/worker.md) and [observability sandbox](docs/LOCAL_STACK.md). Apply migrations 001–012 in order on a fresh dedicated database. Never expose the local trust configuration or enter secrets into frontend source.

## 8. Security & verification

- Only approved workspace targets may be scheduled; outbound destinations are checked against configured allowed IPv4 addresses and TLS hostname verification. Independent network egress restrictions are still required.
- Workspace access is scoped by role or API key; keys are revocable and stored as digests. Public status snapshots include only intentionally published components.
- The CLI is a trusted local operator tool; it does not block private addresses and is not a public fetch service.
- Notification previews never contact external recipients. The analyst defaults to offline diagnostics; no paid model calls are required.
- GitHub Actions: Python 3.11/3.12, CLI and Node tests, API tests, disposable PostgreSQL and Redis/Celery, Chromium dashboard checks, Compose persistence and backup/restore rehearsal.

```sh
python3 -m unittest discover -s tests -v
node --test tests/test_*.mjs
```

[CI workflows](https://github.com/olimjon03/python-sentinel/actions) · [Release and restore guide](docs/RELEASE.md)

## 9. Repository structure

```text
python-sentinel/
├── sentinel/             # CLI, FastAPI, worker, storage & analysis
├── web/                  # Next.js dashboard and authentication adapter
├── migrations/           # PostgreSQL schema migrations
├── tests/                # CLI, diagnostics, security & UI fixtures
├── api_tests/            # Service and streaming checks
├── db_tests/             # Workspace, incidents and worker integration
├── ops/                  # Metrics, Grafana, broker & restore tooling
├── docs/                 # Local operation, setup & release guides
└── .github/workflows/    # Automated verification
```

## 10. Release status

- **Public demo:** deployed on Vercel; document response verified as HTTP 200, private workspace API path returned 404. Source snapshot: `7b57b68`.
- **Local workspace:** implemented and tested against fixtures and disposable services; not a hosted production monitoring backend.
- **Not verified in production:** live Google OAuth, external notification delivery, paid model calls, public backend security and production-scale load.
- **Deployment integration:** the demo was deployed from a GitHub source snapshot. Automatic GitHub → Vercel deployment requires the GitHub integration to be enabled separately.

---

**Python Sentinel** · Engineering portfolio project by [Olimjon](https://github.com/olimjon03)  
[한국어 README](README.ko.md) · [Live demo](https://python-sentinel.vercel.app)
