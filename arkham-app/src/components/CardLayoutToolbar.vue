<template>
  <div class="layout-toolbar">
    <div class="toolbar-header">
      <span v-if="selectedIndices.length" class="selection-title" aria-live="polite" :title="selectionLabel">
        {{ t(blockCount > 1 ? 'blocks' : 'selected', { count: blockCount > 1 ? blockCount : selectedIndices.length }) }}
        {{ selectionLabel }}
      </span>
      <span v-else class="toolbar-hint">{{ t('hint') }}</span>
      <span v-if="isRendering" class="rendering-badge" role="status">{{ t('rendering') }}</span>
      <span v-else-if="selectedIndices.length" class="shortcut-tip">{{ t('shortcut') }}</span>
      <n-button size="tiny" secondary data-layout-snap :type="snap ? 'primary' : 'default'"
        :aria-pressed="snap" :title="t('snapHint')" @click="$emit('toggle-snap')">
        {{ t('snap') }}
      </n-button>
      <n-button v-if="canSyncOtherSide && selectedIndices.length" size="tiny" secondary
        @click="$emit('sync-current-to-other')">{{ t('sync', { side: otherSideLabel }) }}</n-button>
      <n-button v-if="canSyncOtherSide && overridesCount" size="tiny" quaternary
        @click="$emit('sync-all-to-other')">{{ t('syncAll', { side: otherSideLabel }) }}</n-button>
      <n-button v-if="selectedIndices.length" size="tiny" secondary @click="$emit('reset-current')">{{ t('reset') }}</n-button>
      <n-button v-if="overridesCount" size="tiny" quaternary type="error" @click="$emit('clear-all')">{{ t('clear') }}</n-button>
      <n-button v-if="selectedIndices.length" size="tiny" quaternary @click="$emit('clear-selection')">{{ t('cancel') }}</n-button>
    </div>

    <div v-if="selectedIndices.length" class="toolbar-controls">
      <template v-if="blockCount > 1">
        <n-button-group v-for="(group, index) in arrangements" :key="index" size="tiny">
          <n-button v-for="item in group" :key="item.action" :data-layout-action="item.action"
            secondary :disabled="index === 2 && blockCount < 3"
            :aria-label="t(item.label)" :title="index === 2 && blockCount < 3 ? t('needThree') : t(item.label)"
            @click="$emit('arrange', item.action)">
            <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
              <path :d="item.path" fill="currentColor" />
            </svg>
          </n-button>
        </n-button-group>
      </template>
      <template v-else>
        <!-- 一键区域对齐 -->
        <div class="ctrl-group">
          <span class="ctrl-label">{{ t('align') }}</span>
          <n-button-group size="tiny">
            <n-button
              :type="current.align === 'left' ? 'primary' : 'default'"
              secondary
              :title="t('alignLeft')"
              @click="toggleAlign('left')"
            >{{ t('left') }}</n-button>
            <n-button
              :type="current.align === 'center' ? 'primary' : 'default'"
              secondary
              :title="t('center')"
              @click="toggleAlign('center')"
            >{{ t('center') }}</n-button>
            <n-button
              :type="current.align === 'right' ? 'primary' : 'default'"
              secondary
              :title="t('alignRight')"
              @click="toggleAlign('right')"
            >{{ t('right') }}</n-button>
          </n-button-group>
        </div>

        <!-- 字号（流式重排 + 智能推挤） -->
        <div class="ctrl-group">
          <span class="ctrl-label">{{ t('font') }}</span>
          <n-button size="tiny" secondary :title="t('decrease')" @click="stepField('font_size_delta', -1, -30, 40)">A-</n-button>
          <n-input-number
            :value="current.font_size_delta || 0"
            size="tiny"
            :show-button="false"
            :min="-30"
            :max="40"
            :step="1"
            style="width: 44px"
            @update:value="(v: number | null) => patch({ font_size_delta: v ?? 0 })"
          />
          <n-button size="tiny" secondary :title="t('increase')" @click="stepField('font_size_delta', 1, -30, 40)">A+</n-button>
        </div>
      </template>
      <!-- 位置微移 -->
        <div class="ctrl-group">
          <span class="ctrl-label">{{ t('position') }}</span>
          <n-button-group size="tiny">
            <n-button secondary :title="t('left')" :aria-label="t('left')" @click="nudgePos(-1, 0)">←</n-button>
            <n-button secondary :title="t('alignTop')" :aria-label="t('alignTop')" @click="nudgePos(0, -1)">↑</n-button>
            <n-button secondary :title="t('alignBottom')" :aria-label="t('alignBottom')" @click="nudgePos(0, 1)">↓</n-button>
            <n-button secondary :title="t('right')" :aria-label="t('right')" @click="nudgePos(1, 0)">→</n-button>
          </n-button-group>
          <n-input-number
            v-if="blockCount < 2"
            :value="current.dx || 0"
            size="tiny"
            :show-button="false"
            :step="1"
            placeholder="X"
            :title="t('x')" :aria-label="t('x')"
            style="width: 46px"
            @update:value="(v: number | null) => patch({ dx: v ?? 0 })"
          />
          <n-input-number
            v-if="blockCount < 2"
            :value="current.dy || 0"
            size="tiny"
            :show-button="false"
            :step="1"
            placeholder="Y"
            :title="t('y')" :aria-label="t('y')"
            style="width: 46px"
            @update:value="(v: number | null) => patch({ dy: v ?? 0 })"
          />
        </div>

      <template v-if="blockCount < 2">
        <!-- 字距 / 填补空白 -->
        <div class="ctrl-group">
          <span class="ctrl-label">{{ t('spacing') }}</span>
          <n-button size="tiny" secondary :title="t('decrease')" @click="stepField('letter_spacing', -1, -20, 40)">-</n-button>
          <n-input-number
            :value="current.letter_spacing || 0"
            size="tiny"
            :show-button="false"
            :min="-20"
            :max="40"
            :step="0.5"
            style="width: 44px"
            @update:value="(v: number | null) => patch({ letter_spacing: v ?? 0 })"
          />
          <n-button size="tiny" secondary :title="t('increase')" @click="stepField('letter_spacing', 1, -20, 40)">+</n-button>
          <n-button
            size="tiny"
            :type="(current.fill_width || 0) > 0 ? 'primary' : 'default'"
            secondary
            :title="t('fill')"
            @click="toggleFillWidth"
          >
            {{ t('fill') }}
          </n-button>
        </div>

        <!-- 行距 -->
        <div class="ctrl-group">
          <span class="ctrl-label">{{ t('line') }}</span>
          <n-input-number
            :value="current.line_height_delta || 0"
            size="tiny"
            :min="-20"
            :max="40"
            :step="1"
            style="width: 66px"
            @update:value="(v: number | null) => patch({ line_height_delta: v ?? 0 })"
          />
        </div>

        <!-- 换行控制 -->
        <div class="ctrl-group">
          <span class="ctrl-label">{{ t('wrap') }}</span>
          <n-button
            size="tiny"
            :type="hasBreakAtFirst ? 'primary' : 'default'"
            secondary
            :title="t('break')"
            @click="toggleBreakFirst"
          >
            {{ t('break') }}
          </n-button>
          <n-button
            size="tiny"
            :type="current.merge_line ? 'primary' : 'default'"
            secondary
            :title="t('merge')"
            @click="patch({ merge_line: !current.merge_line })"
          >
            {{ t('merge') }}
          </n-button>
          <n-input-number
            :value="current.wrap_width || 0"
            size="tiny"
            :min="0"
            :max="1200"
            :step="10"
            :placeholder="t('width')"
            :title="t('width')"
            style="width: 76px"
            @update:value="(v: number | null) => patch({ wrap_width: v ?? 0 })"
          />
        </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import type { TextLayoutOverride } from '@/api/types';
import { useLayoutText } from '@/utils/cardLayoutMessages';
import type { Arrangement } from '@/utils/cardLayout';

const t = useLayoutText();
const arrangements: { action: Arrangement; label: string; path: string }[][] = [
  [
    { action: 'left', label: 'alignLeft', path: 'M1 1h1v14H1z M4 3h10v4H4z M4 9h6v4H4z' },
    { action: 'center', label: 'alignCenter', path: 'M7.5 1h1v14h-1z M2 3h12v4H2z M5 9h6v4H5z' },
    { action: 'right', label: 'alignRight', path: 'M14 1h1v14h-1z M2 3h10v4H2z M6 9h6v4H6z' },
  ],
  [
    { action: 'top', label: 'alignTop', path: 'M1 1h14v1H1z M3 4h4v10H3z M9 4h4v6H9z' },
    { action: 'middle', label: 'alignMiddle', path: 'M1 7.5h14v1H1z M3 2h4v12H3z M9 5h4v6H9z' },
    { action: 'bottom', label: 'alignBottom', path: 'M1 14h14v1H1z M3 2h4v10H3z M9 6h4v6H9z' },
  ],
  [
    { action: 'horizontal', label: 'horizontal', path: 'M1 1h1v14H1z M14 1h1v14h-1z M4 4h2v8H4z M8 4h4v8H8z' },
    { action: 'vertical', label: 'vertical', path: 'M1 1h14v1H1z M1 14h14v1H1z M4 4h8v2H4z M4 8h8v4H4z' },
  ],
];

interface Props {
  selectedIndices: number[];
  blockCount: number;
  snap: boolean;
  selectionLabel: string;
  selectionWidth: number;
  current: Partial<TextLayoutOverride>;
  overridesCount: number;
  isRendering?: boolean;
  canSyncOtherSide?: boolean;
  otherSideLabel?: string;
}

const props = defineProps<Props>();

const emit = defineEmits<{
  'arrange': [action: Arrangement];
  'toggle-snap': [];
  'nudge': [dx: number, dy: number];
  'patch': [changes: Partial<TextLayoutOverride>];
  'reset-current': [];
  'clear-all': [];
  'clear-selection': [];
  'sync-current-to-other': [];
  'sync-all-to-other': [];
}>();

const patch = (changes: Partial<TextLayoutOverride>) => {
  emit('patch', changes);
};

const stepField = (field: 'font_size_delta' | 'letter_spacing', delta: number, min: number, max: number) => {
  const cur = Number(props.current[field] || 0);
  const next = Math.max(min, Math.min(max, Number((cur + delta).toFixed(1))));
  patch({ [field]: next });
};

const nudgePos = (ddx: number, ddy: number) => {
  emit('nudge', ddx, ddy);
};

const toggleAlign = (mode: 'left' | 'center' | 'right') => {
  if (props.current.align === mode) {
    patch({ align: '' });
  } else {
    // Reset horizontal dx when applying one-click alignment so it lands cleanly on the region anchor
    patch({ align: mode, dx: 0 });
  }
};

const firstSelectedIdx = computed(() => (props.selectedIndices.length ? Math.min(...props.selectedIndices) : -1));

const hasBreakAtFirst = computed(() => {
  const arr = props.current.break_before || [];
  return firstSelectedIdx.value >= 0 && arr.includes(firstSelectedIdx.value);
});

const toggleBreakFirst = () => {
  if (firstSelectedIdx.value < 0) return;
  const arr = [...(props.current.break_before || [])];
  const pos = arr.indexOf(firstSelectedIdx.value);
  if (pos >= 0) {
    arr.splice(pos, 1);
  } else {
    arr.push(firstSelectedIdx.value);
  }
  patch({ break_before: arr });
};

const toggleFillWidth = () => {
  if ((props.current.fill_width || 0) > 0) {
    patch({ fill_width: 0 });
  } else {
    const target = Math.max(80, Math.round(props.selectionWidth * 1.18));
    patch({ fill_width: target });
  }
};
</script>

<style scoped>
.layout-toolbar {
  padding: 6px 10px;
  display: flex;
  flex-direction: column;
  gap: 5px;
  max-height: 38%;
  overflow: auto;
  container-type: inline-size;
  border-top: 1px solid var(--border, rgba(128, 128, 128, 0.2));
  background: var(--bg-2, rgba(248, 250, 252, 0.94));
  font-size: 12px;
  flex: none;
  min-height: 0;
}

.toolbar-hint {
  color: var(--fg-2);
}

.toolbar-header {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
}

@container (max-width: 840px) {
  .shortcut-tip { display: none; }
  .selection-title { max-width: 45%; }
}
.selection-title {
  font-weight: 600;
  max-width: 32%;
  min-width: min(120px, 100%);
  color: var(--fg-1, #0f172a);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.shortcut-tip {
  color: var(--fg-3, #94a3b8);
  font-size: 11px;
  margin-right: 4px;
}

.rendering-badge {
  color: #2563eb;
  font-size: 11px;
  font-weight: 600;
  margin-right: 4px;
}

.toolbar-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 8px;
}

.ctrl-group {
  display: inline-flex;
  max-width: 100%;
  flex-wrap: wrap;
  align-items: center;
  gap: 3px;
}

.ctrl-label {
  color: var(--fg-2, #64748b);
  white-space: nowrap;
  margin-right: 1px;
}
</style>
