import { useContext, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { base, request, type Run, type S, useDatasets } from '../api'
import { pending, retryRead, useRun, useSubmit } from '../api/runs'
import { LanguageContext, useText } from '../i18n'
import { describe, type Editor } from '../model'
import { Busy, Num, Problem, Scope, Table } from '../components/common'
import { Button } from '../components/ui/button'
import Chart from '../components/Chart'
import Analysis from './Analysis'
export default function Runs({ update }: Editor) {
  const { id } = useParams(),
    [params] = useSearchParams()
  return id ? (
    <Detail key={id} id={id} compare={params.get('compare') ?? ''} update={update} />
  ) : (
    <History />
  )
}
function History() {
  const t = useText(),
    language = useContext(LanguageContext),
    datasets = useDatasets()
  const [status, setStatus] = useState(''),
    [version, setVersion] = useState(''),
    [page, set] = useState(0),
    [choice, choose] = useState('')
  const url =
    '/experiments?limit=11&offset=' +
    page * 10 +
    (status ? '&status=' + status : '') +
    (version ? '&version=' + version : '')
  const list = useQuery({
    queryKey: ['history', url],
    queryFn: ({ signal }) => request<Run[]>(base + url, signal),
    retry: retryRead,
    refetchInterval: (q) =>
      !q.state.error && q.state.data?.some((r) => pending(r.status)) ? 2000 : false,
  })
  return (
    <section className="panel stack">
      <div className="row">
        <label>
          {t.status}{' '}
          <select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value)
              set(0)
            }}
          >
            <option value="">{t.all}</option>
            {(['queued', 'running', 'completed', 'failed'] as const).map((k) => (
              <option key={k} value={k}>
                {t[k]}
              </option>
            ))}
          </select>
        </label>
        {(datasets.data?.filter((d) => d.version).length ?? 0) > 1 && (
          <label>
            {t.version}{' '}
            <select
              value={version}
              onChange={(e) => {
                setVersion(e.target.value)
                set(0)
              }}
            >
              <option value="">{t.all}</option>
              {datasets.data?.map(
                (d) =>
                  d.version && (
                    <option key={d.version} value={d.version}>
                      {d.dataset_id} · {d.version.slice(0, 8)}
                    </option>
                  ),
              )}
            </select>
          </label>
        )}{' '}
        <Button asChild variant="default" className="ml-auto">
          <Link to="/experiments">{t.newRun}</Link>
        </Button>
      </div>
      <Problem error={list.error} retry={list.refetch} />
      {list.isPending ? (
        <Busy />
      ) : !list.data?.length ? (
        <p>{t.noRuns}</p>
      ) : (
        <Table label={t.history} headers={[t.run, t.created, t.status, t.settings, t.compare]}>
          {list.data.slice(0, 10).map((r) => (
            <tr key={r.id}>
              <th scope="row">
                <Link to={'/history/' + r.id}>{r.id.slice(0, 8)}</Link>
              </th>
              <td>{new Date(r.created_at).toLocaleString(language)}</td>
              <td>
                {t[r.status]} · {r.progress}/{r.settings.length}
              </td>

              <td>
                <details>
                  <summary>
                    {t.settings} · {r.settings.length}
                  </summary>
                  <p>
                    {r.dataset_id} · {r.version.slice(0, 8)} · {t.algorithm} {r.algorithm_version}
                  </p>
                  {r.settings.map((c, i) => (
                    <p key={i}>{describe(c, t)}</p>
                  ))}
                </details>
              </td>
              <td>
                {r.status === 'completed' &&
                  (choice && choice !== r.id ? (
                    <Button asChild>
                      <Link to={'/history/' + choice + '?compare=' + r.id}>{t.compare}</Link>
                    </Button>
                  ) : (
                    <Button onClick={() => choose(choice ? '' : r.id)}>
                      {choice ? t.cancel : t.selectRun}
                    </Button>
                  ))}
              </td>
            </tr>
          ))}
        </Table>
      )}
      {(page > 0 || (list.data?.length ?? 0) > 10) && (
        <div className="row">
          <Button disabled={!page} onClick={() => set(page - 1)}>
            {t.previous}
          </Button>
          {page + 1}
          <Button disabled={(list.data?.length ?? 0) < 11} onClick={() => set(page + 1)}>
            {t.next}
          </Button>
        </div>
      )}
    </section>
  )
}
function Detail({ id, compare, update }: { id: string; compare: string; update: Editor['update'] }) {
  const t = useText(),
    [inspect, setInspect] = useState(false),
    a = useRun(id),
    b = useRun(compare),
    run = a.data,
    other = b.data
  if (a.error || b.error)
    return (
      <Problem
        error={a.error ?? b.error}
        retry={() => {
          if (a.error) a.refetch()
          if (b.error) b.refetch()
        }}
      />
    )
  if (!run || (compare && !other)) return <Busy />
  const different = other
    ? (
        [
          'dataset_id',
          'version',
          'algorithm_version',
          'code_revision',
          'environment',
          'settings',
        ] as const
      ).filter((k) => JSON.stringify(run[k]) !== JSON.stringify(other[k]))
    : []
  return (
    <>
      {other && <h2>{t.compareRuns}</h2>}
      {different.length > 0 && (
        <div className="notice error">
          {t.incompatible} {t.change} ·{' '}
          {different
            .map(
              (k) =>
                ({
                  dataset_id: t.datasets,
                  version: t.version,
                  algorithm_version: t.algorithm,
                  code_revision: t.revision,
                  environment: t.environment,
                  settings: t.settings,
                })[k],
            )
            .join(', ')}
        </div>
      )}
      <Scope />
      <div className={other ? 'pair' : 'stack'}>
        {[run, other].map((r, i) => r && <Summary key={i} run={r} />)}
      </div>
      {run.status === 'completed' &&
        (!other || other.status === 'completed') &&
        (!other || (other.version === run.version && other.dataset_id === run.dataset_id)) && (
          <details className="analysis" onToggle={(e) => setInspect(e.currentTarget.open)}>
            <summary>{t.analysis}</summary>
            {inspect && <Analysis key={other?.id ?? run.id} run={run} other={other} update={update} />}
          </details>
        )}
    </>
  )
}
function Summary({ run: r }: { run: Run }) {
  const t = useText(),
    [timing, setTiming] = useState(false),
    lang = useContext(LanguageContext),
    submit = useSubmit(),
    datasets = useDatasets()
  const available = datasets.data?.some(
    (d) => d.dataset_id === r.dataset_id && d.version === r.version && d.available,
  )
  const url = base + '/experiments/' + r.id + '/export'
  return (
    <div className="stack">
      <section className="panel stack">
        <div className="between">
          <h2>
            {t.run} · {r.id.slice(0, 8)}
          </h2>
          <b>
            {t[r.status]} · {r.progress}/{r.settings.length}
          </b>
        </div>
        {pending(r.status) && (
          <progress
            className="w-full"
            aria-label={t.progress}
            max={r.settings.length}
            value={r.progress}
          />
        )}
        {r.error && (
          <p role="alert">
            {r.error === 'worker_interrupted'
              ? t.worker_interrupted
              : r.error === 'dataset_unavailable'
                ? t.dataset_unavailable
                : t.failed + ' · ' + r.error}
          </p>
        )}
        <p>
          {new Date(r.created_at).toLocaleString(lang)} · {r.dataset_id} · {t.algorithm}{' '}
          {r.algorithm_version}
        </p>
        {r.parent_id && (
          <Link to={'/history/' + r.parent_id}>
            {t.parent} · {r.parent_id}
          </Link>
        )}
        <details>
          <summary>
            {t.environment} · {t.version} {r.version.slice(0, 12)}
          </summary>
          <p>
            {t.version} · {r.version}
          </p>
          <p>
            {t.revision} · {r.code_revision}
          </p>
          <pre>{JSON.stringify(r.environment, null, 2)}</pre>
        </details>
        <details>
          <summary>{t.settings}</summary>
          {r.settings.map((c, i) => (
            <p key={i}>
              #{i + 1} {describe(c, t)}
            </p>
          ))}
        </details>
        <div className="row">
          <Button
            disabled={!available || submit.isPending || pending(r.status)}
            onClick={() => submit.mutate({ rerun_of: r.id })}
          >
            {t.rerun}
          </Button>
          {r.status === 'completed' && (
            <>
              {t.export}
              <a download={r.id + '.json'} href={url}>
                JSON
              </a>
              <a href={url + '?format=csv&table=metrics'}>CSV · {t.metrics}</a>
              <a href={url + '?format=csv&table=queries'}>CSV · {t.queries}</a>
            </>
          )}
        </div>
        {available === false && <p>{t.dataset_version_unavailable}</p>}
        <Problem error={submit.error ?? datasets.error} />
      </section>
      {r.status === 'completed' && (
        <>
          <Metrics
            run={r}
            keys={[
              'mrr',
              'recall_at_5',
              'mean_coverage',
              'sample_size',
              'missing_coverage',
              'no_vector_fraction',
              'mean_query_tokens',
              'vocabulary_size',
            ]}
          />
          <details className="timings" onToggle={(e) => setTiming(e.currentTarget.open)}>
            <summary>{t.timings}</summary>
            {timing && <Metrics run={r} keys={['indexing_ms', 'median_search_ms']} timing />}
          </details>
        </>
      )}
    </div>
  )
}
type Metric = keyof S['Metrics']
function Metrics({ run, keys, timing = false }: { run: Run; keys: Metric[]; timing?: boolean }) {
  const t = useText(),
    [key, set] = useState(keys[0])
  const [active, highlight] = useState<number>()
  const title = timing ? t.performance : t.quality
  return (
    <section className="panel stack">
      <div className="between">
        <h2>{title}</h2>
        <select aria-label={title} value={key} onChange={(e) => set(e.target.value as Metric)}>
          {keys.map((k) => (
            <option key={k} value={k}>
              {t[k]}
            </option>
          ))}
        </select>
      </div>
      <Chart
        rows={run.metrics.map((m, i) => ['#' + (i + 1), m[key]])}
        name={t[key]}
        active={active}
        pick={highlight}
        compact={timing}
      />
      <Table
        layout="numeric"
        label={title}
        headers={[t.configuration, ...keys.map((k) => t[k]), ...(timing ? [] : [t.without])]}
      >
        {run.metrics.map((m, i) => (
          <tr key={i} data-active={active === i}>
            <th scope="row" title={describe(run.settings[i], t)}>
              <button className="metric-pick" aria-pressed={i === active} onClick={() => highlight(i)}>
                #{i + 1} · {t[run.settings[i].mode]} {run.settings[i].min_n}
                {run.settings[i].max_n && run.settings[i].max_n !== run.settings[i].min_n
                  ? '–' + run.settings[i].max_n
                  : ''}
              </button>
            </th>
            {keys.map((k) => (
              <td key={k}>
                <Num n={m[k]} />
              </td>
            ))}
            {!timing && <td>{(m.no_vector_fraction * m.sample_size).toFixed(0)}</td>}
          </tr>
        ))}
      </Table>
      <details>
        <summary>{t.metrics}</summary>
        <p>{timing ? t.timing : t.methodHelp}</p>
      </details>
    </section>
  )
}
