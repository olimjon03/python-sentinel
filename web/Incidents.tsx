import { useEffect, useState } from 'react'

type Incident = {
  id: string
  opened_at: string
  acknowledged_at: string | null
  recovered_at: string | null
  failures: number
}

type Props = {
  monitor: string
  request: (path: string, method?: string) => Promise<Response>
  demo: boolean
  confirmed?: string
  confirmDemo: (time: string) => void
}

function timestamp(value: string) {
  return <time dateTime={value}>{new Date(value).toLocaleString()}</time>
}

export default function Incidents({monitor, request, demo, confirmed, confirmDemo}: Props) {
  const [analysis, setAnalysis] = useState('')
  const [running, setRunning] = useState(false)

  async function inspect() {
    setRunning(true)
    setAnalysis('')
    try {
      const response = await request('/' + monitor + '/analysis')
      const report = await response.json()
      const signals = report.anomalies
      const trend = (name: string, point: {baseline:number, recent:number, direction:string} | null) =>
        point ? name + ': ' + point.baseline + ' → ' + point.recent + ' (' + point.direction + ').'
          : name + ': insufficient data.'
      setAnalysis([
        'Offline analysis · ' + report.failures + ' failures in ' + report.checks + ' checks.',
        'Latest check: ' + report.latest + '.',
        report.priority ? 'Signal: ' + report.priority.replaceAll('_', ' ') + '.' : '',
        trend('Median latency (ms)', signals.latency_ms),
        trend('Probes/min', signals.probes_per_minute),
        signals.requests_per_minute ? trend('Requests/min', signals.requests_per_minute)
          : 'Application traffic unavailable.',
        signals.failure_risk ? 'Failure risk indicator: ' + signals.failure_risk.level +
          ' (' + signals.failure_risk.recent_failures + '/5 recent checks failed).'
          : 'Failure risk needs 25 checks.',
        report.next_check
      ].join(' '))
    } catch {
      setAnalysis('Analysis unavailable. Check your access and try again.')
    } finally { setRunning(false) }
  }

  const [rows, setRows] = useState<Incident[]>([])
  const [revision, reload] = useState(0)
  const [busy, setBusy] = useState(!demo)
  const [error, setError] = useState('')
  const path = '/' + monitor + '/incidents'

  useEffect(() => {
    if (demo) return
    let active = true
    setBusy(true)
    setError('')
    request(path).then(response => response.json()).then(data => {
      if (active) setRows(data)
    }).catch(() => {
      if (active) {
        setRows([])
        setError('Could not load incidents. Check your access and retry.')
      }
    }).finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [path, request, demo, revision])

  async function acknowledge(id: string) {
    if (demo) return confirmDemo(new Date().toISOString())
    setBusy(true)
    setError('')
    try {
      await request(path + '/' + id + '/acknowledge', 'PUT')
      reload(n => n + 1)
    } catch (err) {
      setBusy(false)
      setError(err instanceof Error && err.message === '403'
        ? 'Monitor write access required.'
        : 'Could not acknowledge. Refresh to check whether the incident has recovered.')
    }
  }

  const items: Incident[] = demo ? [
    {id:'open', opened_at:'2026-12-20T08:00:00Z', acknowledged_at:confirmed ?? null,
      recovered_at:null, failures:3},
    {id:'past', opened_at:'2026-12-19T06:00:00Z', acknowledged_at:'2026-12-19T06:02:00Z',
      recovered_at:'2026-12-19T06:04:00Z', failures:4}
  ] : rows

  return <section style={{gridColumn:'1/-1'}} aria-label="Incident timeline">
    {!demo && <>
      <button disabled={running} onClick={inspect}>
        {running ? 'Analyzing…' : 'Analyze recent checks'}
      </button>
      <p role="status">{analysis}</p>
    </>}
    <h3>{demo ? 'Sample incidents' : 'Latest incidents'}</h3>
    {!demo && <button disabled={busy} onClick={() => reload(n => n + 1)}>Refresh incidents</button>}
    {error && <p role="alert">{error}</p>}
    <p role="status">{busy ? 'Updating…' : !items.length && !error ? 'No incidents yet.' : ''}</p>
    <ol style={{paddingLeft:20}}>
      {items.map(row => <li key={row.id} style={{marginBottom:16}}>
        <strong>{row.recovered_at ? 'Recovered' : row.acknowledged_at ? 'Acknowledged' : 'Open'}</strong>
        {' · '}{row.failures} failed {row.failures === 1 ? 'check' : 'checks'}
        <small>Opened {timestamp(row.opened_at)}</small>
        {row.acknowledged_at && <small>Acknowledged {timestamp(row.acknowledged_at)}</small>}
        {row.recovered_at && <small>Recovered {timestamp(row.recovered_at)}</small>}
        {!row.recovered_at && !row.acknowledged_at &&
          <button disabled={busy} onClick={() => acknowledge(row.id)}>Acknowledge</button>}
      </li>)}
    </ol>
  </section>
}
