import { useCompute, useDocuments, type Run, type S } from '../api'
import { useText } from '../i18n'
import { tokenizer } from '../model'
import { Busy, Problem } from '../components/common'
import { Coverage } from '../components/Coverage'
import { Explanation } from './Search'
export default function Live({
  run,
  index,
  outcome,
  id,
}: {
  run: Run
  index: number
  outcome: S['Outcome']
  id: string
}) {
  const t = useText()
  const config = run.settings[index],
    ref = { dataset_id: run.dataset_id, version: run.version }
  const source = { ...ref, query_id: outcome.query_id }
  const body = {
    source,
    tokenization: tokenizer(config),
    weighting: config.weighting,
    similarity: config.similarity,
  }
  const request = useCompute('search', { ...body, explain: true, explain_ids: [id] })
  const docs = useDocuments(ref)
  const result = request.data?.result
  if (request.error) return <Problem error={request.error} retry={request.refetch} />
  if (!result) return <Busy />
  const hit = result.hits.find((h) => h.document_id === id),
    saved = outcome.ranks.find((h) => h.document_id === id)
  return (
    <div className="live stack">
      <h3>
        {t.live} · #{index + 1} · {id}
      </h3>
      <Coverage result={result} data={body} />
      {(saved?.score !== hit?.score || saved?.rank !== hit?.rank) && (
        <p className="notice error">{t.different}</p>
      )}
      <Problem error={docs.error} />
      {hit?.explanation ? (
        <Explanation
          hit={hit}
          explanation={hit.explanation}
          cosine={config.similarity === 'cosine'}
          text={docs.data?.get(id)?.text}
        />
      ) : (
        <p>
          {t.absent} · {result.reason ? t[result.reason] : t.no_matches}
        </p>
      )}
    </div>
  )
}
