import { useEffect, useState } from 'react'

type Sample = { checked_at: string; healthy: boolean; response_ms: number }
type Props = { path: string; interval: number; demo: boolean; token: () => Promise<string> }

export default function Results({path, interval, demo, token}: Props) {
  const [rows, setRows] = useState<Sample[]>([])
  const [status, setStatus] = useState('Connecting')
  const [limit, setLimit] = useState(20)
  useEffect(() => {
    if (demo) {
      setStatus('Sample history')
      setRows(Array.from({length: 35}, (_, i) => ({
        checked_at: new Date(Date.now() - (i + (i > 8 ? 3 : 0)) * interval * 1000).toISOString(),
        healthy: i !== 5, response_ms: i === 5 ? 650 : 80 + (i * 79 % 180)
      })))
      return
    }
    let stopped = false, delay = 1000
    let retry: number, deadline: number, socket: WebSocket
    function connect() {
      socket = new WebSocket(new URL(path, location.origin.replace(/^http/, 'ws')))
      const current = socket
      function watch() {
        clearTimeout(deadline)
        deadline = window.setTimeout(() => current.close(), 35000)
      }
      watch()
      current.onopen = async () => {
        try {
          const value = await token()
          if (!stopped && current.readyState === WebSocket.OPEN) current.send(value)
        } catch { current.close(4001) }
      }
      current.onmessage = event => {
        if (stopped) return
        watch()
        setRows(JSON.parse(event.data))
        setStatus('Live')
        delay = 1000
      }
      current.onclose = event => {
        clearTimeout(deadline)
        if (stopped) return
        setRows([])
        if ([1008, 4001].includes(event.code)) {
          setStatus('Check access and sign in again')
          return
        }
        setStatus('Reconnecting')
        retry = window.setTimeout(connect, delay)
        delay = Math.min(delay * 2, 30000)
      }
    }
    connect()
    return () => { stopped = true; clearTimeout(deadline); clearTimeout(retry); socket.close() }
  }, [path, demo, interval, token])

  const data = rows.slice(0, limit).reverse()
  const max = Math.max(1, ...data.map(r => r.response_ms))
  const gaps = data.map((r, i) => i > 0 &&
    Date.parse(r.checked_at) - Date.parse(data[i-1].checked_at) > interval * 1500)
  const healthy = data.filter(r => r.healthy).length
  return <div style={{gridColumn:'1/-1', textAlign:'left'}}>
    <label>Recent checks <select value={limit} onChange={e=>setLimit(Number(e.target.value))}>
      <option>20</option><option>100</option></select></label>
    <p role="status">{status} · {data.length ?
      (100 * healthy / data.length).toFixed(1) + '% passed (' + healthy + '/' + data.length + ')'
      : 'No samples'}</p>
    {data.length > 0 && <>
      <svg width="100%" height="90" role="img" aria-label="Response times, oldest to newest">
        {data.map((r,i) => <rect key={i} x={100*i/data.length+'%'} width={75/data.length+'%'}
          y={90-Math.max(2,90*r.response_ms/max)} height={Math.max(2,90*r.response_ms/max)}
          fill={r.healthy?'#08786c':'#bc3944'}>
          <title>{r.checked_at} · {r.response_ms} ms · {r.healthy?'OK':'Failed'}</title>
        </rect>)}
      </svg>
      <small>Latest {data[data.length-1].response_ms.toFixed(1)} ms · Peak {Math.max(...data.map(r=>r.response_ms)).toFixed(1)} ms · {gaps.filter(Boolean).length} gaps (over 1.5× current interval)</small>
    </>}
  </div>
}
