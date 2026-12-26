# Application traffic

Apply migration 010 after 009 before upgrading the workspace API.
An authorized collector with monitors:write can PUT one JSON object to
/workspaces/{workspace}/monitors/{monitor}/traffic for each complete minute.

    {"minute": 29000000, "requests": 150}

Replace the example minute with the Unix timestamp in seconds divided
by 60 and rounded down for the measured bucket. The API accepts the last
60 completed minutes. Send integer totals including explicit zeros.
Repeating an identical count is safe. A conflicting total returns HTTP 409.
Only one collector should own a monitor. Never submit raw request logs.

Analyze recent checks compares the median of five completed minutes
against the preceding twenty. Missing buckets leave the trend unavailable.
Probe frequency is independent. No collector or external connection is enabled
by this migration. Plan storage retention separately.
