import { useState, lazy } from 'react'
import { useNavigate } from 'react-router'
import { type Run, type S, useGet } from '../api'
import { changes, pairQueries } from '../compare'
import { describe, type Editor } from '../model'
import { useText } from '../i18n'
import { Busy, Num, Pager, Problem, Table } from '../components/common'
import { Button } from '../components/ui/button'
const Live = lazy(() => import('./Live'))
function useOutcomes(run: Run, i: number) {
  return useGet<S['QueryItem'][]>('/experiments/' + run.id + '/queries?limit=100&configuration=' + i)
}
export default function Analysis({
  run,
  other,
  update,
}: {
  run: Run
  other?: Run
  update: Editor['update']
}) {
  const t = useText(),
    navigate = useNavigate()
  const [left, setLeft] = useState(0),
    [right, setRight] = useState(other ? 0 : Math.min(1, run.settings.length - 1))
  const [filter, setFilter] = useState('all'),
    [relevant, setRelevant] = useState(true),
    [offset, setOffset] = useState(0),
    [id, setId] = useState('')
  const [doc, setDoc] = useState('')
  const second = other ?? run
  const a = useOutcomes(run, left),
    b = useOutcomes(second, right)
  const pairs = pairQueries(a.data?.map((q) => q.result) ?? [], b.data?.map((q) => q.result) ?? []).map(
    (pair) => ({ ...pair, docs: changes(pair.a, pair.b) }),
  )
  const rows = pairs.filter(
    (p) =>
      filter === 'all' ||
      p.docs.some(
        (d) =>
          (!relevant || d.relevance) && d.direction && (filter === 'changed' || d.direction === filter),
      ),
  )
  const visible = rows.slice(offset, offset + 10)
  const selected = visible.find((p) => p.a.query_id === id) ?? visible[0]
  function reset() {
    setDoc('')
    setOffset(0)
    setId('')
  }
  function open(q: S['Outcome'], r: Run, i: number, path: string) {
    update({
      config: r.settings[i],
      stored: {
        ref: { dataset_id: r.dataset_id, version: r.version },
        query: {
          id: q.query_id,
          text: q.text,
          judgments: Object.entries(q.judgments).map(([document_id, relevance]) => ({
            document_id,
            relevance,
          })),
        },
      },
    })
    navigate('/' + path)
  }
  return (
    <section className="panel stack">
      <p>{t.analysisHint}</p>
      <div className="pair">
        {[run, second].map((r, i) => (
          <label key={i}>
            {i ? 'B' : 'A'} · {r.id.slice(0, 8)}
            <select
              className="w-full"
              value={i ? right : left}
              onChange={(e) => {
                ;(i ? setRight : setLeft)(+e.target.value)
                reset()
              }}
            >
              {r.settings.map((c, j) => (
                <option key={j} value={j}>
                  #{j + 1} {describe(c, t)}
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>
      <div className="row">
        <select
          aria-label={t.filter}
          value={filter}
          onChange={(e) => {
            setFilter(e.target.value)
            reset()
          }}
        >
          {(['all', 'changed', 'up', 'down'] as const).map((k) => (
            <option value={k} key={k}>
              {t[k]}
            </option>
          ))}
        </select>
        <label>
          <input
            type="checkbox"
            checked={relevant}
            onChange={(e) => {
              setRelevant(e.target.checked)
              reset()
            }}
          />{' '}
          {t.relevant}
        </label>{' '}
        · {rows.length}
      </div>
      <Problem error={a.error ?? b.error} />
      {a.isPending || b.isPending ? (
        <Busy />
      ) : !selected ? (
        <p>{t.empty}</p>
      ) : (
        <>
          <Table
            label={t.queries}
            headers={[
              t.query,
              'RR · A / B',
              'Recall@5 · A / B',
              t.coverage + ' · A / B',
              t.total + ' · A / B',
              t.analysis,
            ]}
          >
            {visible.map((p) => (
              <tr key={p.a.query_id}>
                <td>
                  <button
                    className="link"
                    aria-pressed={p === selected}
                    onClick={() => {
                      setDoc('')
                      setId(p.a.query_id)
                    }}
                  >
                    {p.a.query_id} · {p.a.text}
                  </button>
                </td>
                {(['rr', 'recall_at_5', 'coverage', 'token_count'] as const).map((k) => (
                  <td key={k}>
                    <Num n={p.a[k]} /> / {p.b ? <Num n={p.b[k]} /> : '—'}
                  </td>
                ))}
                <td>
                  {p.docs
                    .filter((d) => d.direction && (!relevant || d.relevance))
                    .map((d) => (
                      <div key={d.id}>
                        {d.id} {d.x?.rank ?? '—'} / {d.y?.rank ?? '—'}
                      </div>
                    ))}
                </td>
              </tr>
            ))}
          </Table>
          <Pager
            total={rows.length}
            size={10}
            offset={offset}
            set={(n) => {
              setDoc('')
              setOffset(n)
            }}
          />
          <h3>
            {selected.a.query_id} · {selected.a.text}
          </h3>
          <p>{t.inspectDoc}</p>
          <Table
            label={t.candidates}
            headers={[
              t.document,
              t.relevance,
              t.rank + ' A',
              t.rank + ' B',
              t.score + ' A',
              t.score + ' B',
              t.analysis,
            ]}
          >
            {selected.docs.map((d) => (
              <tr key={d.id}>
                <th scope="row">
                  <button className="link" aria-pressed={doc === d.id} onClick={() => setDoc(d.id)}>
                    {d.id}
                  </button>
                </th>
                <td>{d.relevance ? t.yes : t.no}</td>
                <td>{d.x?.rank ?? t.absent}</td>
                <td>{d.y?.rank ?? t.absent}</td>
                <td>
                  <Num n={d.x?.score ?? 0} />
                </td>
                <td>
                  <Num n={d.y?.score ?? 0} />
                </td>
                <td>{d.direction ? t[d.direction] : '—'}</td>
              </tr>
            ))}
          </Table>
          <p className="notice">{t.warning}</p>
          {doc && selected.b && (
            <div className="pair" key={doc}>
              <Live run={run} outcome={selected.a} index={left} id={doc} />
              <Live run={second} outcome={selected.b} index={right} id={doc} />
            </div>
          )}
          <div className="pair">
            {[selected.a, selected.b].map(
              (q, i) =>
                q && (
                  <div className="row" key={i}>
                    {i ? 'B' : 'A'}
                    {(['tokens', 'vectors', 'search'] as const).map((k) => (
                      <Button key={k} onClick={() => open(q, i ? second : run, i ? right : left, k)}>
                        {k === 'search' ? t.recompute : t[k]}
                      </Button>
                    ))}
                  </div>
                ),
            )}
          </div>
        </>
      )}
    </section>
  )
}
