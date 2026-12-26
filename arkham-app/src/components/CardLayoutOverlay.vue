<template>
  <svg
    ref="svgRef"
    class="layout-overlay-svg"
    :class="{ 'is-panning': spacePan }"
    :viewBox="`0 0 ${layout.width} ${layout.height}`"
    preserveAspectRatio="none"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerup="onPointerUp"
    @pointercancel="cancelInteraction"
    @lostpointercapture="cancelInteraction"
    @pointerleave="hoveredBlockId = null"
    @click.stop
    @auxclick.prevent
  >
    <!-- 可选文字块轮廓 -->
    <g class="layout-blocks">
      <rect
        v-for="block in layout.blocks"
        :key="block.id"
        :data-block-id="block.id"
        :transform="selectedBlockIds.has(block.id) ? translation : undefined"
        :x="block.bbox[0] - 4"
        :y="block.bbox[1] - 3"
        :width="Math.max(12, block.bbox[2] - block.bbox[0] + 8)"
        :height="Math.max(12, block.bbox[3] - block.bbox[1] + 6)"
        rx="4"
        class="block-box"
        :class="{
          'is-selected': selectedBlockIds.has(block.id),
          'is-hovered': !spacePan && hoveredBlockId === block.id,
          'is-overridden': isBlockOverridden(block)
        }"
      />
    </g>

    <!-- 当前选中的字符高亮 -->
    <g v-if="selectedItems.length && !wholeBlocks" class="selected-glyphs">
      <rect
        v-for="item in selectedItems"
        :key="item.idx"
        :x="item.x + dragDelta.x - 1"
        :y="item.y + dragDelta.y - 1"
        :width="item.w + 2"
        :height="item.h + 2"
        rx="2"
        class="glyph-box"
      />
    </g>

    <!-- 当前选区整体外框（可拖动移动） -->
    <g v-if="selectionBBox" class="selection-frame">
      <rect
        :x="selectionBBox[0] + dragDelta.x - 5"
        :y="selectionBBox[1] + dragDelta.y - 4"
        :width="Math.max(14, selectionBBox[2] - selectionBBox[0] + 10)"
        :height="Math.max(14, selectionBBox[3] - selectionBBox[1] + 8)"
        rx="4"
        class="selection-rect"
      />
      <line
        v-if="guides.x !== undefined"
        :x1="guides.x" :x2="guides.x" y1="0" :y2="layout.height"
        class="snap-guide" data-axis="x"
      />
      <line
        v-if="guides.y !== undefined"
        :y1="guides.y" :y2="guides.y" x1="0" :x2="layout.width"
        class="snap-guide" data-axis="y"
      />
    </g>

    <!-- 拖拽框选矩形 -->
    <rect
      v-if="marqueeRect"
      :x="marqueeRect.x"
      :y="marqueeRect.y"
      :width="marqueeRect.w"
      :height="marqueeRect.h"
      class="marquee-rect"
    />
  </svg>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue';
import type { CardTextLayout, TextLayoutBlock, TextLayoutOverride } from '@/api/types';
import { bounds, snapMove, snapTargets, type Box, type Delta } from '@/utils/cardLayout';

const props = defineProps<{
  layout: CardTextLayout;
  selectedIndices: number[];
  overrides: TextLayoutOverride[];
  spacePan?: boolean;
  snap: boolean;
}>();

const emit = defineEmits<{
  'select': [indices: number[], label: string];
  'nudge': [dx: number, dy: number];
}>();

const svgRef = ref<SVGSVGElement | null>(null);
const hoveredBlockId = ref<string | null>(null);
const dragDelta = ref({ x: 0, y: 0 });
const guides = ref<{ x?: number; y?: number }>({});
const marqueeStart = ref<Delta | null>(null);
const marqueeEnd = ref<Delta | null>(null);
const selectedSet = computed(() => new Set(props.selectedIndices));
const selectedItems = computed(() => props.layout.items.filter(item => selectedSet.value.has(item.idx)));
const selectedBlockIds = computed(() => new Set(props.layout.blocks
  .filter(block => block.indices.length && block.indices.every(idx => selectedSet.value.has(idx)))
  .map(block => block.id)));
const wholeBlocks = computed(() => props.layout.blocks
  .filter(block => selectedBlockIds.value.has(block.id))
  .reduce((count, block) => count + block.indices.length, 0) === selectedItems.value.length);
const translation = computed(() => `translate(${dragDelta.value.x} ${dragDelta.value.y})`);
const selectionBBox = computed(() => selectedItems.value.length
  ? bounds(selectedItems.value.map(item => [item.x, item.y, item.x + item.w, item.y + item.h]))
  : null);

const marqueeRect = computed(() => {
  if (!marqueeStart.value || !marqueeEnd.value) return null;
  const x = Math.min(marqueeStart.value.x, marqueeEnd.value.x);
  const y = Math.min(marqueeStart.value.y, marqueeEnd.value.y);
  const w = Math.abs(marqueeEnd.value.x - marqueeStart.value.x);
  const h = Math.abs(marqueeEnd.value.y - marqueeStart.value.y);
  return { x, y, w, h };
});

const overriddenIndices = computed(() => {
  const set = new Set<number>();
  for (const ov of props.overrides) {
    for (const idx of ov.indices || []) set.add(idx);
  }
  return set;
});

const isBlockOverridden = (block: TextLayoutBlock) => {
  return block.indices.some((idx) => overriddenIndices.value.has(idx));
};

function point(event: PointerEvent) {
  const rect = svgRef.value?.getBoundingClientRect();
  if (!rect?.width || !rect.height || !props.layout.width || !props.layout.height) return;
  const scale = { x: rect.width / props.layout.width, y: rect.height / props.layout.height };
  const x = (event.clientX - rect.left) / scale.x;
  const y = (event.clientY - rect.top) / scale.y;
  return { x, y, scale };
}

function contains(box: TextLayoutBlock['bbox'], pt: Delta) {
  return pt.x >= box[0] - 5 && pt.x <= box[2] + 5 && pt.y >= box[1] - 4 && pt.y <= box[3] + 4;
}

function hitBlock(pt: Delta) {
  // Prefer a smaller text block when two bounding boxes overlap.
  const area = ({ bbox: b }: TextLayoutBlock) => (b[2] - b[0]) * (b[3] - b[1]);
  return props.layout.blocks.filter(block => contains(block.bbox, pt)).sort((a, b) => area(a) - area(b))[0];
}

let gesture: {
  id: number;
  origin: Delta;
  move: boolean;
  targets: Box[];
  additive: boolean;
  moved: boolean;
  last: PointerEvent;
} | null = null;

function cancelInteraction() {
  const id = gesture?.id;
  gesture = null;
  if (id !== undefined && svgRef.value?.hasPointerCapture(id)) svgRef.value.releasePointerCapture(id);
  dragDelta.value = { x: 0, y: 0 };
  guides.value = {};
  marqueeStart.value = marqueeEnd.value = null;
}

watch([() => props.layout, () => props.selectedIndices], cancelInteraction);

function onPointerDown(event: PointerEvent) {
  if (event.button !== 0 || props.spacePan || gesture) return;
  const origin = point(event);
  if (!origin) return;
  event.stopPropagation();
  const svg = svgRef.value!;
  svg.closest<HTMLElement>('.image-viewer')?.focus({ preventScroll: true });
  svg.setPointerCapture(event.pointerId);
  const additive = event.shiftKey || event.ctrlKey || event.metaKey;
  const move = !additive && !!selectionBBox.value && contains(selectionBBox.value, origin);
  gesture = { id: event.pointerId, origin, move, additive, moved: false, last: event,
    targets: move ? snapTargets(props.layout, props.selectedIndices) : [] };
}

function updateDrag(event: PointerEvent, alt = event.altKey) {
  const pt = point(event);
  if (!gesture || !pt) return;
  gesture.last = event;
  const raw = { x: pt.x - gesture.origin.x, y: pt.y - gesture.origin.y };
  if (!gesture.moved && Math.hypot(raw.x * pt.scale.x, raw.y * pt.scale.y) < 3) return;
  gesture.moved = true;
  if (gesture.move && selectionBBox.value) {
    const snapped = snapMove(props.layout, gesture.targets, selectionBBox.value, raw, pt.scale, props.snap && !alt);
    dragDelta.value = snapped.delta;
    guides.value = snapped.guides;
  } else {
    marqueeStart.value = gesture.origin;
    marqueeEnd.value = pt;
  }
}

function onPointerMove(event: PointerEvent) {
  if (gesture?.id === event.pointerId) {
    updateDrag(event);
    return;
  }
  const pt = point(event);
  hoveredBlockId.value = pt ? hitBlock(pt)?.id ?? null : null;
}

function onPointerUp(event: PointerEvent) {
  if (gesture?.id !== event.pointerId) return;
  event.stopPropagation();
  updateDrag(event);
  const { move, moved, origin, additive } = gesture;
  const delta = dragDelta.value;
  const rect = marqueeRect.value;
  cancelInteraction();
  if (move && moved) {
    if (delta.x || delta.y) emit('nudge', delta.x, delta.y);
    return;
  }
  if (move) return;
  const block = hitBlock(origin);
  const hit = rect
    ? props.layout.items.filter(item => item.x + item.w >= rect.x && item.x <= rect.x + rect.w
      && item.y + item.h >= rect.y && item.y <= rect.y + rect.h).map(item => item.idx)
    : block?.indices ?? [];
  const set = new Set(additive ? props.selectedIndices : []);
  const remove = additive && hit.every(idx => set.has(idx));
  for (const idx of hit) {
    if (remove) set.delete(idx);
    else set.add(idx);
  }
  const indices = [...set].sort((a, b) => a - b);
  const label = props.layout.items.filter(item => set.has(item.idx)).map(item => item.text).join('').slice(0, 14);
  emit('select', indices, label);
}

function onKey(event: KeyboardEvent) {
  if (gesture && event.key === 'Alt') updateDrag(gesture.last, event.type === 'keydown');
  if (gesture && event.key === 'Escape') cancelInteraction();
}

onMounted(() => {
  window.addEventListener('keydown', onKey);
  window.addEventListener('keyup', onKey);
  window.addEventListener('blur', cancelInteraction);
});
onUnmounted(() => {
  window.removeEventListener('keydown', onKey);
  window.removeEventListener('keyup', onKey);
  window.removeEventListener('blur', cancelInteraction);
});
</script>

<style scoped>
.layout-overlay-svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  cursor: crosshair;
  user-select: none;
  touch-action: none;
  z-index: 5;
}

.layout-overlay-svg.is-panning {
  cursor: grab;
}

.block-box {
  fill: rgba(59, 130, 246, 0.04);
  stroke: rgba(59, 130, 246, 0.35);
  vector-effect: non-scaling-stroke;
  stroke-width: 1;
  stroke-dasharray: 5 3;
  transition: fill 0.12s, stroke 0.12s;
}

.block-box.is-overridden {
  stroke: rgba(245, 158, 11, 0.85);
  fill: rgba(245, 158, 11, 0.06);
}

.block-box.is-selected,
.block-box.is-hovered {
  fill: rgba(59, 130, 246, 0.14);
  stroke: rgba(37, 99, 235, 0.9);
  stroke-dasharray: none;
}

.glyph-box {
  fill: rgba(37, 99, 235, 0.18);
  stroke: rgba(37, 99, 235, 0.55);
  stroke-width: 1;
}

.selection-rect {
  fill: rgba(37, 99, 235, 0.06);
  stroke: #2563eb;
  vector-effect: non-scaling-stroke;
  stroke-width: 1.5;
  cursor: move;
}

.marquee-rect {
  fill: rgba(37, 99, 235, 0.14);
  stroke: #2563eb;
  stroke-width: 2;
  stroke-dasharray: 6 3;
}

.snap-guide {
  stroke: #f43f5e;
  stroke-width: 1.5;
  vector-effect: non-scaling-stroke;
  filter: drop-shadow(0 0 1px #fff);
  pointer-events: none;
  stroke-dasharray: 6 3;
}
</style>
