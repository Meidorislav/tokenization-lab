import type { S } from './api'
type Outcome = S['Outcome']
export function pairQueries(left: Outcome[], right: Outcome[]) {
  const byId = new Map(right.map((q) => [q.query_id, q]))
  return left.map((a) => ({ a, b: byId.get(a.query_id) }))
}
export function changes(a: Outcome, b?: Outcome) {
  const left = new Map(a.ranks.map((r) => [r.document_id, r]))
  const right = new Map(b?.ranks.map((r) => [r.document_id, r]))
  return Array.from(new Set([...Object.keys(a.judgments), ...Object.keys(b?.judgments ?? {})]), (id) => {
    const x = left.get(id),
      y = right.get(id)
    const before = x?.rank ?? Infinity,
      after = y?.rank ?? Infinity
    return {
      id,
      x,
      y,
      relevance: a.judgments[id] ?? b?.judgments[id],
      direction: !b || before === after ? null : after < before ? ('up' as const) : ('down' as const),
    }
  })
}
