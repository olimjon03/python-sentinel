# Live monitoring hosting design

The current dashboard is local and read-only. GitHub Pages serves the static demo and does not execute Python. See [GitHub Pages documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site).

## Proposed boundary

Keep the existing loopback dashboard for local use. A future hosted service needs an authenticated API and a separate worker with bounded concurrency. Store each user's authorized targets and results under that user's identity. Require explicit opt-in to checks and provide a stop control. Hosting and recurring execution require separate approval.

## Security requirements

- Authenticate every API request and authorize access to each target and history record.
- Validate destinations at connection time, restrict outbound traffic to approved targets, and prevent access to private, loopback and metadata addresses. Validate redirects and DNS changes. See the [OWASP SSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html).
- Bound request duration, concurrency, response size and check frequency. Record sanitized results without URL credentials or query strings.
- Use durable storage with per-user access controls and a retention policy before exposing history. Keep secrets outside source control.

## Decision

Continue with the local dashboard and static demo. Hosted monitoring remains deferred until an operator, hosting budget and authentication approach are chosen. Validate authorization, destination filtering, cancellation and resource limits with mocked tests before deployment.
