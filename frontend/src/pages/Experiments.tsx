import { useState } from 'react'
import { useDatasets, type Settings } from '../api'
import { useSubmit } from '../api/runs'
import { useText } from '../i18n'
import { defaults, tokenizer, describe } from '../model'
import { Busy, Install, Problem, Scope } from '../components/common'
import { Controls } from '../components/Editor'
import { Button } from '../components/ui/button'
const standard: Settings = { ...defaults, weighting: 'tfidf' }
const baseline: Settings[] = [
  standard,
  { ...standard, mode: 'characters' },
  ...[2, 3, 4, 5, 3].map((n, i): Settings => ({
    ...standard,
    mode: 'ngrams',
    min_n: n,
    max_n: i === 4 ? 6 : null,
  })),
]
export default function Experiments() {
  const t = useText(),
    list = useDatasets(),
    submit = useSubmit()
  const [version, setVersion] = useState(''),
    [custom, set] = useState(false),
    [configs, edit] = useState(baseline.slice(0, 2))
  const d = list.data?.find((x) => x.version === version) ?? list.data?.find((x) => x.available)
  const items = custom ? configs : baseline
  if (list.error) return <Problem error={list.error} retry={list.refetch} />
  if (list.isPending) return <Busy />
  if (!d?.available || !d.version) return <Install />
  const names = items.map((c) => describe(c, t))
  const duplicate = custom && new Set(names).size !== names.length
  const ref = { dataset_id: d.dataset_id, version: d.version }
  return (
    <section className="panel stack">
      <div className="seg">
        <button aria-pressed={!custom} onClick={() => set(false)}>
          {t.baseline}
        </button>
        <button aria-pressed={custom} onClick={() => set(true)}>
          {t.custom}
        </button>
      </div>
      <p>
        {custom ? t.customHelp : t.batchHelp} {t.batchSize} · {d.queries}
      </p>
      {(list.data?.length ?? 0) > 1 && (
        <label>
          {t.version}{' '}
          <select aria-label={t.version} value={d.version} onChange={(e) => setVersion(e.target.value)}>
            {list.data?.map((x) => (
              <option key={x.version} disabled={!x.available} value={x.version ?? ''}>
                {x.dataset_id} · {x.version?.slice(0, 12)}
              </option>
            ))}
          </select>
        </label>
      )}
      {!custom ? (
        <details className="batch-details">
          <summary>{t.batchDetails}</summary>
          <p>
            {t.tfidf} · {t.cosine} · {t.lowerOn}
          </p>
          <ol>
            {items.map((c, i) => (
              <li key={i}>
                {t[c.mode]}{' '}
                {c.min_n && (
                  <code>
                    n = {c.min_n}
                    {c.max_n && c.min_n !== c.max_n ? '–' + c.max_n : ''}
                  </code>
                )}
              </li>
            ))}
          </ol>
          <Scope />
        </details>
      ) : (
        <div className="custom">
          {items.map((c, i) => (
            <div className="config" key={i}>
              <code>#{i + 1}</code>
              <Controls value={c} change={(v) => edit(items.map((item, j) => (j === i ? v : item)))} />
              <Button
                aria-label={t.remove}
                disabled={items.length === 1}
                onClick={() => edit(items.filter((_, j) => j !== i))}
              >
                {t.remove}
              </Button>
            </div>
          ))}
          <button
            className="link"
            disabled={items.length >= 32}
            onClick={() =>
              edit([...items, baseline.find((x) => !names.includes(describe(x, t))) ?? standard])
            }
          >
            {t.addConfig}
          </button>
        </div>
      )}
      {duplicate && <p role="alert">{t.duplicateConfig}</p>}
      <Problem error={submit.error} />
      <div className="row">
        <Button
          variant="default"
          disabled={submit.isPending}
          onClick={() =>
            submit.mutate(
              custom
                ? {
                    ...ref,
                    configurations: items.map((c) => ({
                      ...c,
                      min_n: null,
                      max_n: null,
                      ...tokenizer(c),
                    })),
                  }
                : ref,
            )
          }
        >
          {submit.isPending ? t.loading : t.start}
        </Button>
      </div>
    </section>
  )
}
