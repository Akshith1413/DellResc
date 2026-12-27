import { useState } from 'react'
import { call, REASONS, usePoll, type Detail } from './api'
import { Replay, Ledger } from './Case'
import { Chat } from './Chat'
import { Stub } from './Stub'

export function Lab({ id, go }: { id: string; go: (p: string) => void }) {
  const [reason, setReason] = useState('CUSTOMER_NOT_REACHABLE')
  const [language, setLanguage] = useState('en')
  const [note, setNote] = useState('')
  const { data: c, reload } = usePoll<Detail>(id ? `/console/conversations/${id}` : null, 1500)
  async function run(job: () => Promise<unknown>, during = '', after = '') {
    setNote(during)
    try { await job(); setNote(after); reload() } catch (e) { setNote((e as Error).message) }
  }
  const start = () => run(async () => go(`/lab/${(await call('/console/lab', { reason, language })).id}`), 'Creating an NDR in the TMS sandbox…')
  return (
    <main className="page lab">
      <header className="page-head"><div><h1>Lab</h1><p>Be the customer. Every message here goes through the real agent to the real TMS sandbox.</p></div></header>
      <div className="lab-grid">
        <section className="controls">
          <h2>Shipment</h2>
          <label>Why it failed<select value={reason} onChange={(e) => setReason(e.target.value)}>{Object.entries(REASONS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label>Language on file<select value={language} onChange={(e) => setLanguage(e.target.value)}><option value="en">English</option><option value="hi">Hindi</option><option value="ta">Tamil</option></select></label>
          <button className="primary" onClick={start}>{id ? 'Start another' : 'Start conversation'}</button>
          {id && c && <>
            <h2>Break it</h2>
            <label className="switch"><input type="checkbox" checked={c.losing_next} onChange={(e) => run(() => call(`/console/lab/${id}/lose-next`, { on: e.target.checked }))} />
              <span>Lose the next TMS reply<small>The write goes through, but we never hear back. Watch the stub stay hatched until there is proof.</small></span></label>
            <button onClick={() => run(async () => { const r = await call(`/console/lab/${id}/skip-ahead`, {}); setNote(r.ran === 'remind' ? 'Two hours later: the one reminder went out.' : r.ran ? 'Still no reply: handed to the desk.' : 'Nothing is scheduled.') }, '', ' ')}>Skip the waiting time</button>
            <h2>Replay it</h2><Replay key={id} id={id} />
          </>}
          <h2>Fill the desk</h2>
          <button onClick={() => run(() => call('/console/lab/crowd', { count: 12 }), '', 'Twelve simulated customers are replying. It takes a few minutes, because the TMS allows 30 requests a minute.')}>Let sample customers reply</button>
          {note.trim() && <p className="note" role="status">{note}</p>}
        </section>
        <section>{id ? <Chat key={id} id={id} onSent={reload} /> : <div className="phone"><p className="note">Start a conversation and the customer's phone appears here.</p></div>}</section>
        <section className="proofs"><h2>What the TMS knows</h2>
          {c ? <>{c.proposal.map((s) => <Stub key={s.action} {...s} state="asked" />)}<Ledger entries={c.ledger} />
            <button className="link" onClick={() => go(`/desk/${id}`)}>Open on the desk</button></> : <p className="quiet">A stub is outlined when the agent has asked, hatched while a write has no proof, and stamped once the TMS has it on record.</p>}
        </section>
      </div>
    </main>
  )
}
