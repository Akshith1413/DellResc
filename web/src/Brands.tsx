import { useState } from 'react'
import { call, LANGS, usePoll } from './api'

type Settings = { actions: Record<string, string>; languages: string[]; quiet_from: number; quiet_to: number; reminder_minutes: number; handover_minutes: number; tone: string; contact: string }
const ACTIONS: Record<string, string> = { reattempt: 'Book a re-attempt', address: 'Correct the address', prepaid: 'Send a payment link', rto: 'Confirm a return' }

function Card({ brand, saved }: { brand: string; saved: Settings }) {
  const [s, setS] = useState(saved)
  const [note, setNote] = useState('')
  const change = (part: Partial<Settings>) => { setS({ ...s, ...part }); setNote('') }
  async function save(e: React.FormEvent) {
    e.preventDefault()
    try { setS(await call(`/console/brands/${encodeURIComponent(brand)}`, s, 'PUT')); setNote('Saved. New messages follow these settings.') } catch (err) { setNote((err as Error).message) }
  }
  return (
    <form className="brand" onSubmit={save}>
      <h2>{brand}</h2>
      <fieldset><legend>What the agent may do</legend>{Object.entries(ACTIONS).map(([k, label]) => (
        <div className="dial" key={k} role="radiogroup" aria-label={label}><span>{label}</span>
          {[['auto', 'By itself'], ['approve', 'After approval'], ['off', 'Never']].map(([v, t]) => <label key={v}><input type="radio" name={`${brand}-${k}`} checked={s.actions[k] === v} onChange={() => change({ actions: { ...s.actions, [k]: v } })} />{t}</label>)}</div>))}</fieldset>
      <fieldset><legend>Languages</legend><div className="row">{Object.entries(LANGS).map(([k, v]) => <label key={k} className="check"><input type="checkbox" checked={s.languages.includes(k)} onChange={(e) => change({ languages: e.target.checked ? [...s.languages, k] : s.languages.filter((x) => x !== k) })} />{v}</label>)}</div></fieldset>
      <div className="row">
        <label>Tone<select value={s.tone} onChange={(e) => change({ tone: e.target.value })}><option value="friendly">Friendly</option><option value="formal">Formal</option></select></label>
        <label>Quiet from (hour)<input type="number" min={0} max={23} value={s.quiet_from} onChange={(e) => change({ quiet_from: +e.target.value })} /></label>
        <label>Quiet until (hour)<input type="number" min={0} max={23} value={s.quiet_to} onChange={(e) => change({ quiet_to: +e.target.value })} /></label>
        <label>Reminder after (minutes)<input type="number" min={1} value={s.reminder_minutes} onChange={(e) => change({ reminder_minutes: +e.target.value })} /></label>
        <label>Desk after reminder (minutes)<input type="number" min={1} value={s.handover_minutes} onChange={(e) => change({ handover_minutes: +e.target.value })} /></label>
      </div>
      <label>Support contact, given when the agent closes a conversation<input value={s.contact} onChange={(e) => change({ contact: e.target.value })} maxLength={120} /></label>
      <div className="row"><button className="primary">Save</button>{note && <span role="status">{note}</span>}</div>
    </form>
  )
}

export function Brands() {
  const { data, error } = usePoll<{ brand: string; settings: Settings }[]>('/console/brands', 3600000)
  const [open, setOpen] = useState('')
  if (!data) return <main className="empty"><p>{error || 'Opening…'}</p></main>
  const shown = data.find((b) => b.brand === open) ?? data[0]
  return (
    <main className="page"><header className="page-head"><div><h1>Brands</h1><p>Refunds, discounts and free delivery are not on this page. The agent cannot offer them for any brand.</p></div></header>
      {shown ? <div className="brands"><nav>{data.map((b) => <button key={b.brand} aria-pressed={b === shown} onClick={() => setOpen(b.brand)}>{b.brand}</button>)}</nav><Card key={shown.brand} brand={shown.brand} saved={shown.settings} /></div>
        : <p className="quiet">Brands appear once their NDRs have been read from the TMS.</p>}</main>
  )
}
