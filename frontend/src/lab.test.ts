import { describe, expect, it, vi } from 'vitest'
import { spans } from './spans'
import { defaults, input, tokenizer } from './model'
import { dictionaries, format } from './i18n'
import { changes, pairQueries } from './compare'
import { pending, retryRead } from './api/runs'
import { Failure, request, type S } from './api'
describe('source spans', () => {
  it.each([
    ['🙂Git', 1, 4, 'Git'],
    ['Кари́бский', 3, 5, 'и́'],
    ['Е\u0308ж', 0, 3, 'Е\u0308ж'],
    ['ё й', 0, 1, 'ё'],
    ['ё й', 2, 3, 'й'],
    ['git_config', 0, 10, 'git_config'],
    ['Gitрепозиторий', 0, 14, 'Gitрепозиторий'],
  ] as const)('preserves %s at %i', (text, start, end, expected) => {
    const token = { value: 'x', start, end }
    const chunks = spans(Array.from(text), [token], token)
    expect(chunks.find((c) => c.state === 2)?.text).toBe(expected)
    expect(chunks.map((c) => c.text).join('')).toBe(text)
  })
  it('preserves overlapping repeated windows', () => {
    const tokens = [0, 1, 2].map((start) => ({ value: 'aaa', start, end: start + 3 }))
    expect(spans(Array.from('aaaaa'), tokens, tokens[1]).map((c) => [c.state, c.text])).toEqual([
      [1, 'a'],
      [2, 'aaa'],
      [1, 'a'],
    ])
  })
})
const selection = {
  ref: { dataset_id: 'miracl-ru', version: 'v1' },
  query: { id: 'q', text: 'query', judgments: [] },
}
it('pins computations to a dataset version and query', () => {
  const data = input(selection, defaults)
  expect(data.source).toEqual({ ...selection.ref, query_id: 'q' })
  expect(data.refText).toEqual({ ...selection.ref, collection: 'queries', id: 'q' })
})
it('tokenizes a selected document without changing the ranking query', () => {
  const doc = { id: 'd', text: 'document', title: '' }
  const data = input({ ...selection, doc }, { ...defaults, mode: 'characters' })
  expect(data.refText).toEqual({ ...selection.ref, collection: 'documents', id: 'd' })
  expect(data.text).toBe(doc.text)
  expect(data.source).toEqual({ ...selection.ref, query_id: 'q' })
  expect(tokenizer({ ...defaults, min_n: 3 })).not.toHaveProperty('min_n')
})
it('has matching complete dictionaries', () => {
  expect(Object.keys(dictionaries.en).sort()).toEqual(Object.keys(dictionaries.ru).sort())
  for (const labels of Object.values(dictionaries))
    expect(Object.values(labels).every((v) => v.trim())).toBe(true)
})
it('formats without modifying stored values', () => {
  expect(format(0.123456789, 'ru')).toBe('0,12346')
  expect(format(0.5, 'en', true)).toBe('50%')
})
it('keeps structured API errors', async () => {
  vi.stubGlobal('fetch', async () =>
    Response.json({ code: 'invalid_request', fields: ['body.text'] }, { status: 422 }),
  )
  try {
    await expect(request('/test')).rejects.toMatchObject({
      message: 'invalid_request',
      fields: ['body.text'],
    })
  } finally {
    vi.unstubAllGlobals()
  }
})
it('polls only non-terminal states', () => {
  expect((['queued', 'running', 'completed', 'failed'] as const).map(pending)).toEqual([
    true,
    true,
    false,
    false,
  ])
})
it('pairs by query and document IDs with missing ranks', () => {
  const a: S['Outcome'] = {
    query_id: 'q',
    text: 'query',
    judgments: { a: 1, b: 0 },
    token_count: 1,
    coverage: 1,
    rr: 1,
    recall_at_5: 1,
    ranks: [{ document_id: 'a', rank: 1, score: 1, tied: false, relevance: 1 }],
  }
  const b = { ...a, ranks: [{ ...a.ranks[0], document_id: 'b', relevance: 0 }] }
  expect(pairQueries([a], [{ ...b, query_id: 'other' }, b])[0].b).toBe(b)
  expect(changes(a, b).map((c) => [c.id, c.direction])).toEqual([
    ['a', 'down'],
    ['b', 'up'],
  ])
})
it('recognizes unknown and undefined coverage separately', async () => {
  const { createElement } = await import('react')
  const { renderToStaticMarkup } = await import('react-dom/server')
  const { Num } = await import('./components/common')
  expect(renderToStaticMarkup(createElement(Num, { n: null, percent: true }))).toContain(
    dictionaries.ru.undefined,
  )
  expect(renderToStaticMarkup(createElement(Num, { n: 0, percent: true }))).toContain('0')
})
it('limits polling retries to transient read failures', () => {
  expect(retryRead(0, new TypeError('fetch failed'))).toBe(true)
  expect(retryRead(1, new Failure('database_unavailable', [], 503))).toBe(true)
  expect(retryRead(2, new Failure('database_unavailable', [], 503))).toBe(false)
  expect(retryRead(0, new Failure('run_not_found', [], 404))).toBe(false)
})
