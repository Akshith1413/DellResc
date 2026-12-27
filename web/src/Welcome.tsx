import { useEffect, useRef, useState } from 'react'
import { call } from './api'
import { Stub, type StubState } from './Stub'

type Beat = { who: 'agent' | 'customer'; text: string } | { stub: StubState; note: string }
type Scene = { tab: string; about: string; action: string; payload: Record<string, string>; beats: Beat[] }

const soon = (() => {
  const d = new Date(Date.now() + 86400000)
  if (d.getDay() === 0) d.setDate(d.getDate() + 1)
  return d
})()
const iso = `${soon.getFullYear()}-${String(soon.getMonth() + 1).padStart(2, '0')}-${String(soon.getDate()).padStart(2, '0')}`
const named = soon.toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' })

const SCENES: Scene[] = [
  {
    tab: 'Nobody was home', about: 'Riya, Hinglish', action: 'reattempt', payload: { date: iso, slot: 'evening' },
    beats: [
      { who: 'agent', text: 'Courier delivery ke liye aap tak nahi pahunch paya. Kis din aur kis time aayein? Subah, dopahar ya shaam ho sakta hai.' },
      { who: 'customer', text: `${soon.toLocaleDateString('en-IN', { weekday: 'long' })} shaam ko bhej do` },
      { stub: 'asked', note: 'The agent understood a day and a slot. Nothing is booked until Riya says yes.' },
      { who: 'agent', text: `${named}, shaam ke liye delivery book kar doon? Confirm karne ke liye haan likhein.` },
      { who: 'customer', text: 'haan' },
      { stub: 'sent', note: 'The booking has been sent to the courier. No answer yet, so Riya has not been told anything.' },
      { stub: 'stamped', note: 'The courier system has it on record. Only now does the agent say so.' },
      { who: 'agent', text: `Ho gaya. Aapki delivery ${named}, shaam ke liye book hai.` },
    ],
  },
  {
    tab: 'Wrong pincode', about: 'Arjun, English', action: 'address', payload: { line1: 'Flat 302, Shanti Apartments', landmark: 'SBI ATM', pincode: '110016' },
    beats: [
      { who: 'agent', text: 'Our courier could not find the address. Please send the full address with house number, a landmark and the pincode.' },
      { who: 'customer', text: 'Flat 302, Shanti Apartments, near SBI ATM, 11001' },
      { who: 'agent', text: "The pincode 11001 doesn't look right. A pincode has 6 digits. Could you send it again?" },
      { who: 'customer', text: '110016' },
      { stub: 'asked', note: 'The address is read back before it is saved. It is never sent to an AI company.' },
      { who: 'agent', text: 'Please check the address: Flat 302, Shanti Apartments, (near SBI ATM), 110016. Is this correct? Reply yes to save it.' },
      { who: 'customer', text: 'yes' },
      { stub: 'sent', note: 'Sent to the courier system, waiting for proof.' },
      { stub: 'stamped', note: 'Saved. The rider will see the corrected address.' },
      { who: 'agent', text: 'Your address is saved: Flat 302, Shanti Apartments (near SBI ATM), 110016.' },
    ],
  },
  {
    tab: 'The system goes silent', about: 'Karthik, English', action: 'reattempt', payload: { date: iso, slot: 'morning' },
    beats: [
      { who: 'agent', text: `Shall I book the delivery for ${named}, morning? Reply yes to confirm.` },
      { who: 'customer', text: 'yes' },
      { stub: 'sent', note: 'The courier system took the booking, but its reply got lost. Most bots would now say "booked", or book it twice.' },
      { stub: 'sent', note: 'DellResc does neither. It asks again with the same key, so the courier can tell it is the same booking.' },
      { stub: 'stamped', note: 'Found it: one booking, not two. The courier is not penalised and Karthik hears the truth.' },
      { who: 'agent', text: `Done. Your delivery is booked for ${named}, morning.` },
    ],
  },
]

function Walkthrough() {
  const [pick, setPick] = useState(0)
  const [at, setAt] = useState(1)
  const chat = useRef<HTMLDivElement>(null)
  const scene = SCENES[pick]
  const next = scene.beats[at]
  const waiting = next && 'who' in next && next.who === 'customer' ? next.text : null
  const past = scene.beats.slice(0, at)
  const stub = past.filter((b) => 'stub' in b).at(-1) as { stub: StubState; note: string } | undefined
  useEffect(() => {
    if (!next || waiting) return
    const timer = setTimeout(() => setAt(at + 1), stub && 'stub' in next ? 2600 : 1100)
    return () => clearTimeout(timer)
  }, [pick, at])
  useEffect(() => { chat.current?.scrollTo({ top: chat.current.scrollHeight }) }, [pick, at])
  return (
    <div className="walk">
      <div className="walk-tabs" role="group" aria-label="Choose a situation">{SCENES.map((s, i) => (
        <button key={s.tab} aria-pressed={i === pick} onClick={() => { setPick(i); setAt(1) }}>{s.tab}</button>))}</div>
      <div className="walk-stage">
        <div className="phone">
          <header><div className="avatar" aria-hidden>{scene.about[0]}</div><div><b>{scene.about.split(',')[0]}'s phone</b><small>{scene.about.split(', ')[1]}</small></div></header>
          <div className="thread" ref={chat} role="log" aria-label="Example conversation">{past.map((b, i) => 'who' in b && (
            <div key={`${pick}-${i}`} className={`msg rise ${b.who === 'customer' ? 'mine' : 'theirs'}`}><p>{b.text}</p></div>))}</div>
          <div className="walk-reply">{waiting
            ? <button className="primary" onClick={() => setAt(at + 1)}><small>Tap to reply</small>{waiting}</button>
            : next ? <p className="typing" role="status"><i /><i /><i /><span className="sr">Working</span></p>
              : <button onClick={() => setAt(1)}>Play again</button>}</div>
        </div>
        <div className="walk-proof">
          <h3>What the courier system knows</h3>
          {stub ? <Stub key={`${pick}-${stub.stub}`} action={scene.action} payload={scene.payload} state={stub.stub} fresh={stub.stub === 'stamped'} /> : <div className="stub-blank">Nothing yet</div>}
          <p aria-live="polite">{stub?.note ?? 'Reply as the customer and watch this ticket change.'}</p>
        </div>
      </div>
      <p className="quiet">A scripted example. The live demo runs the real agent.</p>
    </div>
  )
}

const RULES = [
  ['It never says "booked" without proof', 'Every confirmation comes from a receipt issued by the courier system. The code has no other way to write one.'],
  ['It never books twice', 'If a reply is lost or the server restarts, it finishes the same booking. It does not start a new one.'],
  ['It never makes up a promise', 'No refunds, discounts or free delivery. Replies are written in advance, not generated.'],
  ['It keeps addresses private', 'An address typed by a customer is never sent to an AI company.'],
  ['STOP means stop', 'One message ends it. That customer is not messaged again.'],
  ['It knows when to ask a person', 'After one reminder, or when it is unsure, a teammate gets the whole conversation.'],
]

/** Opens the shared demo desk, or the sign-in page where that is switched off. */
export function useDemo(go: (to: string) => void, signedIn: () => Promise<void>) {
  const [busy, setBusy] = useState(false)
  return { busy, open: async () => { setBusy(true); try { await call('/console/demo', {}); await signedIn(); go('/lab') } catch { go('/login') } finally { setBusy(false) } } }
}

export function Mark() {
  return <svg className="mark" viewBox="0 0 32 32" aria-hidden><path d="M6 6h20a3 3 0 0 1 3 3v4a3 3 0 0 0 0 6v4a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3v-4a3 3 0 0 0 0-6V9a3 3 0 0 1 3-3z" fill="currentColor" /><path d="m10 16.5 4 4 8-9" stroke="#fff" strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" /></svg>
}

export function Welcome({ me, go, signedIn }: { me: { name: string } | null; go: (to: string) => void; signedIn: () => Promise<void> }) {
  const demo = useDemo(go, signedIn)
  const start = me
    ? <button className="primary big" onClick={() => go('/desk')}>Open the desk</button>
    : <button className="primary big" disabled={demo.busy} onClick={demo.open}>{demo.busy ? 'Opening…' : 'Try the live demo'}</button>
  return (
    <div className="welcome">
      <header className="welcome-top"><span className="wordmark"><Mark />DellResc</span>
        <nav>{me ? <button onClick={() => go('/lab')}>Open the Lab</button> : <><button className="plain" onClick={() => go('/login')}>Sign in</button><button onClick={() => go('/register')}>Create account</button></>}</nav></header>
      <main>
        <section className="hero-block">
          <div>
            <h1>The delivery failed. The order can still be saved.</h1>
            <p className="lead">DellResc messages the customer, sorts out a new time, the right address or the payment, and puts it into the courier's system. It works in English, Hinglish, हिन्दी and தமிழ்.</p>
            <div className="row">{start}{!me && <button className="big" onClick={() => go('/register')}>Create account</button>}</div>
            {!me && <p className="quiet">The demo needs no account. It uses test shipments, not real customers.</p>}
          </div>
          <Walkthrough />
        </section>
        <section className="band">
          <h2>Why this matters</h2>
          <p>When nobody follows up a failed delivery, the parcel goes back. The brand pays for shipping twice and loses the sale. Usually the fix is one short conversation: "come tomorrow evening" or "the pincode is wrong".</p>
          <p>The hard part is trust. If a bot says "booked" and the courier never got it, the customer waits at home for nothing. DellResc is built so that cannot happen quietly.</p>
        </section>
        <section><h2>Six promises the system keeps</h2>
          <ul className="rules">{RULES.map(([title, text]) => <li key={title}><h3>{title}</h3><p>{text}</p></li>)}</ul></section>
        <section className="tested"><h2>What we tested</h2>
          <dl>
            <div><dt>Supplied sample conversations handled as expected</dt><dd>300 of 300</dd></div>
            <div><dt>Our own edge cases, with the courier system failing at random</dt><dd>122 of 122</dd></div>
            <div><dt>New wording it had never seen, first try, with no wrong bookings</dt><dd>32 of 44</dd></div>
          </dl>
          <p className="quiet">These are tests on sandbox data, not results with real customers. We fixed the 12 misses afterwards.</p></section>
        <section className="last"><h2>Be the customer for two minutes</h2><p>Type anything, in any of the four languages. Then make the courier system fail and see what happens.</p>{start}</section>
      </main>
    </div>
  )
}
