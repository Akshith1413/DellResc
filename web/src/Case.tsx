import { useState } from 'react'
import { call, day, LANGS, REASONS, time, usePoll, type Detail, type Entry } from './api'
import { describe, entryState, Stub } from './Stub'
import { Thread } from './Thread'

const PROOF: Record<string, string> = { response: 'TMS replied', replay: 'Reply lost, repeated with the same key', read: 'Reply lost, found by reading the shipment' }

export function Ledger({ entries }: { entries: Entry[] }) {
  if (!entries.length) return <p className="quiet">Nothing has been written to the TMS yet.</p>
  return (
    <ol className="ledger">
      {entries.map((e) => (
        <li key={e.id}>
          <Stub action={e.action} payload={e.payload} state={entryState(e.state)} fresh={!!e.settled_at && Date.now() - +new Date(e.settled_at) < 8000} />
          <p className="tries">
            {e.attempts.map((a, i) => <span key={i} className={a.result === 'on record' ? '' : 'lost'}>{i + 1}. {a.kind === 'read' ? 'Read' : 'Write'}: {a.result}, {a.ms < 1000 ? `${a.ms} ms` : `${(a.ms / 1000).toFixed(1)} s`}</span>)}
          </p>
          <p className="quiet">{e.proof ? PROOF[e.proof] : e.state === 'abandoned' ? 'Dropped, because the customer asked us to stop' : e.error ? `TMS said ${e.error}` : 'No proof yet, so the customer has not been told it is done'}. By {e.actor}. Key {e.key.slice(0, 11)}</p>
        </li>
      ))}
    </ol>
  )
}

function Act({ c, done, fail }: { c: Detail; done: () => void; fail: (m: string) => void }) {
  const [action, setAction] = useState('reattempt')
  const [date, setDate] = useState(c.slots[0]?.date ?? '')
  const [slot, setSlot] = useState(c.slots[0]?.slots[0] ?? '')
  const [address, setAddress] = useState({ line1: '', landmark: '', city: '', pincode: '', ...c.filed_address, ...c.saved_address })
  const [busy, setBusy] = useState(false)
  const slots = c.slots.find((d) => d.date === date)?.slots ?? []
  async function save(e: React.FormEvent) {
    e.preventDefault()
    if (action === 'rto' && !confirm('Return this parcel to the sender? The TMS has no way to undo it.')) return
    setBusy(true)
    try {
      const payload = action === 'reattempt' ? { date, slot: slots.includes(slot) ? slot : slots[0] } : action === 'address' ? address : {}
      const r = await call(`/console/conversations/${c.id}/act`, { action, payload })
      fail(r.state === 'confirmed' ? '' : 'Sent, but the TMS has not confirmed it yet. It will keep checking.')
      done()
    } catch (err) { fail((err as Error).message) } finally { setBusy(false) }
  }
  return (
    <form className="act" onSubmit={save}>
      <label>Do for the customer
        <select value={action} onChange={(e) => setAction(e.target.value)}>
          <option value="reattempt">Book a re-attempt</option><option value="address">Correct the address</option>
          <option value="prepaid">Send a payment link</option><option value="rto">Return to sender</option>
        </select>
      </label>
      {action === 'reattempt' && <>
        <label>Day<select value={date} onChange={(e) => setDate(e.target.value)}>{c.slots.map((d) => <option key={d.date} value={d.date}>{day(d.date)}</option>)}</select></label>
        <label>Slot<select value={slot} onChange={(e) => setSlot(e.target.value)}>{slots.map((s) => <option key={s}>{s}</option>)}</select></label>
      </>}
      {action === 'address' && (['line1', 'landmark', 'city', 'pincode'] as const).map((k) => (
        <label key={k}>{{ line1: 'House and street', landmark: 'Landmark', city: 'City', pincode: 'Pincode' }[k]}
          <input value={address[k] ?? ''} onChange={(e) => setAddress({ ...address, [k]: e.target.value })} required={k !== 'landmark'} />
        </label>))}
      <button className="primary" disabled={busy}>{busy ? 'Waiting for the TMS…' : 'Save to TMS'}</button>
    </form>
  )
}

function Explain({ id }: { id: string }) {
  const { data, error } = usePoll<{ changes: { entry: string; action: string; detail: string; story: string[] }[] }>(`/console/conversations/${id}/explain`, 60000)
  if (!data) return <p className="quiet">{error || 'Reading the record…'}</p>
  if (!data.changes.length) return <p className="quiet">No changes were made for this shipment, so there is nothing to explain.</p>
  return <>{data.changes.map((c) => (
    <section key={c.entry} className="why"><h4>{c.action}</h4><p className="quiet">{c.detail}</p><ol>{c.story.map((s, i) => <li key={i}>{s}</li>)}</ol></section>))}</>
}

type Rerun = { transcript: { author: string; text: string }[]; writes: string[]; state: string; outcome: string | null; original_outcome: string | null; handover: string | null }
export function Replay({ id }: { id: string }) {
  const [mode, setMode] = useState('auto')
  const [out, setOut] = useState<Rerun | null>(null)
  const [note, setNote] = useState('')
  async function run() {
    setNote('Replaying…'); setOut(null)
    try { setOut(await call(`/console/conversations/${id}/replay`, { actions: { reattempt: mode, address: mode, prepaid: mode, rto: mode } })); setNote('') }
    catch (e) { setNote((e as Error).message) }
  }
  return (
    <div className="replay">
      <p className="quiet">Runs the same customer messages again on a copy. The TMS and the customer are not touched.</p>
      <div className="row">
        <label>Agent may
          <select value={mode} onChange={(e) => setMode(e.target.value)}><option value="auto">act by itself</option><option value="approve">act after approval</option><option value="off">not act at all</option></select>
        </label>
        <button onClick={run}>Replay</button>
      </div>
      {note && <p className="quiet" role="status">{note}</p>}
      {out && <>
        <p><b>{out.writes.length ? out.writes.join('; ') : 'Nothing written to the TMS'}</b><br />
          <span className="quiet">Ends as {out.outcome ?? out.state}{out.handover ? `. ${out.handover}` : ''}. Originally: {out.original_outcome ?? 'in progress'}.</span></p>
        <div className="script">{out.transcript.map((t, i) => <p key={i} className={t.author}>{t.text}</p>)}</div>
      </>}
    </div>
  )
}

export function Case({ id, onBack }: { id: string; onBack: () => void }) {
  const { data: c, error, reload } = usePoll<Detail>(`/console/conversations/${id}`, 2500)
  const [text, setText] = useState('')
  const [note, setNote] = useState('')
  const [warn, setWarn] = useState('')
  const [tab, setTab] = useState('docket')
  if (!c) return <main className="empty"><p>{error || 'Opening…'}</p></main>

  const human = c.owner === 'human'
  const stopped = c.state === 'opted_out'
  async function post(path: string, body: unknown = {}) {
    try { await call(`/console/conversations/${id}/${path}`, body); setNote(''); setWarn(''); await reload(); return true }
    catch (e: any) { e.message.includes('Send it anyway') ? setWarn(e.message) : setNote(e.message); return false }
  }
  const reply = async (checked = false) => { if (text.trim() && await post('reply', { text, checked })) setText('') }
  const old = c.filed_address, now = c.saved_address

  return <>
    <main className="case">
      <header className="case-head">
        <button className="back" onClick={onBack}>Back</button>
        <div><h2>{c.customer}</h2><p>{c.brand}, {c.city}. {REASONS[c.reason] ?? c.reason}, attempt {c.attempt_no}. {LANGS[c.language]}{c.simulated ? '. Simulated customer' : ''}</p></div>
        {!stopped && (human
          ? <button onClick={() => post('hand-back')}>Hand back to agent</button>
          : <button className="primary" onClick={() => post('take-over')}>Take over</button>)}
      </header>
      {human && c.why && <p className="banner">Needs a person: {c.why}.</p>}
      {c.awaiting.length > 0 && (
        <div className="banner approve"><p>The customer agreed to this. It needs your approval before it goes to the TMS.</p>
          {c.awaiting.map((s) => <Stub key={s.action} {...s} state="asked" />)}
          <div className="row"><button className="primary" onClick={() => post('decide', { approve: true })}>Approve</button><button onClick={() => post('decide', { approve: false })}>Decline and take over</button></div>
        </div>)}
      <Thread messages={c.messages} />
      {note && <p className="note bad" role="alert">{note}</p>}
      {warn && <div className="banner approve" role="alert"><p>{warn}</p><div className="row"><button onClick={() => reply(true)}>Send anyway</button><button className="primary" onClick={() => setWarn('')}>Edit message</button></div></div>}
      {stopped ? <p className="note">This customer asked us to stop. Nobody can message them.</p> : human
        ? <form className="reply" onSubmit={(e) => { e.preventDefault(); reply() }}>
            <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Reply as the Dellivery team" aria-label="Reply" /><button className="primary" disabled={!text.trim()}>Send</button>
          </form>
        : <p className="note">The agent is handling this. Take over to reply.</p>}
    </main>
    <aside className="docket">
      <nav className="tabs" role="tablist">{[['docket', 'Docket'], ['timeline', 'Timeline'], ['explain', 'Explain'], ['replay', 'Replay'], ['model', 'Privacy']].map(([k, label]) =>
        <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>{label}</button>)}</nav>
      <div className="docket-body">
        {tab === 'docket' && <>
          <dl className="facts"><dt>AWB</dt><dd>{c.awb}</dd><dt>Phone</dt><dd>{c.phone}</dd><dt>Item</dt><dd>{c.item}</dd><dt>To collect</dt><dd>₹{c.amount}</dd></dl>
          {c.disputed && <section className="versions"><h4>Two versions of this attempt</h4>
            <div><b>Courier</b><p>{REASONS[c.reason]}. “{c.remark}”</p></div>
            <div><b>Customer</b><p>“{c.messages.find((m) => m.author === 'customer')?.text}”</p></div></section>}
          <h4>Commitments</h4>
          {c.proposal.map((s) => <Stub key={s.action} {...s} state="asked" />)}
          <Ledger entries={c.ledger} />
          <h4>Address</h4>
          <p className={now ? 'was' : ''}>{describe('address', old)}</p>
          {now && <p>{describe('address', now)}</p>}
          {human && !stopped && <><h4>Act on it</h4><Act key={c.id} c={c} done={reload} fail={setNote} /></>}
        </>}
        {tab === 'timeline' && <ol className="timeline">{c.timeline.map((t, i) => <li key={i}><small>{t.at ? `${day(t.at)}, ${time(t.at)}` : ''}</small><b>{t.who}: {t.what}</b>{t.detail && <p>{t.detail}</p>}</li>)}</ol>}
        {tab === 'explain' && <Explain id={id} />}
        {tab === 'replay' && <Replay key={id} id={id} />}
        {tab === 'model' && <>{c.model_calls.length === 0
          ? <p className="quiet">No text from this conversation has been sent to an AI model. The built-in reader understood every message.</p>
          : <><p className="quiet">This is exactly what left the building, word for word.</p>{c.model_calls.map((m, i) => <section key={i} className="why"><pre>{m.sent}</pre><p className="quiet">{m.error ? `Failed: ${m.error}` : `Answer: ${JSON.stringify(m.result)}`}</p></section>)}</>}</>}
      </div>
    </aside>
  </>
}
