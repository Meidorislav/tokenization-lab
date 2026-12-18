import type { S } from './api'
// Selection takes priority over overlapping occurrences. Merge adjacent
// ranges with the same state so every original code point appears once.
export function spans(points: string[], tokens: S['Token'][], current: S['Token']) {
  const flags = new Uint8Array(points.length)
  for (const token of tokens) if (token.value === current.value) flags.fill(1, token.start, token.end)
  flags.fill(2, current.start, current.end)
  const chunks = []
  for (let start = 0; start < points.length;) {
    let end = start + 1
    while (end < points.length && flags[end] === flags[start]) end++
    chunks.push({ start, state: flags[start], text: points.slice(start, end).join('') })
    start = end
  }
  return chunks
}
