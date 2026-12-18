import '@fontsource-variable/jetbrains-mono/index.css'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation, Navigate } from 'react-router'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy, Suspense, useState, useEffect } from 'react'
import { LanguageContext, useText, type Language } from './i18n'
import { useDatasets } from './api'
import { defaults, type Editor, type Lab, input } from './model'
import { QueryBar } from './components/Editor'
import { Busy, Install, Problem } from './components/common'

import Tokens from './pages/Tokens'
import '@fontsource-variable/inter/index.css'
import './style.css'
const Matrix = lazy(() => import('./pages/Matrix')),
  SearchPage = lazy(() => import('./pages/Search')),
  Datasets = lazy(() => import('./pages/Datasets')),
  Experiments = lazy(() => import('./pages/Experiments')),
  Runs = lazy(() => import('./pages/Runs'))
const client = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
})
const views = ['tokens', 'vectors', 'search'] as const
const pages = ['datasets', 'experiments', 'history'] as const
function Workspace({ level, lab, update }: Editor & { level: number }) {
  const list = useDatasets()
  const { stored, config } = lab
  if (list.error) return <Problem error={list.error} retry={list.refetch} />
  if (!list.data) return <Busy />
  const installed = list.data.filter((d) => d.available && d.version)
  if (!installed.length) return <Install />
  const ref = stored?.ref ?? lab.dataset
  const selected = installed.find((d) => d.dataset_id === ref?.dataset_id && d.version === ref.version)
  if (ref && !selected) return <Install />
  const dataset = selected ?? installed[0]
  const active = selected ? stored : undefined
  const data = active && input(active, config)
  return (
    <>
      <QueryBar
        key={JSON.stringify([dataset.version, active?.query, active?.doc?.id])}
        dataset={{ dataset_id: dataset.dataset_id, version: dataset.version! }}
        stored={active}
        level={level}
        update={update}
        config={config}
      />
      <Suspense fallback={<Busy />}>
        {data &&
          (level === 0 ? (
            <Tokens key={data.text} data={data} />
          ) : level === 1 ? (
            <Matrix
              change={(weighting) => update({ config: { ...config, weighting } })}
              key={JSON.stringify([data.source, data.tokenization])}
              data={data}
            />
          ) : (
            <SearchPage
              key={JSON.stringify([data.source, data.tokenization, data.weighting, data.similarity])}
              data={data}
            />
          ))}
      </Suspense>
    </>
  )
}
function App({ language, setLanguage }: { language: Language; setLanguage: (v: Language) => void }) {
  const t = useText(),
    { pathname } = useLocation(),
    [lab, set] = useState<Lab>({ config: defaults })
  const slug = pathname.split('/')[1]
  const page = [...views, ...pages].find((name) => name === slug) ?? 'search'
  const workspace = !pages.some((name) => name === page)
  const editor = {
    lab,
    update: (value: Partial<Lab>) =>
      set((prev) => ({
        ...prev,
        ...value,
        dataset: value.stored?.ref ?? value.dataset ?? prev.dataset,
      })),
  }
  useEffect(() => {
    document.documentElement.lang = language
    localStorage.setItem('language', language)
    document.title = t[page] + ' · Tokenization Lab'
  }, [language, page, t])
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])
  return (
    <>
      <a className="skip" href="#content">
        {t.skip}
      </a>
      <header>
        <Link className="brand" to="/search">
          Tokenization Lab
        </Link>
        <nav aria-label={t.navigation}>
          <Link to="/search" aria-current={workspace ? 'page' : undefined}>
            {t.lab}
          </Link>
          {pages.map((k) => (
            <NavLink key={k} to={'/' + k}>
              {t[k]}
            </NavLink>
          ))}
        </nav>
        <div className="language" aria-label={t.language} role="group">
          {(['ru', 'en'] as const).map((l) => (
            <button key={l} aria-pressed={l === language} onClick={() => setLanguage(l)}>
              {l.toUpperCase()}
            </button>
          ))}
        </div>
      </header>
      <main id="content">
        {!workspace && <h1>{t[page]}</h1>}
        <Suspense fallback={<Busy />}>
          <Routes>
            {views.map((path, i) => (
              <Route key={path} path={path} element={<Workspace level={i} {...editor} />} />
            ))}
            <Route path="datasets" element={<Datasets {...editor} />} />
            <Route path="experiments" element={<Experiments />} />
            <Route path="history/:id?" element={<Runs {...editor} />} />
            <Route path="*" element={<Navigate to="/search" replace />} />
          </Routes>
        </Suspense>
      </main>
    </>
  )
}
function Root() {
  const [language, setLanguage] = useState<Language>(() =>
    localStorage.getItem('language') === 'en' ? 'en' : 'ru',
  )
  return (
    <LanguageContext.Provider value={language}>
      <App language={language} setLanguage={setLanguage} />
    </LanguageContext.Provider>
  )
}
createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={client}>
    <BrowserRouter>
      <Root />
    </BrowserRouter>
  </QueryClientProvider>,
)
