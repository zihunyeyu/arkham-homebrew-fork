<template>
  <svg
    ref="svgRef"
    class="layout-overlay-svg"
    :class="{ 'is-panning': spacePan }"
    :viewBox="`0 0 ${layout.width} ${layout.height}`"
    preserveAspectRatio="none"
    @mousedown="onMouseDown"
    @mousemove="onMouseMove"
    @mouseup="onMouseUp"
    @mouseleave="onMouseLeave"
    @auxclick.prevent
  >
    <!-- 可选文字块轮廓 -->
    <g class="layout-blocks">
      <rect
        v-for="block in layout.blocks"
        :key="block.id"
        :x="block.bbox[0] - 4"
        :y="block.bbox[1] - 3"
        :width="Math.max(12, block.bbox[2] - block.bbox[0] + 8)"
        :height="Math.max(12, block.bbox[3] - block.bbox[1] + 6)"
        rx="4"
        class="block-box"
        :class="{
          'is-hovered': !spacePan && hoveredBlockId === block.id,
          'is-overridden': isBlockOverridden(block)
        }"
      />
    </g>

    <!-- 当前选中的字符高亮 -->
    <g v-if="selectedItems.length" class="selected-glyphs">
      <rect
        v-for="item in selectedItems"
        :key="item.idx"
        :x="item.x + visualDelta.x - 1"
        :y="item.y + visualDelta.y - 1"
        :width="item.w + 2"
        :height="item.h + 2"
        rx="2"
        class="glyph-box"
      />
    </g>

    <!-- 当前选区整体外框（可拖动移动） -->
    <g v-if="selectionBBox" class="selection-frame">
      <rect
        :x="selectionBBox[0] + visualDelta.x - 5"
        :y="selectionBBox[1] + visualDelta.y - 4"
        :width="Math.max(14, selectionBBox[2] - selectionBBox[0] + 10)"
        :height="Math.max(14, selectionBBox[3] - selectionBBox[1] + 8)"
        rx="4"
        class="selection-rect"
      />
      <!-- 拖动时的区域中轴对齐参考线 -->
      <line
        v-if="draggingSelection && snapGuideX !== null"
        :x1="snapGuideX"
        y1="0"
        :x2="snapGuideX"
        :y2="layout.height"
        class="snap-guide"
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
import { ref, computed, watch } from 'vue';
import type { CardTextLayout, TextLayoutBlock, TextLayoutItem, TextLayoutOverride } from '@/api/types';

interface Props {
  layout: CardTextLayout;
  selectedIndices: number[];
  overrides: TextLayoutOverride[];
  spacePan?: boolean;
  externalDelta?: { x: number; y: number };
}

const props = defineProps<Props>();

const emit = defineEmits<{
  'select': [indices: number[], label: string];
  'nudge': [dx: number, dy: number];
}>();

const svgRef = ref<SVGSVGElement | null>(null);
const hoveredBlockId = ref<string | null>(null);
const draggingSelection = ref(false);
const dragDelta = ref({ x: 0, y: 0 });
const pendingDelta = ref({ x: 0, y: 0 });
const snapGuideX = ref<number | null>(null);
const marqueeStart = ref<{ x: number; y: number } | null>(null);
const marqueeEnd = ref<{ x: number; y: number } | null>(null);

let dragOrigin = { x: 0, y: 0 };

const visualDelta = computed(() => ({
  x: dragDelta.value.x + pendingDelta.value.x + (props.externalDelta?.x || 0),
  y: dragDelta.value.y + pendingDelta.value.y + (props.externalDelta?.y || 0),
}));

watch(() => props.layout, () => {
  pendingDelta.value = { x: 0, y: 0 };
});

watch(() => props.selectedIndices, () => {
  pendingDelta.value = { x: 0, y: 0 };
});

const selectedSet = computed(() => new Set(props.selectedIndices));

const selectedItems = computed<TextLayoutItem[]>(() => {
  if (!props.selectedIndices.length) return [];
  const set = selectedSet.value;
  return props.layout.items.filter((it) => set.has(it.idx));
});

const selectionBBox = computed<[number, number, number, number] | null>(() => {
  if (!selectedItems.value.length) return null;
  let x0 = Infinity;
  let y0 = Infinity;
  let x1 = -Infinity;
  let y1 = -Infinity;
  for (const it of selectedItems.value) {
    if (it.x < x0) x0 = it.x;
    if (it.y < y0) y0 = it.y;
    if (it.x + it.w > x1) x1 = it.x + it.w;
    if (it.y + it.h > y1) y1 = it.y + it.h;
  }
  return [x0, y0, x1, y1];
});

// Active region center for smart magnetic snap while dragging
const activeRegionCenterX = computed<number>(() => {
  if (!props.selectedIndices.length) return props.layout.width / 2;
  const set = selectedSet.value;
  for (const blk of props.layout.blocks) {
    if (blk.indices.some((i) => set.has(i)) && blk.region_bounds) {
      return (blk.region_bounds[0] + blk.region_bounds[1]) / 2;
    }
  }
  return props.layout.width / 2;
});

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

const toCardPoint = (e: MouseEvent): { x: number; y: number } | null => {
  const svg = svgRef.value;
  if (!svg || !props.layout.width || !props.layout.height) return null;
  const rect = svg.getBoundingClientRect();
  if (!rect.width || !rect.height) return null;
  const x = ((e.clientX - rect.left) / rect.width) * props.layout.width;
  const y = ((e.clientY - rect.top) / rect.height) * props.layout.height;
  return { x, y };
};

const hitBlock = (pt: { x: number; y: number }): TextLayoutBlock | null => {
  for (const b of props.layout.blocks) {
    if (pt.x >= b.bbox[0] - 6 && pt.x <= b.bbox[2] + 6 && pt.y >= b.bbox[1] - 5 && pt.y <= b.bbox[3] + 5) {
      return b;
    }
  }
  return null;
};

const isPointInSelection = (pt: { x: number; y: number }): boolean => {
  const b = selectionBBox.value;
  if (!b) return false;
  const vx = visualDelta.value.x;
  const vy = visualDelta.value.y;
  return pt.x >= b[0] + vx - 6 && pt.x <= b[2] + vx + 6 && pt.y >= b[1] + vy - 5 && pt.y <= b[3] + vy + 5;
};

const onMouseDown = (e: MouseEvent) => {
  // Middle mouse button OR Space+Left: allow bubbling to ImagePreviewPanel for smooth canvas pan
  if (e.button === 1 || (props.spacePan && e.button === 0)) {
    return;
  }
  if (e.button !== 0) return;

  e.stopPropagation();
  const pt = toCardPoint(e);
  if (!pt) return;

  if (isPointInSelection(pt)) {
    draggingSelection.value = true;
    dragOrigin = pt;
    dragDelta.value = { x: 0, y: 0 };
    snapGuideX.value = null;
    return;
  }

  marqueeStart.value = pt;
  marqueeEnd.value = pt;
};

const onMouseMove = (e: MouseEvent) => {
  if (props.spacePan && !draggingSelection.value && !marqueeStart.value) return;
  const pt = toCardPoint(e);
  if (!pt) return;

  if (draggingSelection.value) {
    e.stopPropagation();
    let dx = Math.round(pt.x - dragOrigin.x);
    const dy = Math.round(pt.y - dragOrigin.y);
    snapGuideX.value = null;
    const b = selectionBBox.value;
    if (b && !e.altKey) {
      const movedCenter = (b[0] + b[2]) / 2 + pendingDelta.value.x + dx;
      const targetCenter = activeRegionCenterX.value;
      if (Math.abs(movedCenter - targetCenter) <= 4) {
        dx = Math.round(targetCenter - (b[0] + b[2]) / 2 - pendingDelta.value.x);
        snapGuideX.value = targetCenter;
      }
    }
    dragDelta.value = { x: dx, y: dy };
    return;
  }

  if (marqueeStart.value) {
    e.stopPropagation();
    marqueeEnd.value = pt;
    return;
  }

  const blk = hitBlock(pt);
  hoveredBlockId.value = blk ? blk.id : null;
};

const finishInteraction = () => {
  if (draggingSelection.value) {
    const { x: dx, y: dy } = dragDelta.value;
    draggingSelection.value = false;
    dragDelta.value = { x: 0, y: 0 };
    snapGuideX.value = null;
    if (dx !== 0 || dy !== 0) {
      // 保留视觉选框停留在目标位置，直到后端新图返回再自动清零，避免松手瞬间弹回
      pendingDelta.value = { x: pendingDelta.value.x + dx, y: pendingDelta.value.y + dy };
      emit('nudge', dx, dy);
    }
    return;
  }

  if (marqueeStart.value && marqueeEnd.value) {
    const r = marqueeRect.value;
    const startPt = marqueeStart.value;
    marqueeStart.value = null;
    marqueeEnd.value = null;

    if (r && (r.w >= 6 || r.h >= 6)) {
      const hit = props.layout.items.filter((it) => {
        const ix0 = it.x;
        const iy0 = it.y;
        const ix1 = it.x + it.w;
        const iy1 = it.y + it.h;
        return ix1 >= r.x && ix0 <= r.x + r.w && iy1 >= r.y && iy0 <= r.y + r.h;
      });
      if (hit.length) {
        const text = hit.map((i) => i.text).join('').slice(0, 14);
        emit('select', hit.map((i) => i.idx), `框选 · ${text}`);
        return;
      }
    }

    const blk = hitBlock(startPt);
    if (blk) {
      emit('select', [...blk.indices], blk.label);
    } else {
      emit('select', [], '');
    }
  }
};

const onMouseUp = (e: MouseEvent) => {
  if (draggingSelection.value || marqueeStart.value) {
    e.stopPropagation();
    finishInteraction();
  }
};

const onMouseLeave = () => {
  hoveredBlockId.value = null;
  if (draggingSelection.value || marqueeStart.value) {
    finishInteraction();
  }
};
</script>

<style scoped>
.layout-overlay-svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  cursor: crosshair;
  user-select: none;
  z-index: 5;
}

.layout-overlay-svg.is-panning {
  cursor: grab;
}

.block-box {
  fill: rgba(59, 130, 246, 0.04);
  stroke: rgba(59, 130, 246, 0.35);
  stroke-width: 1.8;
  stroke-dasharray: 5 3;
  transition: fill 0.12s, stroke 0.12s;
}

.block-box.is-overridden {
  stroke: rgba(245, 158, 11, 0.85);
  fill: rgba(245, 158, 11, 0.06);
}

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
  stroke-width: 2.4;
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
  stroke-width: 1.6;
  stroke-dasharray: 6 4;
}
</style>
