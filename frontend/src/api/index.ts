import { useQuery } from '@tanstack/react-query'
import type { components } from './schema'
export type S = components['schemas']
export type Settings = S['Settings']
export type Ref = Pick<S['StoredQuery'], 'dataset_id' | 'version'>
export type Run = S['RunInfo']
export const base = '/api/v1'
export const guide =
  'https://github.com/Meidorislav/tokenization-lab/blob/main/README.md#miracl-ru-source-files'
export class Failure extends Error {
  constructor(
    code: string,
    readonly fields: string[] = [],
    readonly status?: number,
  ) {
    super(code)
  }
}
export async function request<T>(path: string, signal?: AbortSignal, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    signal,
    ...(body === undefined
      ? {}
      : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  })
  if (!res.ok) {
    const detail: S['Error'] | null = await res.json().catch(() => null)
    throw new Failure(detail?.code ?? 'network', detail?.fields, res.status)
  }
  return res.json()
}
export function useGet<T>(path: string, enabled = true, staleTime = Infinity) {
  return useQuery({
    queryKey: [path],
    queryFn: ({ signal }) => request<T>(base + path, signal),
    enabled,
    staleTime,
  })
}
type Actions = {
  tokenize: [S['TokenRequest'], S['TokenResponse']]
  search: [
    Omit<S['SearchRequest'], 'source'> & { source: S['StoredQuery'] | S['DatasetQuery'] },
    S['SearchResponse'],
  ]
  vectorize: [
    Omit<S['MatrixRequest'], 'source'> & { source: S['StoredQuery'] | S['DatasetQuery'] },
    S['MatrixPage'],
  ]
}
export function useCompute<K extends keyof Actions>(action: K, body: Actions[K][0], enabled = true) {
  return useQuery({
    queryKey: [action, body],
    queryFn: ({ signal }) => request<Actions[K][1]>(base + '/' + action, signal, body),
    enabled,
    staleTime: Infinity,
    gcTime: 120000,
  })
}
export function useDatasets() {
  return useGet<S['DatasetInfo'][]>('/datasets', true, 15000)
}
export function datasetPath(ref: Ref, collection: 'documents' | 'queries', offset = 0, limit = 100) {
  return (
    '/datasets/' +
    encodeURIComponent(ref.dataset_id) +
    '?' +
    new URLSearchParams({
      version: ref.version,
      collection,
      offset: String(offset),
      limit: String(limit),
    })
  )
}
// The API only supports positional pages. Read each immutable document page once,
// on demand, to resolve arbitrary candidate IDs without refetching for every query.
export function useDocuments(ref?: Ref) {
  return useQuery({
    queryKey: ['documents', ref],
    enabled: !!ref,
    staleTime: Infinity,
    queryFn: async ({ signal }) => {
      const docs = new Map<string, S['Document']>()
      if (ref) {
        let offset = 0
        while (true) {
          const page = await request<S['DatasetPage']>(
            base + datasetPath(ref, 'documents', offset),
            signal,
          )
          for (const item of page.items) if ('title' in item) docs.set(item.id, item)
          offset += page.items.length
          if (offset >= page.total || !page.items.length) break
        }
      }
      return docs
    },
  })
}
