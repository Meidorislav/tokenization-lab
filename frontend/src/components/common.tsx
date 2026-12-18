import { useContext, type ReactNode } from 'react'
import { format, LanguageContext, useText, type Key } from '../i18n'
import { Failure, guide } from '../api'
import { Button } from './ui/button'
export function Busy() {
  const t = useText()
  return (
    <p role="status" className="row">
      {t.loading}
    </p>
  )
}
export function Problem({ error, retry }: { error: Error | null; retry?: () => void }) {
  const t = useText()
  if (!error) return null
  return (
    <div role="alert" className="notice error">
      {error instanceof Failure && Object.hasOwn(t, error.message) ? t[error.message as Key] : t.network}{' '}
      {error instanceof Failure && error.fields.join(', ')}{' '}
      {retry && <Button onClick={retry}>{t.retry}</Button>}
    </div>
  )
}
export function Install() {
  const t = useText()
  return (
    <section className="panel stack setup">
      <h2>{t.noCorpus}</h2>
      <p>{t.install}</p>
      <a target="_blank" rel="noreferrer" href={guide}>
        {t.setup}
      </a>
    </section>
  )
}
export function Scope() {
  const t = useText()
  return (
    <details className="notice">
      <summary>{t.scope}</summary>
      {t.limits}
    </details>
  )
}
export function Num({ n, percent = false }: { n: number | null; percent?: boolean }) {
  const lang = useContext(LanguageContext),
    t = useText()
  return <code title={String(n)}>{n === null ? t.undefined : format(n, lang, percent)}</code>
}
export function Pager({
  offset,
  total,
  size,
  set,
  label,
}: {
  offset: number
  total: number
  size: number
  set: (n: number) => void
  label?: string
}) {
  const t = useText()
  if (total <= size) return null
  return (
    <div className="row pager">
      {label}
      <Button
        aria-label={t.previous + ' ' + (label ?? '')}
        disabled={!offset}
        onClick={() => set(Math.max(0, offset - size))}
      >
        {t.previous}
      </Button>
      <label>
        {t.page}{' '}
        <input
          key={offset}
          type="number"
          min={1}
          max={Math.ceil(total / size)}
          defaultValue={Math.floor(offset / size) + 1}
          onKeyDown={(e) => {
            if (e.key === 'Enter') e.currentTarget.blur()
          }}
          onBlur={(e) => {
            if (e.target.value && e.target.validity.valid) set((Number(e.target.value) - 1) * size)
            else e.target.value = String(Math.floor(offset / size) + 1)
          }}
        />
      </label>{' '}
      / {Math.ceil(total / size)}
      <Button
        aria-label={t.next + ' ' + (label ?? '')}
        disabled={offset + size >= total}
        onClick={() => set(offset + size)}
      >
        {t.next}
      </Button>
    </div>
  )
}
export function Table({
  headers,
  layout,
  children,
  label,
}: {
  layout?: 'numeric' | 'ranking'
  headers: string[]
  children: ReactNode
  label: string
}) {
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label={label}>
      <table className={layout}>
        <caption className="sr-only">{label}</caption>
        <thead>
          <tr>
            {headers.map((h, i) => (
              <th scope="col" key={i}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}
