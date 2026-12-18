import { Fragment, useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { guide, type Ref, type S, useDatasets, useDocuments, useGet, datasetPath } from '../api'
import { useText } from '../i18n'
import { tokenizer, type Editor } from '../model'
import { Controls } from '../components/Editor'
import Tokens from './Tokens'
import { Busy, Install, Num, Pager, Problem } from '../components/common'
import { Button } from '../components/ui/button'
export default function Datasets({ lab, update }: Editor) {
  const [params, setParams] = useSearchParams()
  const mode = params.get('mode')
  const collection = mode === 'documents' ? 'documents' : 'queries'
  const t = useText(),
    list = useDatasets(),
    version = lab.stored?.ref.version ?? lab.dataset?.version
  const d = list.data?.find((x) => x.version === version) ?? list.data?.[0]
  if (list.error) return <Problem error={list.error} retry={list.refetch} />
  if (list.isPending) return <Busy />
  if (!d) return <Install />
  return (
    <>
      <section className="panel stack">
        <div className="between">
          <h2>MIRACL RU Demo</h2>
          {(list.data?.length ?? 0) > 1 && (
            <select
              aria-label={t.version}
              value={d.version ?? ''}
              onChange={(e) => {
                const next = list.data?.find((x) => x.version === e.target.value)
                if (next?.version)
                  update({
                    dataset: { dataset_id: next.dataset_id, version: next.version },
                    stored: undefined,
                  })
              }}
            >
              {list.data?.map((x) => (
                <option key={x.version} value={x.version ?? ''}>
                  {x.dataset_id} · {x.version?.slice(0, 12)}
                </option>
              ))}
            </select>
          )}
        </div>
        <details>
          <summary>{t.datasetDetails}</summary>
          <div className="stats">
            {t.documents} <Num n={d.documents} />
            {t.queries} <Num n={d.queries} />
            {t.judgments} <Num n={d.judgments} />
          </div>
          <p>
            <a href={guide} target="_blank" rel="noreferrer">
              {t.guide}
            </a>
          </p>
          <a href={d.source}>{d.source}</a>
          <p>
            {t.version} <code>{d.version}</code>
          </p>
          {Object.entries(d.revisions ?? {}).map(([url, v]) => (
            <p key={url}>
              <a href={url}>{url}</a> · <code>{v}</code>
            </p>
          ))}
        </details>
      </section>
      {d.available && d.version ? (
        <Fragment key={d.version}>
          <div className="seg dataset-modes">
            {(['queries', 'documents', 'custom'] as const).map((k) => (
              <button
                key={k}
                aria-pressed={k === (mode ?? 'queries')}
                onClick={() => setParams(k === 'queries' ? {} : { mode: k })}
              >
                {k === 'custom' ? t.customQuery : t[k]}
              </button>
            ))}
          </div>
          {mode === 'custom' ? (
            <QueryPreview
              lab={lab}
              update={update}
              dataset={{ dataset_id: d.dataset_id, version: d.version }}
            />
          ) : (
            <Browse
              key={collection}
              collection={collection}
              dataset={{ dataset_id: d.dataset_id, version: d.version }}
              update={update}
            />
          )}
        </Fragment>
      ) : (
        <Install />
      )}
    </>
  )
}

function QueryPreview({ lab, update, dataset }: Editor & { dataset: Ref }) {
  const navigate = useNavigate()
  const { config, stored } = lab
  const t = useText()
  const [text, setText] = useState(
    stored?.ref.version === dataset.version && stored.query.id === undefined ? stored.query.text : '',
  )
  const [settled, setSettled] = useState('')

  const valid = !!text.trim() && Array.from(text).length <= 10000
  useEffect(() => {
    if (!valid) return
    const timer = setTimeout(() => setSettled(text), 300)
    return () => clearTimeout(timer)
  }, [text, valid])
  return (
    <>
      <section className="panel stack">
        <label htmlFor="custom-query" className="font-semibold">
          {t.customQuery}
        </label>
        <input
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.nativeEvent.isComposing && valid) navigate('/search')
          }}
          id="custom-query"
          type="search"
          autoComplete="off"
          placeholder={t.queryHint}
          value={text}
          onChange={(event) => {
            const value = event.target.value
            setText(value)
            if (value.trim() && Array.from(value).length <= 10000)
              update({ stored: { ref: dataset, query: { text: value } } })
            else if (stored?.query.id === undefined) update({ stored: undefined })
          }}
        />
        {text.trim() && <Controls value={config} change={(config) => update({ config })} level={0} />}
        {valid && (
          <div className="row">
            <Button onClick={() => navigate('/vectors')}>{t.showWeights}</Button>
            <Button variant="default" onClick={() => navigate('/search')}>
              {t.findDocs}
            </Button>
          </div>
        )}
      </section>
      {text.trim() &&
        (!valid ? (
          <p role="alert" className="notice error">
            {t.invalid_request}
          </p>
        ) : settled === text ? (
          <Tokens data={{ text, tokenization: tokenizer(config) }} />
        ) : (
          <Busy />
        ))}
    </>
  )
}

function Browse({
  dataset,
  update,
  collection,
}: {
  collection: 'queries' | 'documents'
  dataset: Ref
  update: Editor['update']
}) {
  const t = useText(),
    navigate = useNavigate()
  const [offset, set] = useState(0),
    [id, select] = useState('')
  const page = useGet<S['DatasetPage']>(datasetPath(dataset, collection, offset, 10))
  const item = page.data?.items.find((i) => i.id === id) ?? page.data?.items[0]
  const query = item && 'judgments' in item ? item : undefined
  const docs = useDocuments(query ? dataset : undefined)
  const queries = useGet<S['DatasetPage']>(datasetPath(dataset, 'queries'), collection === 'documents')
  function open(path: string, doc?: S['Document']) {
    const q =
      query ??
      queries.data?.items.find(
        (candidate) =>
          'judgments' in candidate && candidate.judgments.some((j) => j.document_id === doc?.id),
      )
    if (q && 'judgments' in q) {
      update({ stored: { ref: dataset, query: q, doc } })
      navigate('/' + path)
    }
  }
  return (
    <section className="panel stack">
      <div className="row">
        <Pager offset={offset} set={set} total={page.data?.total ?? 0} size={10} />
      </div>
      <Problem error={page.error ?? docs.error ?? queries.error} />
      {page.isPending && <Busy />}
      {item && (
        <div className="browse">
          <div className="choices">
            {page.data?.items.map((i) => (
              <button key={i.id} aria-pressed={i === item} onClick={() => select(i.id)}>
                <code>{i.id}</code> {('title' in i && i.title) || i.text.slice(0, 100)}
              </button>
            ))}
          </div>
          <div className="stack">
            <h2>
              {t[query ? 'query' : 'document']} · {item.id} {'title' in item && item.title}
            </h2>
            <div className="long">{item.text}</div>
            {query ? (
              <>
                <div className="row">
                  {(['tokens', 'vectors', 'search'] as const).map((k) => (
                    <Button key={k} onClick={() => open(k)}>
                      {t[k]}
                    </Button>
                  ))}
                </div>
                <h3>
                  {t.candidates} · {query.judgments.length}
                </h3>
                {docs.isPending && <Busy />}
                {query.judgments.map((j) => {
                  const d = docs.data?.get(j.document_id)
                  return (
                    <details key={j.document_id}>
                      <summary>
                        {d?.title || j.document_id} · {j.relevance ? t.yes : t.no}
                      </summary>
                      <p>{d?.text}</p>
                      <p>{j.document_id}</p>
                      <Button disabled={!d} onClick={() => open('tokens', d)}>
                        {t.tokens}
                      </Button>
                    </details>
                  )
                })}
              </>
            ) : (
              <Button disabled={!queries.data} onClick={() => 'title' in item && open('tokens', item)}>
                {t.tokens}
              </Button>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
