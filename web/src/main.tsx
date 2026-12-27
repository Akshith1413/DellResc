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
import { Enter } from './Enter'
import { Lab } from './Lab'
import { Mark, Welcome } from './Welcome'
import './styles.css'

function App() {
  const [path, setPath] = useState(location.pathname)
  const [me, setMe] = useState<{ name: string } | null | undefined>()
  const go = (to: string) => { history.pushState(null, '', to); setPath(to); scrollTo(0, 0) }
  const [, page = '', id = ''] = path.split('/')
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
  if (!page) return <Welcome me={me} go={go} signedIn={load} />
  if (page === 'login' || page === 'register') return <Enter mode={page} go={go} signedIn={load} />
  if (me === null) return <Enter mode="login" go={go} signedIn={load} />
  const section = page
  const leave = async () => { await call('/console/logout', {}).catch(() => {}); setMe(null); go('/') }
  return <>
    <header className="top"><a className="wordmark" href="/" aria-label="DellResc home" onClick={(e) => { e.preventDefault(); go('/') }}><Mark /><span>DellResc</span></a>
      <nav>{[['desk', 'Desk'], ['board', 'Run board'], ['lab', 'Lab'], ['brands', 'Brands']].map(([k, label]) =>
        <a key={k} href={`/${k}`} aria-current={section === k ? 'page' : undefined} onClick={(e) => { e.preventDefault(); go(`/${k}`) }}>{label}</a>)}</nav>
      <span className="who">{me.name}</span><button className="plain" onClick={leave}>Sign out</button></header>
    {section === 'board' ? <Board go={go} /> : section === 'lab' ? <Lab id={id} go={go} /> : section === 'brands' ? <Brands /> : <Desk id={id} go={go} />}
  </>
}

createRoot(document.getElementById('root')!).render(<App />)
