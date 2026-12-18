import type { S, Settings, Ref } from './api'
import type { Labels } from './i18n'
export const defaults: Settings = {
  mode: 'words',
  lowercase: true,
  weighting: 'bow',
  similarity: 'cosine',
}
export type Selection = {
  ref: Ref
  query: S['Query'] | { text: string; id?: never }
  doc?: S['Document']
}
export type Lab = {
  config: Settings
  dataset?: Ref
  stored?: Selection
}
export type Editor = { lab: Lab; update: (value: Partial<Lab>) => void }
export function tokenizer({ mode, lowercase, min_n, max_n }: Settings): S['Tokenization'] {
  return mode === 'ngrams' ? { mode, lowercase, min_n, max_n } : { mode, lowercase }
}
export function describe(c: Settings, t: Labels) {
  return [
    c.mode === 'ngrams'
      ? c.min_n + (c.max_n && c.max_n !== c.min_n ? '–' + c.max_n : '') + ' ' + t.ngrams
      : t[c.mode],
    t[c.weighting],
    t[c.similarity],
    c.lowercase ? t.lowerOn : t.lowerOff,
  ].join(' · ')
}
export function input(stored: Selection, config: Settings) {
  const { ref, doc, query } = stored
  const source: S['StoredQuery'] | S['DatasetQuery'] =
    query.id === undefined ? { ...ref, query: query.text } : { ...ref, query_id: query.id }
  const id = doc?.id ?? query.id
  const refText: S['StoredText'] | undefined =
    id === undefined
      ? undefined
      : {
          ...ref,
          id,
          collection: doc ? 'documents' : 'queries',
        }
  return {
    source,
    text: doc?.text ?? query.text,
    refText,
    stored,
    tokenization: tokenizer(config),
    weighting: config.weighting,
    similarity: config.similarity,
  }
}
export type Input = ReturnType<typeof input>
