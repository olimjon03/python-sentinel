// Fixed snapshot keeps timestamps stable across navigation and hydration.
export function demoHistory(interval: number, confirmed?: string) {
  const end = Date.UTC(2026, 11, 20, 8)
  const rows = Array.from({length: 35}, (_, i) => {
    const failed = i < 3 || (i >= 11 && i < 15)
    return {
      checked_at: new Date(end - (i + (i > 8 ? 3 : 0)) * interval * 1000).toISOString(),
      healthy: !failed,
      response_ms: failed ? 650 : 80 + (i * 79 % 180)
    }
  })
  const incidents = [
    {id:'open', opened_at:rows[2].checked_at, acknowledged_at:confirmed ?? null,
      recovered_at:null, failures:3},
    {id:'past', opened_at:rows[14].checked_at, acknowledged_at:rows[12].checked_at,
      recovered_at:rows[10].checked_at, failures:4}
  ]
  return {rows, incidents}
}
