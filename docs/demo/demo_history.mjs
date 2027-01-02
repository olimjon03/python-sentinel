const OUTCOMES = [
  { healthy: true, status_code: 200, response_ms: 42.15 },
  { healthy: true, status_code: 200, response_ms: 47.8 },
  { healthy: false, status_code: 503, response_ms: 1200 },
  { healthy: false, status_code: 503, response_ms: 1500 },
  { healthy: true, status_code: 200, response_ms: 91.2 },
  { healthy: true, status_code: 200, response_ms: 48.3 },
];

/** Synthetic outage and recovery rows. These never come from a network check. */
export function createDemoHistory(now = new Date()) {
  // Anchor to the latest whole UTC hour so even the newest row is historical.
  const latest = new Date(now);
  latest.setUTCMinutes(0, 0, 0);
  return OUTCOMES.map((outcome, index) => {
    const checkedAt = new Date(latest);
    checkedAt.setUTCDate(latest.getUTCDate() - (OUTCOMES.length - 1 - index));
    return {
      id: `demo-${index + 1}`,
      checked_at: checkedAt.toISOString(),
      url: "https://demo.example/health",
      ...outcome,
    };
  }).reverse();
}
