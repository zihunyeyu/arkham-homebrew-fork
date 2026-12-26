import type { TranslationInput, TranslationIssue } from '@/api/ai'
import type { GlossaryEntry } from './glossary'

export interface TranslationField {
  key: string
  source: string
  label: string
  current?: string
}

export function translationInput(field: TranslationField, source: string, target: string, entries: GlossaryEntry[]): TranslationInput {
  const key = field.key
  const role = key.startsWith('trait:') ? 'trait' : ['name', 'subtitle'].includes(key) ? 'title'
    : ['flavor', 'card_back.story'].includes(key) ? 'flavor' : 'rules'
  const terms: Record<string, string> = Object.create(null)
  const text = field.source.toLowerCase()
  const candidates = entries.filter(entry => {
    const from = entry.texts[source], to = entry.texts[target]
    if (!from || !to || from.length > 64 || to.length > 64 || entry.category === 'icon') return false
    if (role !== 'rules' && entry.category !== 'trait') return false
    const term = from.toLowerCase()
    if (!text.includes(term)) return false
    if (!/^(en|ru|pl)(?:[-_]|$)/i.test(source)) return true
    const escaped = term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    return new RegExp('(?<![\\p{L}\\p{N}])' + escaped + '(?![\\p{L}\\p{N}])', 'u').test(text)
  })
  candidates.sort((a, b) => b.texts[source].length - a.texts[source].length)
  for (const { texts } of candidates) {
    const from = texts[source]
    if (candidates.some(entry => entry.texts[source].toLowerCase() === from.toLowerCase() &&
      entry.texts[target] !== texts[target])) continue
    terms[from] = texts[target]
    if (Object.keys(terms).length >= 10) break
  }
  return { text: field.source, role, field: Array.from(field.label).slice(0, 80).join(''), terms }
}

export function groupIssues(fields: TranslationField[], issues: TranslationIssue[]) {
  const result: Record<string, TranslationIssue[]> = Object.create(null)
  for (const issue of issues) {
    const field = fields[issue.index]
    if (!field) throw new Error('Invalid validation result')
    const list = result[field.key] ??= []
    list.push(issue)
  }
  return result
}

export function lineRange(text: string, line: number) {
  const lines = text.split('\n')
  const index = Math.max(0, Math.min(lines.length - 1, line - 1))
  const start = lines.slice(0, index).reduce((n, value) => n + value.length + 1, 0)
  return [start, start + lines[index].length] as const
}
