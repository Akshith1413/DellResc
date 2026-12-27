import { useState } from 'react'
import { call, usePoll, type Msg } from './api'
import { Thread } from './Thread'

type View = { brand: string; item: string; awb_tail: string; language: string; closed: boolean; with_person: boolean; messages: Msg[] }
const HINT: Record<string, string> = { en: 'Message', hinglish: 'Message likhiye', hi: 'संदेश लिखें', ta: 'செய்தியை எழுதுங்கள்' }

/** The customer's phone. Also embedded in the lab. */
export function Chat({ id, onSent }: { id: string; onSent?: () => void }) {
  const { data, error, reload } = usePoll<View>(`/chat/${id}`, 3000)
  const [text, setText] = useState('')
  const [pending, setPending] = useState<{ key: string; text: string; failed?: boolean } | null>(null)

  async function send(words: string, key: string = crypto.randomUUID()) {
    if (!words.trim() || (pending && !pending.failed)) return
    setPending({ key, text: words })
    setText('')
    try {
      await call(`/chat/${id}/messages`, { text: words, client_id: key })
      await reload()
      setPending(null)
      onSent?.()
    } catch {
      setPending({ key, text: words, failed: true })
    }
  }

  if (!data) return <div className="phone"><p className="note">{error || 'Opening your chat…'}</p></div>
  const arrived = pending && data.messages.at(-1)?.author === 'customer' && data.messages.at(-1)?.text === pending.text
  const shown: Msg[] = pending && !arrived
    ? [...data.messages, { id: -1, author: 'customer', text: pending.text, at: new Date().toISOString(), choices: null, receipt: null }]
    : data.messages
  return (
    <div className="phone" lang={data.language === 'hinglish' ? 'hi-Latn' : data.language}>
      <header>
        <div className="avatar" aria-hidden>{data.brand[0]}</div>
        <div><b>{data.brand} delivery</b><small>{data.item ?? 'Parcel'}, order ending {data.awb_tail}</small></div>
      </header>
      <Thread messages={shown} side="customer" onChoice={pending || data.closed ? undefined : send} />
      {pending && !pending.failed && <p className="typing" role="status"><i /><i /><i /><span className="sr">Checking</span></p>}
      {pending?.failed && <p className="note bad">Not sent. <button className="link" onClick={() => send(pending.text, pending.key)}>Try again</button></p>}
      {data.closed ? <p className="note">You asked us to stop. We will not message you again.</p> : (
        <form onSubmit={(e) => { e.preventDefault(); send(text) }}>
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder={HINT[data.language]} aria-label={HINT[data.language]} maxLength={2000} />
          <button disabled={!text.trim() || (!!pending && !pending.failed)} aria-label="Send">
            <svg viewBox="0 0 24 24" width="20" aria-hidden><path d="M3 11.5 21 3l-6.5 18-3-7.5z" fill="currentColor" /></svg>
          </button>
        </form>
      )}
    </div>
  )
}
