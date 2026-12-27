import { day, type Payload } from './api'

export type StubState = 'asked' | 'sent' | 'stamped' | 'refused' | 'dropped'
const TITLES: Record<string, string> = {
  reattempt: 'Re-attempt', address: 'Address', prepaid: 'Online payment', rto: 'Return to sender', opt_out: 'No more messages',
}
const STATE_WORDS: Record<StubState, string> = { asked: 'Asked, not confirmed', sent: 'Sent, waiting for proof', stamped: 'On record', refused: 'Refused by TMS', dropped: 'Dropped' }

export function describe(action: string, p: Payload) {
  if (action === 'reattempt') return `${day(p.date)}, ${p.slot}${p.note ? `. ${p.note}` : ''}`
  if (action === 'address') return [p.line1, p.landmark && `near ${p.landmark}`, p.city, p.pincode].filter(Boolean).join(', ')
  if (action === 'prepaid') return 'Cash on delivery to payment link'
  if (action === 'rto') return p.reason === 'customer_did_not_order' ? 'Customer did not order it' : 'Customer refused it'
  return 'Customer asked us to stop'
}

/** A torn-off docket stub. Outlined: asked. Hatched: sent, no proof yet. Stamped: the TMS has it. */
export function Stub({ action, payload, state, fresh }: { action: string; payload: Payload; state: StubState; fresh?: boolean }) {
  return (
    <div className={`stub ${state} ${action === 'rto' || action === 'opt_out' ? 'ending' : ''}`}>
      <div className="stub-body">
        <b>{TITLES[action] ?? action}</b>
        <span>{describe(action, payload)}</span>
      </div>
      <div className="stub-tear">
        {state === 'stamped' ? <span className={`stamp ${fresh ? 'land' : ''}`} aria-label="On record in the TMS">On record</span> : <small>{STATE_WORDS[state]}</small>}
      </div>
    </div>
  )
}

export const entryState = (s: string): StubState => (s === 'confirmed' ? 'stamped' : s === 'rejected' ? 'refused' : s === 'abandoned' ? 'dropped' : 'sent')
