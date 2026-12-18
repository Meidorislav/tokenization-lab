import { useState } from 'react'
import { type S, useCompute, useDocuments } from '../api'
import { useText } from '../i18n'
import type { Input } from '../model'
import { Busy, Num, Pager, Problem, Table } from '../components/common'
import { Coverage } from '../components/Coverage'
import Formula from '../components/Formula'
export default function SearchPage({ data }: { data: Input }) {
  const t = useText(),
    { source, tokenization, weighting, similarity, stored } = data
  const [offset, setOffset] = useState(0)
  const [choice, set] = useState<string[]>()
  const comparing = choice !== undefined
  const body = { source, tokenization, weighting, similarity }
  const rank = useCompute('search', { ...body, explain: false })
  const result = rank.data?.result,
    hits = result?.hits ?? []
  const selected = choice ?? []
  const detail = useCompute(
    'search',
    { ...body, explain: true, explain_ids: selected },
    !!selected.length,
  )
  const docs = useDocuments(stored.ref)
  const doc = (id: string) => docs.data?.get(id)
  if (rank.error) return <Problem error={rank.error} retry={rank.refetch} />
  if (!result || (hits.length && docs.isPending)) return <Busy />
  return (
    <>
      <section className="panel stack">
        <div className="between">
          <h2 role="status">
            {t.results} · {hits.length}
          </h2>
          {!!hits.length && (
            <div className="row">
              {selected.length > 0 && <a href="#comparison">{t.showComparison}</a>}
              <button
                type="button"
                className="link"
                aria-expanded={comparing}
                onClick={() =>
                  set(
                    comparing ? undefined : hits.slice(offset, offset + 2).map((hit) => hit.document_id),
                  )
                }
              >
                {comparing ? t.cancel : hits.length === 1 ? t.showScore : t.compare}
              </button>
            </div>
          )}
        </div>
        {result.reason ? (
          <div className="notice">{t[result.reason]}</div>
        ) : (
          <>
            <Pager offset={offset} total={hits.length} set={setOffset} size={20} label={t.ranking} />
            <Table
              layout="ranking"
              label={t.ranking}
              headers={[t.rank, t.document, t.score, ...(rank.data?.judgments ? [t.relevance] : [])]}
            >
              {hits.slice(offset, offset + 20).map((h) => {
                const id = h.document_id,
                  j = rank.data?.judgments?.[id]
                return (
                  <tr key={id}>
                    <td>
                      {comparing && (
                        <input
                          aria-label={t.compare + ' ' + id}
                          type="checkbox"
                          checked={selected.includes(id)}
                          onChange={(e) =>
                            set(
                              e.target.checked
                                ? [...selected.slice(-1), id]
                                : selected.filter((d) => d !== id),
                            )
                          }
                        />
                      )}{' '}
                      {h.rank}
                    </td>
                    <td>
                      <details className="hit">
                        <summary title={t.readDoc}>
                          {doc(id)?.title || doc(id)?.text.slice(0, 90) || id}
                        </summary>
                        <p>{id}</p>
                        <div className="long">{doc(id)?.text}</div>
                      </details>
                    </td>
                    <td>
                      <Num n={h.score} /> {h.tied && <span className="tied">{t.tied}</span>}
                    </td>
                    {rank.data?.judgments && <td>{j === undefined ? t.unrated : j ? t.yes : t.no}</td>}
                  </tr>
                )
              })}
            </Table>
            {hits.some((h) => h.tied) && <p>{t.ties}</p>}
          </>
        )}
        <details className="explain" open={!!result.reason}>
          <summary>{t.why}</summary>
          <Coverage data={data} result={result} />
          <p>{t.coverHelp}</p>
          <p>
            {similarity === 'dot' ? t.dotHelp : t.cosHelp} {t.contribHelp}
          </p>
        </details>
        <Problem error={docs.error} retry={docs.refetch} />
        <Problem error={detail.error} retry={detail.refetch} />
      </section>
      {selected.length > 0 && detail.isPending && <Busy />}
      {comparing && (
        <div className="pair" id="comparison">
          {selected.map((id) => {
            const h = detail.data?.result.hits.find((h) => h.document_id === id)
            return h?.explanation ? (
              <Explanation
                key={id}
                hit={h}
                explanation={h.explanation}
                cosine={similarity === 'cosine'}
                text={doc(id)?.text}
              />
            ) : null
          })}
        </div>
      )}
    </>
  )
}
export function Explanation({
  hit: h,
  explanation: x,
  cosine,
  text,
}: {
  hit: S['Hit']
  explanation: S['Explanation']
  cosine: boolean
  text?: string
}) {
  const t = useText(),
    [offset, set] = useState(0)
  return (
    <section className="panel stack">
      <div className="between">
        <h2>
          #{h.rank} · {t.document} {h.document_id}
        </h2>
        <b>
          {t.score} <Num n={h.score} />
        </b>
      </div>
      <div className="long">{text}</div>
      <div className="stats">
        <code>q · d = {x.dot_product}</code>
        <code>‖q‖ = {x.query_norm}</code>
        <code>‖d‖ = {x.document_norm}</code>
      </div>
      <Formula
        tex={
          cosine
            ? String.raw`\frac{\sum_t q_t d_t}{\lVert q\rVert_2\lVert d\rVert_2}=\frac{${x.dot_product}}{${x.query_norm}\times ${x.document_norm}}\approx ${h.score}`
            : String.raw`\sum_t q_t d_t=${x.terms
                .slice(0, 6)
                .map((v) => v.query_weight + ' \\cdot ' + v.document_weight)
                .join('+')}${x.terms.length > 6 ? '+\\ldots' : ''}=${h.score}`
        }
      />
      <Table
        layout="numeric"
        label={t.details}
        headers={[t.token, 'qₜ', 'dₜ', t.product, t.contribution]}
      >
        {x.terms.slice(offset, offset + 30).map((v) => (
          <tr key={v.token}>
            <th scope="row">{v.token}</th>
            {[v.query_weight, v.document_weight, v.product, v.contribution].map((n, i) => (
              <td key={i}>
                <Num n={n} />
              </td>
            ))}
          </tr>
        ))}
      </Table>
      <Pager offset={offset} total={x.terms.length} size={30} set={set} />
      <details>
        <summary>{t.exact}</summary>
        <code>{h.score}</code>
      </details>
    </section>
  )
}
