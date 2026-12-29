import Admin from '../Admin'
import Channels, { type Settings } from '../Channels'
import Incidents from '../Incidents'
import Results from '../Results'
import Head from 'next/head'
import { useCallback, useEffect, useState } from 'react'
import { createClient } from '@supabase/supabase-js'
import { googleAuth } from '../auth/google.mjs'

type Monitor = { id: string; target: string; interval_seconds: number; paused: boolean; domain_status: string }
const demo: Monitor[] = [
  ['api', 'https://api.example.com/health', 30, false, 'valid'],
  ['shop', 'https://store.example.com', 60, false, 'due_soon'],
  ['docs', 'https://docs.example.com', 300, true, 'unknown'],
  ['login', 'https://auth.example.com/status', 60, false, 'valid'],
].map(([id,target,interval_seconds,paused,domain_status]) =>
  ({id,target,interval_seconds,paused,domain_status} as Monitor))

const workspace = process.env.NEXT_PUBLIC_WORKSPACE_ID
const origin = process.env.NEXT_PUBLIC_SUPABASE_URL
const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
const offline = process.env.NEXT_PUBLIC_SENTINEL_HOSTED_DEMO === '1' || (!workspace && !origin && !key)
const base = '/api/workspaces/' + workspace + '/monitors'
const uuid = /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i
const intervals = [30,60,300,600]
let auth: ReturnType<typeof googleAuth>

async function streamToken() { return (await auth.authorization()).Authorization }
export default function Dashboard() {
  const [rows,setRows] = useState<Monitor[]>(offline ? demo : [])
  const [filter,setFilter] = useState('All')
  const [query,setQuery] = useState('')
  const [busy,setBusy] = useState(!offline)
  const [message,setMessage] = useState('')
  const [signed,setSigned] = useState(false)
  const [adding,setAdding] = useState(false)
  const [resetId, setResetId] = useState(0)
  const [samples, setSamples] = useState<Record<string, Settings>>({})
  const [confirmed, setConfirmed] = useState<Record<string,string>>({})
  const [historyId, setHistoryId] = useState('')
  const [archive,setArchive] = useState('')
  const active = rows.filter(r => !r.paused).length
  const visible = rows.filter(r => (filter === 'All' || (r.paused ? 'Paused' : 'Active') === filter)
    && r.target.toLowerCase().includes(query.trim().toLowerCase()))

  const request = useCallback(async function request(path = '', method = 'GET', body?: object, root = base) {
    const headers = await auth.authorization()
    const res = await fetch(root + path, {method, headers:{...headers,'Content-Type':'application/json'},
      body:JSON.stringify(body), cache:'no-store', redirect:'error'})
    if (!res.ok) throw new Error(String(res.status))
    return res
  }, [])

  async function run(action: () => Promise<void>) {
    setMessage('')
    setBusy(true)
    try { await action() }
    catch (err) {
      const code = err instanceof Error ? err.message : ''
      if (code === '401' || code === 'Sign-in required') { setRows([]); setSigned(false) }
      setMessage(code === '403' ? 'Check workspace permissions and target approval.' :
        code === '409' ? 'Monitor quota reached.' : 'Request failed. Check configuration and sign in again.')
    } finally { setBusy(false) }
  }

  async function refresh() {
    const response = await request()
    setRows(await response.json())
    setSigned(true)
  }

  useEffect(() => {
    if (offline) return
    void run(async () => {
      if (!workspace || !uuid.test(workspace) || !origin || !key) throw new Error()
      auth ??= googleAuth(createClient, origin, key)
      if (location.pathname === '/auth/callback') {
        await auth.finish()
        history.replaceState(null, '', '/')
      } else {
        try { await auth.authorization() } catch { return }
      }
      await refresh()
    })
  }, [])

  function change(row: Monitor, kind: 'pause'|'archive'|'interval', seconds?: number) {
    void run(async () => {
      if (offline) {
        setRows(rows.flatMap(r => r.id !== row.id ? [r] : kind === 'archive' ? [] :
          [{...r, paused:kind === 'pause' ? !r.paused : r.paused, interval_seconds:seconds ?? r.interval_seconds}]))
      } else {
        const path = '/' + row.id
        if (kind === 'archive') await request(path, 'DELETE')
        if (kind === 'interval') await request(path, 'PATCH', {interval_seconds:seconds})
        if (kind === 'pause') await request(path + '/paused?paused=' + !row.paused, 'PUT')
        await refresh()
      }
      setArchive('')
    })
  }

  return <>
    <Head><title>Monitors · Sentinel</title></Head>
    <header><strong><span>◈</span> Sentinel</strong><small>{offline ? 'Demo · sample data' : 'Workspace'}</small>
      {signed && <button disabled={busy} onClick={() => run(async () => {
        const result = await auth.signOut()
        if (result.error) throw result.error
        setSigned(false); setRows([]); setAdding(false)
      })}>Sign out</button>}
    </header>
    <main>
      {message && <p role="alert">{message}</p>}
      {!offline && !signed ? <section><h1>Workspace sign-in</h1>
        <button disabled={busy} onClick={() => run(() => auth.start())}>Continue with Google</button></section> :
      <>
        {!offline && <Admin request={(path, method) => request(path, method, undefined, '/api/workspaces/' + workspace + '/admin')}/>}
        <div className="title"><div><small>OPERATIONS / OVERVIEW</small><h1>Monitors</h1></div>
          {offline ? <button onClick={() => {setResetId(n => n + 1);setSamples({});setConfirmed({});setRows(demo);setArchive('');setFilter('All');setQuery('')}}>Reset demo</button> :
          <div><button disabled={busy} onClick={() => run(refresh)}>Refresh</button>
          <button className="primary" disabled={busy} onClick={() => setAdding(!adding)}>{adding ? 'Cancel' : '+ Add monitor'}</button></div>}
        </div>
        {adding && <form onSubmit={event => {
          event.preventDefault()
          const data = new FormData(event.currentTarget)
          void run(async () => {
            await request('', 'POST', {target_id:data.get('target'),interval_seconds:Number(data.get('interval'))})
            setAdding(false); await refresh()
          })
        }}>
          <input required name="target" aria-label="Approved target ID" placeholder="Approved target UUID"/>
          <select name="interval" aria-label="New check interval">{intervals.map(i => <option key={i} value={i}>{i}s</option>)}</select>
          <button disabled={busy}>Create paused monitor</button>
        </form>}
        <section className="stats">{[['Active schedules',active],['Paused',rows.length-active],['Domains due or expired',rows.filter(r=>['expired','due_soon'].includes(r.domain_status)).length]].map(([label,count]) =>
          <div key={label}><small>{label}</small><b>{count}</b></div>)}</section>
        <nav>{['All','Active','Paused'].map(f => <button key={f} aria-pressed={filter===f} onClick={()=>setFilter(f)}>{f}</button>)}
          <input type="search" aria-label="Search targets" placeholder="Search targets" value={query} onChange={e=>setQuery(e.target.value)}/></nav>
        <section aria-label="Monitor list" aria-busy={busy}>
          {!visible.length && <p role="status">{rows.length ? 'No matching targets.' : 'No monitors yet.'}</p>}
          {visible.map(r => <article key={r.id}>
            <div><strong>{r.target.replace('https://','')}</strong><small>Domain · {r.domain_status.replace('_',' ')}</small><button aria-expanded={historyId===r.id} onClick={()=>setHistoryId(historyId===r.id ? "" : r.id)}>History</button></div>
            <em className={r.paused ? 'paused' : ''}>● {r.paused?'Paused':'Active'}</em>
            <select disabled={busy} aria-label={'Interval for '+r.target} value={r.interval_seconds} onChange={e=>change(r,'interval',Number(e.target.value))}>
              {intervals.map(i=><option key={i} value={i}>{i<60?'30 sec':i/60+' min'}</option>)}</select>
            <div>{archive===r.id ? <><button disabled={busy} onClick={()=>change(r,'archive')}>Confirm archive</button><button onClick={()=>setArchive('')}>Cancel</button></> :
            <><button disabled={busy} onClick={()=>change(r,'pause')}>{r.paused?'Resume':'Pause'}</button><button disabled={busy} onClick={()=>setArchive(r.id)}>Archive</button></>}</div>
            {historyId===r.id && <>
              <Channels key={resetId} monitor={r.id} request={request} demo={offline} sample={samples[r.id]}
                remember={data => setSamples(old => ({...old, [r.id]: data}))}/>
              <Results path={base + "/" + r.id + "/stream"} interval={r.interval_seconds} demo={offline} token={streamToken}/>
              <Incidents interval={r.interval_seconds} monitor={r.id} request={request} demo={offline} confirmed={confirmed[r.id]}
                confirmDemo={time => setConfirmed(old => ({...old, [r.id]: time}))}/>
            </>}
          </article>)}
        </section>
        <p>{offline?'Demo changes reset on reload. No network checks run.':'Active describes the schedule only. Resume enables checks on configured workers.'}</p>
      </>}
    </main>
  </>
}
