import { useState } from 'react'
import { day, LANGS, usePoll } from './api'

type Group = { name: string; contacted: number; rescued: number }
type Overview = {
  metrics: {
    open_ndrs: number; contacted: number; replied: number; resolved: number; rescued: number; rescued_pct: number | null
    minutes_to_resolve: number | null; minutes_to_first_contact: number | null; disputed: number; with_desk: number; simulated: number
    outcomes: Record<string, number>; by_reason: Group[]; by_language: Group[]; by_brand: Group[]
    disputes: { brand: string; city: string; remark: string; count: number }[]
    cost: { messages: number; message_inr: number; model_calls: number; model_inr: number; desk_minutes: number; desk_rate: number | null; per_rescue: number | null }
  }
  board: { date: string; sunday: boolean; slots: Record<string, { awb: string; brand: string; city: string; conversation_id: string; prepaid: boolean }[]> }[]
  quota: { used: number; limit: number }
}

const span = (m: number | null) => (m === null ? 'No data' : m < 1 ? 'Under 1 min' : m < 90 ? `${Math.round(m)} min` : m < 2880 ? `${(m / 60).toFixed(1)} h` : `${(m / 1440).toFixed(1)} days`)

function Rates({ title, rows, names }: { title: string; rows: Group[]; names?: Record<string, string> }) {
  return (
    <table className="rates"><caption>{title}</caption>
      <thead><tr><th scope="col">Group</th><th scope="col">Rescued of contacted</th><th scope="col">Rate</th></tr></thead>
      <tbody>{rows.map((g) => {
        const pct = Math.round((100 * g.rescued) / g.contacted)
        return <tr key={g.name} title={`${g.rescued} rescued of ${g.contacted} contacted`}><th scope="row">{names?.[g.name] ?? g.name}</th>
          <td><span className="bar"><i style={{ width: `${pct}%` }} /></span>{g.rescued} of {g.contacted}</td><td>{pct}%</td></tr>
      })}</tbody>
    </table>
  )
}

export function Board({ go }: { go: (p: string) => void }) {
  const [brand, setBrand] = useState('')
  const { data, error } = usePoll<Overview>(`/console/overview?brand=${encodeURIComponent(brand)}`, 5000)
  const all = usePoll<{ brands: string[] }>('/console/conversations?limit=1', 60000)
  if (!data) return <main className="empty"><p>{error || 'Adding it up…'}</p></main>
  const m = data.metrics
  return (
    <main className="page">
      <header className="page-head"><h1>Run board</h1>
        <label>Brand <select value={brand} onChange={(e) => setBrand(e.target.value)}><option value="">All brands</option>{all.data?.brands.map((b) => <option key={b}>{b}</option>)}</select></label></header>
      {m.simulated > 0 && <p className="banner">{m.simulated} of {m.contacted} conversations have simulated customers. These numbers show the system working, not real customer behaviour.</p>}
      <section className="stats">
        <div className="hero"><b>{m.rescued_pct === null ? 'No data' : `${m.rescued_pct}%`}</b><span>Rescued</span><small>{m.rescued} of {m.contacted} contacted have a new slot, a fixed address or a payment link on record in the TMS</small></div>
        <div><b>{m.contacted}</b><span>Contacted</span><small>{m.replied} replied, out of {m.open_ndrs} NDRs</small></div>
        <div><b>{m.resolved}</b><span>Resolved</span><small>Includes returns and opt-outs</small></div>
        <div><b>{span(m.minutes_to_resolve)}</b><span>Median time to resolve</span><small>From our first message to a final outcome</small></div>
        <div><b>{m.cost.per_rescue === null ? 'No data' : `₹${m.cost.per_rescue}`}</b><span>Estimated cost per rescue</span><small>{m.cost.messages} messages ₹{m.cost.message_inr} (assumed rate), AI ₹{m.cost.model_inr}, desk {m.cost.desk_minutes} min{m.cost.desk_rate ? ` at ₹${m.cost.desk_rate}` : ' (rate not set, so not counted)'}</small></div>
      </section>
      <h2>Next four days, as the TMS has them</h2>
      <section className="run">{data.board.map((d) => (
        <div key={d.date} className={d.sunday ? 'closed' : ''}><h3>{day(d.date)}</h3>
          {d.sunday ? <p className="quiet">No deliveries on Sunday</p> : ['morning', 'afternoon', 'evening'].map((s) => (
            <div key={s} className="lane"><h4>{s} <span>{d.slots[s].length || ''}</span></h4>
              {d.slots[s].slice(0, 6).map((x) => <button key={x.awb} className="mini" onClick={() => x.conversation_id && go(`/desk/${x.conversation_id}`)}>{x.brand}, {x.city}{x.prepaid ? ', link sent' : ''}</button>)}
              {d.slots[s].length > 6 && <small className="quiet">and {d.slots[s].length - 6} more</small>}
              {!d.slots[s].length && <small className="quiet">Empty</small>}</div>))}
        </div>))}</section>
      <section className="split">
        <Rates title="By reason" rows={m.by_reason} /><Rates title="By language" rows={m.by_language} names={LANGS} /><Rates title="By brand" rows={m.by_brand} />
        <table className="rates"><caption>Attempts customers dispute</caption><thead><tr><th scope="col">Brand and city</th><th scope="col">Courier remark</th><th scope="col">Count</th></tr></thead>
          <tbody>{m.disputes.map((d, i) => <tr key={i}><th scope="row">{d.brand}, {d.city}</th><td>{d.remark}</td><td>{d.count}</td></tr>)}{!m.disputes.length && <tr><td colSpan={3} className="quiet">No disputes so far</td></tr>}</tbody></table>
      </section>
      <p className="quiet">TMS requests in the last minute: {data.quota.used} of {data.quota.limit}. Deliveries completed are not shown, because the sandbox does not report them.</p>
    </main>
  )
}
