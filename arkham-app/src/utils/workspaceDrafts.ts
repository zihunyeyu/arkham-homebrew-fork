import type { CardData, CardReferenceChange } from '../api/types'

export interface CardDraft {
  data: CardData
  original: string
  sha256: string
}

export interface PathChange {
  from: string
  to?: string
  type?: string
  changes?: CardReferenceChange[]
}

export function containsPath(parent: string, path: string) {
  return path === parent || path.startsWith(parent + '/')
}

export function remapPath(path: string, { from, to }: PathChange) {
  if (!containsPath(from, path)) return path
  return to ? to + path.slice(from.length) : null
}

export function conflictsWithDrafts(paths: string[], change: PathChange) {
  return paths.some(path => {
    if (containsPath(change.from, path)) {
      return !change.to || (path === change.from && change.type !== 'card')
    }
    return !!change.to && containsPath(change.to, path)
  })
}

// 与 WorkspaceManager.replace_card_path_refs 一致，保留正文及非卡牌路径。
export function rewriteCardReferences(data: object, change: PathChange): boolean {
  if (!change.to) return false
  let changed = false
  for (const [key, value] of Object.entries(data)) {
    if (typeof value === 'string' && value.toLowerCase().endsWith('.card')) {
      const path = remapPath(value, change)
      if (path !== value) {
        Reflect.set(data, key, path)
        changed = true
      }
    } else if (value && typeof value === 'object' && rewriteCardReferences(value, change)) {
      changed = true
    }
  }
  return changed
}

export function remapBaseline(original: string, change: PathChange) {
  const data = JSON.parse(original)
  return rewriteCardReferences(data, change) ? JSON.stringify(data) : original
}

// 仅接续这次重命名实际改写、且改写前与草稿基线一致的文件版本。
export function remapVersion(path: string, sha256: string, change: PathChange) {
  const rewritten = change.changes?.find(item => item.path === path && item.before_sha256 === sha256)
  return rewritten?.sha256 ?? sha256
}

export function remapDrafts(drafts: Map<string, CardDraft>, change: PathChange) {
  const result = new Map<string, CardDraft>()
  for (const [path, draft] of drafts) {
    const next = remapPath(path, change)
    if (!next) continue
    const data = JSON.parse(JSON.stringify(draft.data))
    rewriteCardReferences(data, change)
    result.set(next, {
      data,
      original: remapBaseline(draft.original, change),
      sha256: remapVersion(next, draft.sha256, change)
    })
  }
  return result
}

// 只把保存生成的字段合并回仍与提交时一致的对应字段。
type SavedCard = CardData & { tts_config?: object; tts_script?: unknown; content_hash?: string }

export function acceptSavedSnapshot(
  live: SavedCard,
  submitted: string,
  metadata: { tts_config?: string; tts_script?: string },
  saved: SavedCard
) {
  const unchanged = JSON.stringify(live) === submitted
  if (JSON.stringify(live.tts_config) === metadata.tts_config) {
    if (saved.tts_config !== undefined) live.tts_config = saved.tts_config
    if (!('tts_script' in saved) && JSON.stringify(live.tts_script) === metadata.tts_script) {
      delete live.tts_script
    }
  }
  if (unchanged && saved.content_hash !== undefined) live.content_hash = saved.content_hash
  return JSON.stringify(saved)
}
