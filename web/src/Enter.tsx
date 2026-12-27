import { useEffect, useState } from 'react'
import { call } from './api'
import { Mark, useDemo } from './Welcome'

export function Enter({ mode, go, signedIn }: { mode: 'login' | 'register'; go: (to: string) => void; signedIn: () => Promise<void> }) {
  const [f, setF] = useState({ name: '', email: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [show, setShow] = useState(false)
  const [open, setOpen] = useState(true)
  const demo = useDemo(go, signedIn)
  const isNew = mode === 'register'
  useEffect(() => { call<{ open: boolean }>('/console/access').then((a) => setOpen(a.open), () => {}) }, [])
  useEffect(() => setError(''), [mode])
  const type = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value })

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (isNew && f.password.length < 8) return setError('Use at least 8 characters for the password.')
    setBusy(true)
    setError('')
    try {
      await (isNew ? call('/console/register', f) : call('/console/login', { name: f.email, password: f.password }))
      await signedIn()
      go(isNew ? '/lab' : '/desk')
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <main className="enter">
      <a className="wordmark" href="/" onClick={(e) => { e.preventDefault(); go('/') }}><Mark />DellResc</a>
      <form className="card" onSubmit={submit}>
        <h1>{isNew ? 'Create your account' : 'Welcome back'}</h1>
        <p className="quiet">{isNew ? 'You can start a test conversation straight away.' : 'Sign in to the delivery rescue desk.'}</p>
        {isNew && <label>Your name<input value={f.name} onChange={type('name')} required maxLength={30} autoComplete="name" autoFocus /></label>}
        <label>{isNew ? 'Email' : 'Email or desk name'}<input type={isNew ? 'email' : 'text'} value={f.email} onChange={type('email')} required maxLength={120} autoComplete={isNew ? 'email' : 'username'} autoFocus={!isNew} /></label>
        <label><span className="between">Password<button type="button" className="link" onClick={() => setShow(!show)}>{show ? 'Hide' : 'Show'}</button></span>
          <input type={show ? 'text' : 'password'} value={f.password} onChange={type('password')} required maxLength={200} autoComplete={isNew ? 'new-password' : 'current-password'} aria-describedby={isNew ? 'pw' : undefined} />
          {isNew && <small id="pw">At least 8 characters. We do not check your email or send anything to it.</small>}</label>
        {error && <p className="note bad" role="alert">{error}</p>}
        <button className="primary big" disabled={busy}>{busy ? 'One moment…' : isNew ? 'Create account' : 'Sign in'}</button>
        {open && <button type="button" className="big" disabled={demo.busy} onClick={demo.open}>{demo.busy ? 'Opening…' : 'Skip and try the demo'}</button>}
      </form>
      {open && <p>{isNew ? 'Already have an account?' : 'New here?'} <button className="link" onClick={() => go(isNew ? '/login' : '/register')}>{isNew ? 'Sign in' : 'Create an account'}</button></p>}
    </main>
  )
}
