import { createContext, useContext } from 'react'
import ru from './ru.json'
import en from './en.json'
export type Key = keyof typeof ru
export const dictionaries = { ru, en } satisfies Record<string, typeof ru>
export type Language = keyof typeof dictionaries
export const LanguageContext = createContext<Language>('ru')
export function useText() {
  return dictionaries[useContext(LanguageContext)]
}
export type Labels = typeof ru
export function format(n: number, language: Language, percent = false) {
  return new Intl.NumberFormat(language, {
    maximumFractionDigits: 5,
    style: percent ? 'percent' : 'decimal',
  }).format(n)
}
