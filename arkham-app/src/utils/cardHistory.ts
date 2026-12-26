import type { InjectionKey, Ref } from 'vue'
import type { PathChange } from './workspaceDrafts'
import { remapPath, remapVersion, rewriteCardReferences } from './workspaceDrafts'

export type HistoryDirection = 'undo' | 'redo'
export interface HistoryControls {
  canUndo: Ref<boolean>
  canRedo: Ref<boolean>
  step: (direction: HistoryDirection) => void
  enabled: () => boolean
}
export const cardHistoryKey: InjectionKey<HistoryControls> = Symbol('card history')

const labels: Record<string, [string, string]> = {
  zh: ['撤销', '重做'],
  'zh-CHT': ['復原', '重做'],
  en: ['Undo', 'Redo'],
  ja: ['元に戻す', 'やり直す'],
  ru: ['Отменить', 'Повторить'],
  pl: ['Cofnij', 'Ponów']
}

export function historyLabel(locale: string, direction: HistoryDirection) {
  const undo = direction === 'undo'
  const label = (labels[locale] || labels.en)[undo ? 0 : 1]
  return label + (undo ? ' (Ctrl/⌘+Z)' : ' (Ctrl/⌘+Shift+Z, Ctrl+Y)')
}

type Card = Record<string, any>
interface Snapshot {
  json: string
  front?: string
  back?: string
}

// 图片字符串按值共享，避免每次打字都重新序列化数 MB 的插画。
function capture(card: Card): Snapshot {
  const copy = { ...card }
  const state: Snapshot = { json: '' }
  if (typeof copy.picture_base64 === 'string') {
    state.front = copy.picture_base64
    copy.picture_base64 = ''
  }
  if (typeof copy.back?.picture_base64 === 'string') {
    state.back = copy.back.picture_base64
    copy.back = { ...copy.back, picture_base64: '' }
  }
  state.json = JSON.stringify(copy)
  return state
}

function restore(state: Snapshot): Card {
  const card = JSON.parse(state.json)
  if (state.front !== undefined) card.picture_base64 = state.front
  if (state.back !== undefined) card.back.picture_base64 = state.back
  return card
}

function same(a: Snapshot, b: Snapshot) {
  return a.json === b.json && a.front === b.front && a.back === b.back
}

interface Timeline {
  sha256: string
  states: Snapshot[]
  index: number
}

export class CardHistory {
  private cards = new Map<string, Timeline>()
  private current?: Timeline
  private lastGroup?: string
  private lastTime = 0

  private readonly budget: number

  constructor(budget = 96 * 1024 * 1024) { this.budget = budget }

  get canUndo() { return !!this.current && this.current.index > 0 }
  get canRedo() { return !!this.current && this.current.index < this.current.states.length - 1 }

  open(path: string, sha256: string, card: Card, reuse = true) {
    const state = capture(card)
    const cached = this.cards.get(path)
    this.cards.delete(path)
    this.current = reuse && cached && cached.index >= 0 && cached.sha256 === sha256 && same(state, cached.states[cached.index])
      ? cached : { sha256, index: 0, states: [state] }
    this.cards.set(path, this.current)
    this.separate()
    this.trim()
  }

  separate() { this.lastGroup = undefined }

  record(card: Card, group?: string, now = Date.now()) {
    const timeline = this.current
    if (!timeline) return
    const state = capture(card)
    const { states, index } = timeline
    if (index >= 0 && same(state, states[index])) return
    states.length = index + 1
    const merge = group && group === this.lastGroup && now - this.lastTime < 700 && index > 0
    if (merge && same(state, states[index - 1])) {
      states.pop()
      timeline.index--
      this.separate()
    } else {
      if (!merge) timeline.index++
      states[timeline.index] = state
      this.lastGroup = group
    }
    this.lastTime = now
    this.trim()
  }

  step(direction: HistoryDirection) {
    const timeline = this.current
    if (!timeline || !(direction === 'undo' ? this.canUndo : this.canRedo)) return
    this.separate()
    timeline.index += direction === 'undo' ? -1 : 1
    return restore(timeline.states[timeline.index])
  }

  saved(path: string, sha256: string, submitted: Card, saved: Card) {
    const timeline = this.cards.get(path)
    if (!timeline) return
    timeline.sha256 = sha256
    // 保存生成的元数据跟随各个编辑状态，不能构成单独的撤销步骤。
    const config = JSON.stringify(submitted.tts_config)
    const script = JSON.stringify(submitted.tts_script)
    timeline.states = timeline.states.map(state => {
      const card = restore(state)
      if (JSON.stringify(card.tts_config) === config && saved.tts_config !== undefined) {
        card.tts_config = saved.tts_config
        if (!('tts_script' in saved) && JSON.stringify(card.tts_script) === script) delete card.tts_script
      }
      if (saved.content_hash !== undefined) card.content_hash = saved.content_hash
      return capture(card)
    })
    this.separate()
    this.trim()
  }

  remap(change: PathChange) {
    const moved = new Map<string, Timeline>()
    for (const [key, timeline] of this.cards) {
      const path = remapPath(key, change)
      if (!path) {
        if (this.current === timeline) this.current = undefined
        continue
      }
      timeline.sha256 = remapVersion(path, timeline.sha256, change)
      if (change.to) {
        timeline.states = timeline.states.map(state => {
          const card = restore(state)
          return rewriteCardReferences(card, change) ? capture(card) : state
        })
      }
      moved.set(path, timeline)
    }
    this.cards = moved
    this.separate()
    this.trim()
  }

  private trim(): void {
    const active = this.current
    if (!active) return
    const removeOldest = () => {
      if (active.index > 0) {
        active.states.shift()
        active.index--
      } else active.states.pop()
      if (!active.index) this.separate()
    }
    while (active.states.length > 65) removeOldest()
    const images = new Set<string>()
    let bytes = 0
    for (const [path, timeline] of [...this.cards].reverse()) {
      const blobs = new Set<string>()
      let cost = 0
      for (const state of timeline.states) {
        cost += state.json.length * 2
        for (const image of [state.front, state.back]) {
          if (image && !images.has(image) && !blobs.has(image)) {
            blobs.add(image)
            cost += image.length * 2
          }
        }
      }
      if (timeline === active && cost > this.budget) {
        // 单个超大状态也不能长期占用历史空间，下一次缩小后重新建立基线。
        if (active.states.length === 1) {
          active.states.length = 0
          active.index = -1
          this.separate()
        } else {
          removeOldest()
        }
        return this.trim()
      }
      if (timeline !== active && (this.cards.size > 32 || bytes + cost > this.budget)) {
        this.cards.delete(path)
        continue
      }
      bytes += cost
      for (const image of blobs) images.add(image)
    }
  }
}
