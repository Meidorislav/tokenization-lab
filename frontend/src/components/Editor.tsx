import { Link } from 'react-router'
import { useText } from '../i18n'
import type { Editor, Selection } from '../model'
import { useState } from 'react'
import type { Settings, Ref } from '../api'
import { Button } from './ui/button'
export function Controls({
  value: c,
  change,
  level = 2,
}: {
  value: Settings
  change: (c: Settings) => void
  level?: number
}) {
  const t = useText()
  const set = (patch: Partial<Settings>) => change({ ...c, ...patch })
  const min = c.min_n ?? 3,
    max = c.max_n ?? min
  const sizes = Array.from({ length: 9 }, (_, i) => i + 2)
  return (
    <div className="controls row">
      <div className="seg">
        {(['words', 'characters', 'ngrams'] as const).map((mode) => {
          return (
            <button
              key={mode}
              aria-pressed={c.mode === mode}
              onClick={() => set({ mode, ...(mode === 'ngrams' ? { min_n: min, max_n: max } : {}) })}
            >
              {t[mode]}
            </button>
          )
        })}
      </div>
      {c.mode === 'ngrams' && (
        <div className="row">
          <code>n</code>
          <select
            title={t.bounds}
            aria-label={t.min}
            value={min}
            onChange={(e) => {
              const n = Number(e.target.value)
              set({ min_n: n, max_n: min === max ? n : Math.max(n, max) })
            }}
          >
            {sizes.map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
          –
          <select
            title={t.bounds}
            aria-label={t.max}
            value={max}
            onChange={(e) => set({ max_n: Number(e.target.value) })}
          >
            {sizes
              .filter((n) => n >= min)
              .map((n) => (
                <option key={n}>{n}</option>
              ))}
          </select>
        </div>
      )}
      <label className="toggle">
        <input
          type="checkbox"
          checked={c.lowercase}
          onChange={(e) => set({ lowercase: e.target.checked })}
        />
        {t.lowercase}
      </label>
      {level > 0 && (
        <select
          aria-label={t.weighting}
          value={c.weighting}
          onChange={(e) => set({ weighting: e.target.value as Settings['weighting'] })}
        >
          {(['bow', 'tfidf'] as const).map((k) => (
            <option key={k} value={k}>
              {t[k]}
            </option>
          ))}
        </select>
      )}
      {level > 1 && (
        <select
          aria-label={t.similarity}
          value={c.similarity}
          onChange={(e) => set({ similarity: e.target.value as Settings['similarity'] })}
        >
          {(['cosine', 'dot'] as const).map((k) => (
            <option key={k} value={k}>
              {t[k]}
            </option>
          ))}
        </select>
      )}
    </div>
  )
}
export function QueryBar({
  dataset,
  level,
  update,
  stored,
  config,
}: {
  dataset: Ref
  level: number
  update: Editor['update']
  stored?: Selection
  config: Settings
}) {
  const t = useText()
  const original = stored?.query.text ?? ''
  const [draft, setDraft] = useState(original)
  const tooLong = Array.from(draft).length > 10000
  const changed = original !== draft
  const valid = !!draft.trim() && !tooLong
  const actions = [t.showTokens, t.showWeights, t.findDocs]
  const modes = ['tokens', 'vectors', 'search'] as const
  function submit() {
    if (valid && changed) update({ stored: { ref: dataset, query: { text: draft } } })
  }
  return (
    <section className={stored ? 'query-bar' : 'query-bar start'}>
      <h1 className={stored ? 'sr-only' : undefined}>
        {[t.tokensTitle, t.vectorsTitle, t.searchTitle][level]}
      </h1>
      <search>
        <form
          className="search-form"
          onSubmit={(event) => {
            event.preventDefault()
            submit()
          }}
        >
          <input
            name="query"
            type="search"
            autoComplete="off"
            aria-label={t.customQuery}
            placeholder={t.prompt}
            value={draft}
            pattern=".*\S.*"
            required
            onChange={(event) => setDraft(event.target.value)}
          />
          <Button type="submit" variant="default" disabled={tooLong || (!!stored && !changed)}>
            {actions[level]}
          </Button>
        </form>
      </search>
      {tooLong ? (
        <p role="alert" className="error">
          {t.invalid_request}
        </p>
      ) : (
        stored && changed && <p role="status">{t.draftHint}</p>
      )}
      {stored?.query.id && (
        <details className="context">
          <summary>
            {t.query} {stored.query.id} · {t.candidates} {stored.query.judgments.length}
          </summary>
          {t.limits}
        </details>
      )}
      {stored?.doc && level === 0 && (
        <div className="panel stack">
          <div className="between">
            <b>
              {t.document} · {stored.doc.id} {stored.doc.title}
            </b>
            <Button onClick={() => update({ stored: { ...stored, doc: undefined } })}>
              {t.showTokens} · {t.query}
            </Button>
          </div>
          <details>
            <summary>{t.readDoc}</summary>
            <p className="long">{stored.doc.text}</p>
          </details>
        </div>
      )}
      <div className="view-row">
        <nav className="views" aria-label={t.workspace}>
          {modes.map((mode, i) => {
            return (
              <Link
                key={mode}
                to={'/' + mode}
                aria-label={t[mode]}
                aria-current={i === level ? 'page' : undefined}
                onClick={(event) => {
                  if (tooLong) {
                    event.preventDefault()
                    return
                  }
                  if (!draft.trim() && changed) update({ stored: undefined })
                  else submit()
                }}
              >
                {t[mode]}
              </Link>
            )
          })}
        </nav>
        {stored && (
          <button className="link reset" onClick={() => update({ stored: undefined })}>
            {t.newQuery}
          </button>
        )}
      </div>
      {stored && (
        <details className="options" open={level === 0} key={level}>
          <summary>{level === 1 ? t.setupToken : t.settings}</summary>
          <Controls
            value={config}
            change={(config) => update({ config })}
            level={level === 1 ? 0 : level}
          />
        </details>
      )}
    </section>
  )
}
