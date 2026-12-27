import '@fontsource-variable/anek-devanagari'
import '@fontsource-variable/anek-latin'
import '@fontsource-variable/anek-tamil'
import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { call } from './api'
import { Board } from './Board'
import { Brands } from './Brands'
import { Chat } from './Chat'
import { Desk } from './Desk'
import { Lab } from './Lab'
import './styles.css'

function SignIn({ onDone }: { onDone: () => void }) {
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  return (
    <form className="signin" onSubmit={async (e) => { e.preventDefault(); try { await call('/console/login', { name, password }); onDone() } catch (err) { setError((err as Error).message) } }}>
      <h1 className="wordmark">Pakka</h1><p>Sign in to the NDR desk.</p>
      <label>Your name<input value={name} onChange={(e) => setName(e.target.value)} required maxLength={30} autoComplete="name" /></label>
      <label>Desk password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" /></label>
      {error && <p className="note bad" role="alert">{error}</p>}<button className="primary">Sign in</button>
    </form>
  )
}

function App() {
  const [path, setPath] = useState(location.pathname)
  const [me, setMe] = useState<{ name: string } | null | undefined>()
  const go = (to: string) => { history.pushState(null, '', to); setPath(to) }
  const [, page = 'desk', id = ''] = path.split('/')
  const customer = page === 'c'
  const load = () => call('/console/me').then(setMe, () => setMe(null))
  useEffect(() => {
    const back = () => setPath(location.pathname), out = () => setMe(null)
    addEventListener('popstate', back); addEventListener('signed-out', out)
    if (!customer) load()
    return () => { removeEventListener('popstate', back); removeEventListener('signed-out', out) }
  }, [])
  if (customer) return <div className="customer-page"><Chat id={id} /></div>
  if (me === undefined) return null
  if (me === null) return <SignIn onDone={load} />
  const section = page || 'desk'
  return <>
    <header className="top"><span className="wordmark">Pakka</span>
      <nav>{[['desk', 'Desk'], ['board', 'Run board'], ['lab', 'Lab'], ['brands', 'Brands']].map(([k, label]) =>
        <a key={k} href={`/${k}`} aria-current={section === k ? 'page' : undefined} onClick={(e) => { e.preventDefault(); go(`/${k}`) }}>{label}</a>)}</nav>
      <span className="who">{me.name}</span></header>
    {section === 'board' ? <Board go={go} /> : section === 'lab' ? <Lab id={id} go={go} /> : section === 'brands' ? <Brands /> : <Desk id={id} go={go} />}
  </>
}

createRoot(document.getElementById('root')!).render(<App />)
