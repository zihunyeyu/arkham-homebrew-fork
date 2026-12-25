<template>
  <svg
    v-if="ready && preview"
    class="card-vector-layer"
    :viewBox="`0 0 ${preview.width} ${preview.height}`"
    preserveAspectRatio="none"
    aria-hidden="true"
  >
    <!-- 原生矢量 SVG 图标（遭遇组图标 / 页脚 set icon） -->
    <g class="vector-svg-icons">
      <image
        v-for="(icon, idx) in preview.svg_icons"
        :key="`svg-icon-${idx}`"
        :href="icon.data_uri"
        :x="icon.x"
        :y="icon.y"
        :width="icon.width"
        :height="icon.height"
        preserveAspectRatio="xMidYMid meet"
        :style="icon.invert ? { filter: 'invert(1)' } : undefined"
      />
    </g>

    <!-- 原生矢量文字层（使用后端同源 @font-face 字体精确排版） -->
    <g class="vector-text-items">
      <text
        v-for="item in preview.text_items"
        :key="item.idx"
        :x="item.x"
        :y="item.y_baseline"
        :font-family="`'${item.font_family}', sans-serif`"
        :font-size="item.font_size"
        :fill="item.color"
        :fill-opacity="item.opacity"
        :stroke="item.border_width > 0 ? item.border_color : 'none'"
        :stroke-width="item.border_width > 0 ? item.border_width * 2 : 0"
        :stroke-opacity="item.border_width > 0 ? item.opacity : 0"
        stroke-linejoin="round"
        paint-order="stroke fill"
        text-rendering="geometricPrecision"
        xml:space="preserve"
      >{{ item.text }}</text>
    </g>
  </svg>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue';
import type { CardVectorPreview, VectorPreviewFont } from '@/api/types';

// 全局字体加载缓存，避免切换卡牌或重绘时重复下载同一字体
const loadedFontPromises = new Map<string, Promise<void>>();

const ensureFontLoaded = (font: VectorPreviewFont): Promise<void> => {
  const existing = loadedFontPromises.get(font.family);
  if (existing) return existing;

  const task = (async () => {
    try {
      if (typeof FontFace !== 'undefined' && document.fonts) {
        const face = new FontFace(font.family, `url("${font.url}")`);
        const loaded = await face.load();
        document.fonts.add(loaded);
      } else {
        const style = document.createElement('style');
        style.textContent = `@font-face { font-family: '${font.family}'; src: url("${font.url}"); font-display: block; }`;
        document.head.appendChild(style);
      }
    } catch {
      // 字体加载失败时静默降级，不中断页面
    }
  })();

  loadedFontPromises.set(font.family, task);
  return task;
};

interface Props {
  preview?: CardVectorPreview;
}

const props = defineProps<Props>();
const emit = defineEmits<{
  'ready-change': [ready: boolean];
}>();

const ready = ref(false);
let loadSeq = 0;

watch(
  () => props.preview,
  async (vp) => {
    const seq = ++loadSeq;
    if (!vp) {
      ready.value = false;
      emit('ready-change', false);
      return;
    }
    const fonts = vp.fonts || [];
    if (fonts.length) {
      await Promise.all(fonts.map(ensureFontLoaded));
    }
    if (seq !== loadSeq) return;
    ready.value = true;
    emit('ready-change', true);
  },
  { immediate: true }
);
</script>

<style scoped>
.card-vector-layer {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  user-select: none;
  z-index: 2;
  overflow: hidden;
  border-radius: 8px;
}
</style>
