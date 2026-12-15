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
  const today = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(), 12));
  return OUTCOMES.map((outcome, index) => {
    const checkedAt = new Date(today);
    checkedAt.setUTCDate(today.getUTCDate() - (OUTCOMES.length - 1 - index));
    checkedAt.setUTCHours(12 + index, 0, 0, 0);
    return {
      id: `demo-${index + 1}`,
      checked_at: checkedAt.toISOString(),
      url: "https://demo.example/health",
      ...outcome,
    };
  }).reverse();
}
