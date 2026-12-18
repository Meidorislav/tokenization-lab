import { useState } from 'react'
import { useText } from '../i18n'
import { type S, useCompute } from '../api'
import type { Input } from '../model'
import { Num, Pager, Problem } from './common'
export function Coverage({
  result,
  data,
}: {
  result: Pick<S['SearchResult'], 'skipped' | 'coverage'>
  data: Pick<Input, 'source' | 'tokenization'>
}) {
  const t = useText(),
    [offset, set] = useState(0)
  const { source, tokenization } = data
  const response = useCompute('tokenize', {
    text:
      'query' in source
        ? source.query
        : {
            dataset_id: source.dataset_id,
            version: source.version,
            id: source.query_id,
            collection: 'queries',
          },
    tokenization,
  })
  const unknown = new Set(result.skipped.map((x) => x.value))
  const tokens = response.data?.tokens ?? []
  return (
    <div className="coverage">
      <div className="row">
        <b>
          {t.coverage} <Num n={result.coverage} percent />
        </b>
        {unknown.size > 0 && (
          <span className="unknown">
            {t.unknown} · {result.skipped.length}
          </span>
        )}
      </div>
      <details>
        <summary>{t.tokens}</summary>
        <div className="row">
          {tokens.slice(offset, offset + 40).map(({ value }, i) => (
            <code
              key={i}
              title={unknown.has(value) ? t.unknown : t.known}
              className={unknown.has(value) ? 'unknown' : 'known'}
            >
              {value}
            </code>
          ))}
        </div>
        <Pager offset={offset} total={tokens.length} size={40} set={set} />
      </details>
      <Problem error={response.error} />
    </div>
  )
}
