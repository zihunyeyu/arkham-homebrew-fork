import type { CardTextLayout, TextLayoutBlock, TextLayoutOverride } from '../api/types'

export type Box = TextLayoutBlock['bbox']
export type Delta = { x: number; y: number }
export type Arrangement = 'left' | 'center' | 'right' | 'top' | 'middle' | 'bottom' | 'horizontal' | 'vertical'

export const selectionKey = (indices: number[]) => [...indices].sort((a, b) => a - b).join(',')

export function bounds(boxes: Box[]): Box {
  const box: Box = [Infinity, Infinity, -Infinity, -Infinity]
  for (const [x0, y0, x1, y1] of boxes) {
    box[0] = Math.min(box[0], x0)
    box[1] = Math.min(box[1], y0)
    box[2] = Math.max(box[2], x1)
    box[3] = Math.max(box[3], y1)
  }
  return box
}

// The preview contains the rendered offsets. Only add translations waiting for a fresh image.
export function pendingLayout(layout: CardTextLayout, rendered: TextLayoutOverride[], current: TextLayoutOverride[]): CardTextLayout {
  if (rendered === current) return layout
  const offsets = new Map<number, Delta>()
  for (const [rules, direction] of [[rendered, -1], [current, 1]] as const) {
    for (const rule of rules) {
      if (!rule.dx && !rule.dy) continue
      for (const idx of rule.indices) {
        const old = offsets.get(idx) ?? { x: 0, y: 0 }
        const x = old.x + direction * (rule.dx || 0)
        const y = old.y + direction * (rule.dy || 0)
        if (x || y) offsets.set(idx, { x, y })
        else offsets.delete(idx)
      }
    }
  }
  if (!offsets.size) return layout
  const items = layout.items.map(item => {
    const delta = offsets.get(item.idx)
    return delta ? { ...item, x: item.x + delta.x, y: item.y + delta.y } : item
  })
  const boxes = new Map(items.map(({ idx, x, y, w, h }) => [idx, [x, y, x + w, y + h] as Box]))
  const blocks = layout.blocks.map(block => {
    if (!block.indices.some(idx => offsets.has(idx))) return block
    const parts = block.indices.map(idx => boxes.get(idx)).filter((box): box is Box => !!box)
    return parts.length ? { ...block, bbox: bounds(parts) } : block
  })
  return { ...layout, items, blocks }
}

export function selectedBlocks(layout: CardTextLayout, indices: number[]) {
  const selected = new Set(indices)
  return layout.blocks.filter(block => block.indices.some(idx => selected.has(idx)))
}

// A marquee may select a few glyphs. Only complete, disjoint text blocks can be arranged.
export function canArrange(blocks: TextLayoutBlock[], indices: number[]) {
  const all = blocks.flatMap(block => block.indices)
  return blocks.length >= 2 && new Set(all).size === all.length && selectionKey(all) === selectionKey(indices)
}

export function clampMove(box: Box, delta: Delta, card: Pick<CardTextLayout, 'width' | 'height'>): Delta {
  const limit = (distance: number, start: number, end: number, size: number) =>
    Math.min(Math.max(0, Math.floor(size - end)), Math.max(Math.min(0, Math.ceil(-start)), Math.round(distance)))
  return { x: limit(delta.x, box[0], box[2], card.width), y: limit(delta.y, box[1], box[3], card.height) }
}

export function snapTargets(layout: CardTextLayout, indices: number[]) {
  const selected = new Set(indices)
  const targets: Box[] = [[0, 0, layout.width, layout.height]]
  for (const block of layout.blocks) {
    if (block.indices.some(idx => selected.has(idx))) {
      if (block.region_bounds) targets.push([block.region_bounds[0], 0, block.region_bounds[1], layout.height])
    } else {
      targets.push(block.bbox)
    }
  }
  return targets
}

export function snapMove(layout: CardTextLayout, targets: Box[], box: Box, raw: Delta, scale: Delta, enabled: boolean) {
  const delta = clampMove(box, raw, layout)
  const guides: { x?: number; y?: number } = {}
  if (!enabled) return { delta, guides }
  for (const axis of ['x', 'y'] as const) {
    const start = axis === 'x' ? 0 : 1
    const anchors = (b: Box) => [b[start], (b[start] + b[start + 2]) / 2, b[start + 2]]
    const moving = anchors(box)
    let best = 6 // CSS pixels on the displayed card, independent of preview zoom
    for (const target of targets) {
      const fixed = anchors(target)
      for (const i of [1, 0, 2]) {
        for (const j of i === 1 ? [1] : [i, 2 - i]) {
          const distance = fixed[j] - moving[i]
          const error = Math.abs(distance - raw[axis]) * scale[axis]
          if (error > best || (error === best && guides[axis] !== undefined)) continue
          const snapped = Math.round(distance)
          if (clampMove(box, { ...delta, [axis]: snapped }, layout)[axis] !== snapped) continue
          best = error
          delta[axis] = snapped
          guides[axis] = fixed[j]
        }
      }
    }
  }
  return { delta, guides }
}

export type Move = { indices: number[]; label: string; delta: Delta }

export function arrangeBlocks(layout: CardTextLayout, indices: number[], action: Arrangement): Move[] {
  const blocks = selectedBlocks(layout, indices)
  if (!canArrange(blocks, indices)) return []
  const distribute = action === 'horizontal' || action === 'vertical'
  if (distribute && blocks.length < 3) return []
  const axis = ['left', 'center', 'right', 'horizontal'].includes(action) ? 0 : 1
  const start = (block: TextLayoutBlock) => block.bbox[axis]
  const end = (block: TextLayoutBlock) => block.bbox[axis + 2]
  const size = (block: TextLayoutBlock) => end(block) - start(block)
  const frame = bounds(blocks.map(block => block.bbox))
  const anchor = (box: Box) => {
    if (action === 'left' || action === 'top') return box[axis]
    if (action === 'right' || action === 'bottom') return box[axis + 2]
    return (box[axis] + box[axis + 2]) / 2
  }
  if (distribute) blocks.sort((a, b) => start(a) - start(b))
  const span = frame[axis + 2] - frame[axis]
  const gap = (span - blocks.reduce((sum, block) => sum + size(block), 0)) / (blocks.length - 1)
  // Keep the two outer objects fixed. An overlapping distribution would obscure text.
  if (distribute && (gap < 0 || end(blocks[blocks.length - 1]) !== frame[axis + 2])) return []
  let cursor = frame[axis]
  const moves: Move[] = []
  for (const block of blocks) {
    const distance = distribute ? cursor - start(block) : anchor(frame) - anchor(block.bbox)
    cursor += size(block) + gap
    const delta = clampMove(block.bbox, axis === 0 ? { x: distance, y: 0 } : { x: 0, y: distance }, layout)
    if (delta.x || delta.y) moves.push({ indices: block.indices, label: block.label, delta })
  }
  return moves
}

export function applyMoves(overrides: TextLayoutOverride[], moves: Move[], createId: () => string) {
  const list = [...overrides]
  for (const { indices, label, delta } of moves) {
    const key = selectionKey(indices)
    const index = list.findIndex(override => selectionKey(override.indices) === key)
    const current = index >= 0 ? list[index] : { id: createId(), indices: [...indices].sort((a, b) => a - b), label }
    const updated = { ...current, dx: (current.dx || 0) + delta.x, dy: (current.dy || 0) + delta.y }
    if (index < 0) list.push(updated)
    else list[index] = updated
  }
  return list
}
