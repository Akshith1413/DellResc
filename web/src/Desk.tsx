import { useState } from 'react'
import { ago, LANGS, REASONS, usePoll, type Row } from './api'
import { Case } from './Case'

const VIEWS = [['all', 'All'], ['needs_person', 'Needs a person'], ['waiting', 'Waiting for customer'], ['rescued', 'Rescued'], ['returned', 'Returned'], ['disputed', 'Disputed'], ['stopped', 'Stopped']]

export function status(r: Row): [string, string] {
  if (r.state === 'opted_out') return ['stop', 'Opted out']
  if (r.state === 'approval') return ['person', 'Needs approval']
  if (r.owner === 'human') return ['person', 'Needs a person']
  if (r.state === 'confirming') return ['sent', 'Waiting for TMS']
  if (r.outcome === 'reattempt') return ['done', 'Booked']
  if (r.outcome === 'address') return ['done', 'Address fixed']
  if (r.outcome === 'prepaid') return ['done', 'Payment link sent']
  if (r.outcome === 'rto') return ['ended', 'Returning']
  if (r.state === 'closed') return ['stop', 'Closed']
  return ['open', 'Waiting']
}

export function Desk({ id, go }: { id: string; go: (path: string) => void }) {
  const [view, setView] = useState('all')
  const [f, setF] = useState({ brand: '', reason: '', language: '', q: '' })
  const { data, error } = usePoll<{ counts: Record<string, number>; brands: string[]; rows: Row[] }>(`/console/conversations?${new URLSearchParams({ view, ...f })}`, 3000)
  const pick = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value })
  return (
    <div className={`desk ${id ? 'has-case' : ''}`}>
      <section className="queue" aria-label="Conversations">
        <div className="views">{VIEWS.map(([k, label]) => <button key={k} aria-pressed={view === k} className={k === 'needs_person' && data?.counts[k] ? 'alert' : ''} onClick={() => setView(k)}>{label} <span>{data?.counts[k] ?? ''}</span></button>)}</div>
        <div className="filters">
          <input type="search" value={f.q} onChange={pick('q')} placeholder="AWB, name or pincode" aria-label="Search" />
          <select value={f.brand} onChange={pick('brand')} aria-label="Brand"><option value="">All brands</option>{data?.brands.map((b) => <option key={b}>{b}</option>)}</select>
          <select value={f.reason} onChange={pick('reason')} aria-label="Reason"><option value="">All reasons</option>{Object.entries(REASONS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <select value={f.language} onChange={pick('language')} aria-label="Language"><option value="">All languages</option>{Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        </div>
        {error && <p className="note bad">{error}</p>}
        <ul>{data?.rows.map((r) => {
          const [tone, label] = status(r)
          return <li key={r.id}><button className={`ticket ${r.id === id ? 'on' : ''}`} onClick={() => go(`/desk/${r.id}`)}>
            <span className="line"><b>{r.customer}</b><small title="Last activity">{ago(r.updated_at)}</small></span>
            <span className="line"><span>{r.brand}, {r.city}</span><span className={`tag ${tone}`}>{label}</span></span>
            <span className="snippet">{r.owner === 'human' && r.why ? r.why : r.last?.text}</span>
          </button></li>
        })}</ul>
        {data && !data.rows.length && <p className="quiet pad">{view === 'all' && !Object.values(f).some(Boolean) ? 'No conversations yet. The agent contacts customers between 9 am and 9 pm. You can start one yourself in the Lab.' : 'Nothing matches. Clear a filter to see more.'}</p>}
      </section>
      {id ? <Case key={id} id={id} onBack={() => go('/desk')} /> : <main className="empty"><h2>Pick a conversation</h2><p>Start with the ones that need a person. Second attempts are at the top, because the courier will not try a third time.</p><div className="row center"><button className="primary" onClick={() => go('/lab')}>Start a test conversation</button><button onClick={() => go('/board')}>See the results so far</button></div></main>}
    </div>
  )
}
