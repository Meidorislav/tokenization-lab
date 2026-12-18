import { useEffect, useMemo, useRef, useState, lazy } from 'react'
import { useCompute, type S } from '../api'
import { type Input } from '../model'
import { useText } from '../i18n'
import { Busy, Num, Pager, Problem, Table } from '../components/common'
import { Button } from '../components/ui/button'
import { spans } from '../spans'
const Chart = lazy(() => import('../components/Chart'))
type TokenInput = Pick<Input, 'text' | 'tokenization'> & { refText?: Input['refText'] }
export default function Tokens({ data }: { data: TokenInput }) {
  const { text, refText, tokenization } = data
  const query = useCompute('tokenize', { text: refText ?? text, tokenization })
  if (query.error) return <Problem error={query.error} retry={query.refetch} />
  return query.data ? (
    <View
      key={JSON.stringify([text, tokenization])}
      result={query.data}
      original={text}
      sliding={tokenization.mode === 'ngrams'}
    />
  ) : (
    <Busy />
  )
}
function View({
  result,
  original,
  sliding,
}: {
  result: S['TokenResponse']
  original: string
  sliding: boolean
}) {
  const t = useText(),
    { tokens, statistics: s } = result
  const [index, select] = useState(0),
    [filter, setFilter] = useState(''),
    [page, setPage] = useState(0)
  const current = tokens[index] ?? tokens[0]
  const points = useMemo(() => Array.from(original), [original])
  const source = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const box = source.current,
      mark = box?.querySelector('mark')
    if (box && mark) box.scrollTop = mark.offsetTop - box.clientHeight / 2
  }, [current])
  const sorted = useMemo(() => Object.entries(s.frequencies).sort((a, b) => b[1] - a[1]), [s])
  const filtered = sorted.filter(([key]) => key.includes(filter))
  const rows = filtered.slice(page, page + 10)
  const offset = Math.floor(index / 48) * 48
  const pick = (i: number) => select(tokens.findIndex((x) => x.value === rows[i][0]))
  if (!current) return <p className="notice">{t.no_tokens}</p>
  return (
    <>
      <section className="panel tokens">
        <div className="between">
          <h2>{t.result}</h2>
          <div className="stats">
            {[
              [t.total, s.total],
              [t.unique, s.unique],
              [t.mean, s.mean_length],
            ].map(([label, n]) => (
              <span key={label}>
                {label} <Num n={Number(n)} />
              </span>
            ))}
          </div>
        </div>
        <div className="chips">
          {tokens.slice(offset, offset + 48).map((token, i) => (
            <button
              key={i}
              className="chip"
              data-match={token.value === current.value}
              aria-pressed={i + offset === index}
              onClick={() => select(offset + i)}
            >
              <code>{token.value}</code>
              <small>
                [{token.start}, {token.end})
              </small>
            </button>
          ))}
        </div>
        <Pager offset={offset} total={tokens.length} size={48} set={select} />
        <div className="inspect">
          <div className="between">
            {tokens.length > 1 && (
              <div className="row">
                <Button aria-label={t.previous} disabled={index === 0} onClick={() => select(index - 1)}>
                  {t.previous}
                </Button>
                <label>
                  {sliding ? t.window : t.token}{' '}
                  <input
                    aria-label={t.position}
                    key={index}
                    type="number"
                    min={1}
                    max={tokens.length}
                    defaultValue={index + 1}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') e.currentTarget.blur()
                    }}
                    onBlur={(e) => {
                      if (e.target.value && e.target.validity.valid) select(+e.target.value - 1)
                      else e.target.value = String(index + 1)
                    }}
                  />{' '}
                  / {tokens.length}
                </label>
                <Button
                  aria-label={t.next}
                  disabled={index === tokens.length - 1}
                  onClick={() => select(index + 1)}
                >
                  {t.next}
                </Button>
              </div>
            )}
            <div className="stats">
              <span>
                {t.position}{' '}
                <code>
                  [{current.start}, {current.end})
                </code>
              </span>
              <span>
                {t.length} <code>{Array.from(current.value).length}</code>
              </span>
              <span>
                {t.occurrences} <code>{s.frequencies[current.value]}</code>
              </span>
            </div>
          </div>
          {sliding && (
            <div className="strip">
              {points.slice(Math.max(0, current.start - 8), current.end + 8).map((p, i) => {
                const at = i + Math.max(0, current.start - 8)
                return (
                  <span key={i} className={at >= current.start && at < current.end ? 'inside' : ''}>
                    <code>{p}</code>
                    <small>{at}</small>
                  </span>
                )
              })}
            </div>
          )}
          <div className="source" ref={source}>
            {spans(points, tokens, current).map((c) =>
              c.state === 2 ? (
                <mark key={c.start}>{c.text}</mark>
              ) : c.state ? (
                <u key={c.start}>{c.text}</u>
              ) : (
                c.text
              ),
            )}
          </div>
        </div>
        <details>
          <summary>{t.offsets}</summary>
          {t.rules}
          {sliding && <p>{t.slide}</p>}
        </details>
      </section>
      <section className="panel">
        <div className="between">
          <h2>{t.histogram}</h2>
          <label className="filter">
            <input
              aria-label={t.find}
              placeholder={t.find}
              value={filter}
              onChange={(e) => {
                setFilter(e.target.value)
                setPage(0)
              }}
            />
          </label>
        </div>
        {rows.length ? (
          <>
            <div className="frequency">
              <Chart
                rows={rows}
                name={t.frequency}
                pick={pick}
                active={rows.findIndex(([word]) => word === current.value)}
              />
              <Table layout="numeric" headers={[t.token, t.frequency]} label={t.histogram}>
                {rows.map(([word, count], i) => (
                  <tr key={word}>
                    <td>
                      <button
                        className="link"
                        aria-pressed={word === current.value}
                        onClick={() => pick(i)}
                      >
                        {word}
                      </button>
                    </td>
                    <td>{count}</td>
                  </tr>
                ))}
              </Table>
            </div>
            <Pager offset={page} total={filtered.length} size={10} set={setPage} />
          </>
        ) : (
          <p>{t.empty}</p>
        )}
      </section>
    </>
  )
}
