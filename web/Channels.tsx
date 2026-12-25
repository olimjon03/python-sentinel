import { useEffect, useState } from 'react'

const labels = {telegram:'Telegram', email:'Email', discord:'Discord', slack:'Slack', web_push:'Web Push'}
type Channel = keyof typeof labels
type Setting = {channel: Channel; enabled: boolean; cooldown_seconds: number}
export type Settings = Setting[]
const defaults = (Object.keys(labels) as Channel[]).map(channel => ({
  channel, enabled: channel === 'email' || channel === 'telegram', cooldown_seconds: 0
}))

type Props = {
  monitor: string
  demo: boolean
  sample?: Settings
  remember: (rows: Settings) => void
  request: (path: string, method?: string, body?: object) => Promise<Response>
}

export default function Channels({monitor, demo, sample, remember, request}: Props) {
  const path = '/' + monitor + '/notifications'
  const [rows, setRows] = useState<Settings>([])
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [revision, retry] = useState(0)
  useEffect(() => {
    if (demo) return
    let active = true
    setMessage('Loading settings…')
    request(path).then(res => res.json()).then(data => {
      if (active) { setRows(data); setMessage('') }
    }).catch(() => { if (active) setMessage('Unable to load settings.') })
    return () => { active = false }
  }, [path, demo, request, revision])

  const settings = demo ? sample ?? defaults : rows
  async function save(channel: Channel, data: FormData) {
    const body = {enabled: data.has('enabled'), cooldown_seconds: Number(data.get('seconds'))}
    setBusy(true)
    setMessage('')
    try {
      if (!demo) await request(path + '/' + channel, 'PUT', body)
      const updated = settings.map(row => row.channel === channel ? {channel, ...body} : row)
      if (demo) remember(updated)
      else setRows(updated)
      setMessage(labels[channel] + (demo ? ' saved in demo.' : ' saved.'))
    } catch (error) {
      setMessage(error instanceof Error && error.message === '403'
        ? 'Monitor write access required.' : 'Settings could not be saved.')
    } finally { setBusy(false) }
  }

  return <details style={{gridColumn:'1/-1', minWidth:0}}>
    <summary style={{cursor:'pointer'}}>Notification settings</summary>
    <p>Preview only. Cooldown limits repeat outages in seconds. Disabling a channel cancels pending previews.</p>
    <p role="status">{message}</p>
    {!settings.length && message === 'Unable to load settings.' &&
      <button onClick={() => retry(n => n + 1)}>Retry</button>}
    {settings.map(row => <form key={row.channel} style={{display:'flex',flexWrap:'wrap',gap:10}}
      onSubmit={event => {
        event.preventDefault()
        void save(row.channel, new FormData(event.currentTarget))
      }}>
      <label><input type="checkbox" name="enabled" defaultChecked={row.enabled} disabled={busy}/>
        {labels[row.channel]}</label>
      <label>Cooldown <input name="seconds" type="number" min={0} max={86400} required
        style={{width:100}} defaultValue={row.cooldown_seconds} disabled={busy}/></label>
      <button disabled={busy}>Save {labels[row.channel]}</button>
    </form>)}
  </details>
}
