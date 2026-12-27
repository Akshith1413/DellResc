import { useEffect, useRef } from 'react'
import { time, type Msg } from './api'

export function Thread({ messages, onChoice, side = 'desk' }: { messages: Msg[]; onChoice?: (text: string) => void; side?: 'desk' | 'customer' }) {
  const end = useRef<HTMLDivElement>(null)
  const count = messages.length
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }) }, [count])
  const last = messages[count - 1]
  const mine = side === 'customer' ? ['customer'] : ['agent', 'human']
  return (
    <div className="thread" role="log" aria-label="Messages">
      {messages.map((m) => (
        <div key={m.id} className={`msg ${mine.includes(m.author) ? 'mine' : 'theirs'} ${m.author}`}>
          {m.author === 'human' && <small className="by">Dellivery team</small>}
          <p>{m.text}</p>
          <small className="meta">
            {m.receipt && <span className="proof" title="The TMS confirmed this before the message was sent">On record</span>}
            {time(m.at)}
          </small>
        </div>
      ))}
      {onChoice && last?.choices && (
        <div className="choices">{last.choices.map((c) => <button key={c.label} onClick={() => onChoice(c.send)}>{c.label}</button>)}</div>
      )}
      <div ref={end} />
    </div>
  )
}
