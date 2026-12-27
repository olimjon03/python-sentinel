import { useState } from 'react'

type Overview = {
  visible_days: number
  members: {user_id:string; role:string}[]
  keys: {id:string; scope:string; created_at:string}[]
  events: {occurred_at:string; action:string; actor:string; subject:string}[]
}
type Props = { request: (path:string, method?:string) => Promise<Response> }

export default function Admin({request}: Props) {
  const [data, setData] = useState<Overview>()
  const [pending, setPending] = useState(false)
  const [message, setMessage] = useState('')
  const [replacement, setReplacement] = useState('')

  function close() {
    setData(undefined)
    setReplacement('')
    setMessage('')
  }

  async function update(path = '', method = 'GET') {
    if (pending) return
    setPending(true)
    setMessage('')
    let changed = false
    try {
      if (path) {
        const result = await request(path, method)
        changed = true
        if (path.endsWith('/rotate')) setReplacement((await result.json()).token)
      }
      setData(await (await request('')).json())
      if (changed) setMessage('Change saved.')
    } catch (error) {
      setData(undefined)
      const code = error instanceof Error ? error.message : ''
      if (code === '401' || code === '403') {
        setReplacement('')
        setMessage('A workspace owner session is required.')
      } else {
        setMessage(changed ? 'Change saved. Reload the panel to refresh.' :
          'Unable to verify the result. Reload before retrying.')
      }
    } finally { setPending(false) }
  }

  return <section aria-label="Workspace administration" style={{overflowWrap:'anywhere'}}>
    <button disabled={pending || !!replacement} onClick={() => update()}>
      {data ? 'Refresh administration' : 'Workspace administration'}
    </button>
    {(data || message || replacement) && <button disabled={pending} onClick={close}>Close panel</button>}
    <p role="status">{pending ? 'Updating…' : message}</p>
    {replacement && <div>
      <label>Replacement key · save before closing
        <input readOnly type="password" autoComplete="off" value={replacement}
          onFocus={e => e.currentTarget.select()}/>
      </label>
      <button onClick={() => setReplacement('')}>Dismiss key</button>
    </div>}
    {data && <fieldset disabled={pending || !!replacement} style={{minWidth:0,border:0,padding:0}}>
      <legend>Team access</legend>
      {data.members.map(m => <p key={m.user_id}>{m.user_id} · {m.role}</p>)}
      <form onSubmit={e => {
        e.preventDefault()
        const fields = new FormData(e.currentTarget)
        const id = String(fields.get('member')).trim()
        const role = String(fields.get('role'))
        if (window.confirm('Grant ' + role + ' access to ' + id + '?'))
          void update('/members/' + encodeURIComponent(id) + '?role=' + role, 'PUT')
      }}>
        <input name="member" required aria-label="Member UUID" placeholder="Member UUID"
          pattern="[a-fA-F0-9]{8}(-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}"/>
        <select name="role" aria-label="Access level"><option>viewer</option><option>editor</option></select>
        <button>Set role</button>
      </form>
      <h3>Active API keys</h3>
      {!data.keys.length && <p>No active keys.</p>}
      {data.keys.map(key => <div key={key.id}>
        <p>{key.id} · {key.scope} · {new Date(key.created_at).toLocaleString()}</p>
        {['rotate','revoke'].map(action => <button key={action} onClick={() => {
          if (window.confirm('Immediately ' + action + ' key ' + key.id + '? Existing clients will lose access.'))
            void update('/keys/' + key.id + '/' + action, 'POST')
        }}>{action === 'rotate' ? 'Rotate' : 'Revoke'}</button>)}
      </div>)}
      <h3>Audit history</h3>
      <form key={data.visible_days} onSubmit={e => {
        e.preventDefault()
        void update('/audit-window?days=' + new FormData(e.currentTarget).get('days'), 'PUT')
      }}>
        <label>Days shown <input name="days" type="number" min={1} max={365} required
          defaultValue={data.visible_days}/></label>
        <button>Save window</button>
      </form>
      <small>Up to 100 events. Older records are retained.</small>
      {data.events.map((event,i) => <p key={i}>
        {new Date(event.occurred_at).toLocaleString()} · {event.action}
        <small>Actor {event.actor} · Subject {event.subject}</small>
      </p>)}
    </fieldset>}
  </section>
}
