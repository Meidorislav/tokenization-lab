import { useEffect, useRef, useState } from 'react'
import { useCompute, type S, type Settings } from '../api'
import { useText } from '../i18n'
import type { Input } from '../model'
import { Busy, Num, Pager, Problem, Table } from '../components/common'
import { Coverage } from '../components/Coverage'
import { Button } from '../components/ui/button'
import Formula from '../components/Formula'
export default function Matrix({
  data,
  change,
}: {
  data: Input
  change: (value: Settings['weighting']) => void
}) {
  const t = useText(),
    [weightOffset, setWeightOffset] = useState(0),
    [row, setRow] = useState(0),
    [col, setCol] = useState(0),
    [cell, select] = useState<S['Coordinate']>(),
    [term, setTerm] = useState('')
  const { source, tokenization, weighting } = data
  const body = {
    source,
    tokenization,
    weighting,
    row_offset: row,
    column_offset: col,
    row_limit: 20,
    column_limit: 20,
  }
  const page = useCompute('vectorize', body)
  const detail = useCompute(
    'vectorize',
    { ...body, cell, row_offset: 0, column_offset: 0, row_limit: 1, column_limit: 1 },
    !!cell && !!page.data,
  )
  const m = page.data,
    c = detail.data?.cell
  const calculation = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (cell && (c || detail.error)) calculation.current?.scrollIntoView({ block: 'nearest' })
  }, [cell, c, detail.error])
  const viewport = useRef<HTMLDivElement>(null)
  const [expanded, expand] = useState(false)
  const [jump, jumpTo] = useState(false)
  function showColumn(column: number) {
    setCol(Math.floor(column / 20) * 20)
    expand(true)
    jumpTo(true)
  }
  useEffect(() => {
    const scroll = viewport.current?.querySelector('.scroll')
    const active = scroll?.querySelector('button[aria-pressed=true]')
    if (scroll && active) {
      const bounds = scroll.getBoundingClientRect(),
        button = active.getBoundingClientRect()
      if (button.left < bounds.left + 110 || button.right > bounds.right)
        scroll.scrollLeft += button.left - bounds.left - 120
    }
    if (jump && m && viewport.current) {
      viewport.current.scrollIntoView({ block: 'nearest' })
      jumpTo(false)
    }
  }, [m, cell, expanded, jump])
  if (page.error) return <Problem error={page.error} retry={page.refetch} />
  if (!m) return <Busy />
  return (
    <section className="panel stack">
      <div className="between">
        <h2>{t.nonzero}</h2>
        <div className="seg" role="group" aria-label={t.weighting}>
          {(['bow', 'tfidf'] as const).map((k) => (
            <button key={k} aria-pressed={weighting === k} onClick={() => change(k)}>
              {t[k]}
            </button>
          ))}
        </div>
      </div>
      {m.query_weights.length ? (
        <>
          <p>{t.learnWeights}</p>
          <div className="row query-weights">
            {m.query_weights.slice(weightOffset, weightOffset + 20).map((w) => (
              <button
                key={w.column}
                aria-pressed={cell?.token === w.token && !cell.document_id}
                onClick={() => select({ token: w.token })}
              >
                {w.token} · <Num n={w.weight} />
              </button>
            ))}
          </div>
          <Pager
            offset={weightOffset}
            total={m.query_weights.length}
            size={20}
            set={setWeightOffset}
            label={t.nonzero}
          />
        </>
      ) : (
        <p>{m.coverage === null ? t.no_tokens : t.unknown_tokens}</p>
      )}
      {cell && (
        <div ref={calculation}>
          {detail.error ? (
            <Problem error={detail.error} />
          ) : !c ? (
            <Busy />
          ) : (
            <div className="stack calculation">
              <div className="between">
                <h2>
                  {t.cell} · {c.document_id ?? t.query} · <code>{c.token}</code>
                </h2>
                <span>
                  {t.coordinate} {c.column}{' '}
                  {(!expanded || c.column < col || c.column >= col + 20) && (
                    <Button onClick={() => showColumn(c.column)}>{t.showColumn}</Button>
                  )}
                </span>
              </div>
              {weighting !== 'bow' && (
                <div className="stats">
                  <code>count = {c.count}</code>
                  <code>N = {c.document_count}</code>
                  <code>df = {c.df}</code>
                  <code>idf = {c.idf}</code>
                  <code>w = {c.weight}</code>
                </div>
              )}
              <Formula
                tex={
                  weighting === 'bow'
                    ? 'w(t,x)=\\mathrm{count}(t,x)=' + c.count
                    : String.raw`w(t,x)=\mathrm{count}(t,x)\left(1+\ln\frac{1+N}{1+\mathrm{df}(t)}\right)=${c.count}\left(1+\ln\frac{1+${c.document_count}}{1+${c.df}}\right)\approx ${c.weight}`
                }
              />
              {weighting !== 'bow' && <p>{t.dfHelp}</p>}
            </div>
          )}
        </div>
      )}
      <details>
        <summary>{t.weightHelp}</summary>
        <p>{t.bowHelp}</p>
        <Coverage result={m} data={data} />
      </details>
      <details open={expanded} onToggle={(event) => expand(event.currentTarget.open)}>
        <summary>
          {t.openMatrix} · {m.total_rows} × {m.total_columns}
        </summary>
        {expanded && (
          <div className="stack">
            <div className="between">
              <p>{t.selectCell}</p>
              <form
                className="row"
                onSubmit={(e) => {
                  e.preventDefault()
                  if (term.trim()) select({ token: term.trim() })
                }}
              >
                <input
                  required
                  aria-label={t.lookup}
                  placeholder={t.lookup}
                  value={term}
                  onChange={(e) => setTerm(e.target.value)}
                />
                <Button>{t.find}</Button>
              </form>
            </div>
            <div className="between">
              <Pager label={t.rows} offset={row} total={m.total_rows} size={20} set={setRow} />
              <Pager label={t.columns} offset={col} total={m.total_columns} size={20} set={setCol} />
            </div>
            <div className="matrix" ref={viewport}>
              <Table label={t.matrix} headers={['ID', ...m.terms]}>
                {[m.query, ...m.values].map((values, i) => {
                  const id = i ? m.document_ids[i - 1] : undefined
                  return (
                    <tr key={i}>
                      <th scope="row">{id ?? t.query}</th>
                      {values.map((v, j) => (
                        <td key={j}>
                          <button
                            aria-label={(id ?? t.query) + ' · ' + m.terms[j] + ' · ' + v}
                            title={String(v)}
                            className={v ? 'positive' : ''}
                            aria-pressed={cell?.token === m.terms[j] && cell.document_id === id}
                            onClick={() => select({ document_id: id, token: m.terms[j] })}
                          >
                            <Num n={v} />
                          </button>
                        </td>
                      ))}
                    </tr>
                  )
                })}
              </Table>
            </div>
          </div>
        )}
      </details>
    </section>
  )
}
