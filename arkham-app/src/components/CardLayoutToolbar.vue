<template>
  <div class="layout-toolbar">
    <div v-if="!selectedIndices.length" class="toolbar-hint">
      <span>
        左键<b>单击文字块</b>或<b>拖拽框选</b>任意文字；<b>中键</b>（或 <b>空格+左键</b>）拖动画布，滚轮缩放
      </span>
      <n-space v-if="overridesCount > 0" :size="4" align="center">
        <n-button
          v-if="canSyncOtherSide"
          size="tiny"
          secondary
          type="primary"
          :title="`将当前面全部 ${overridesCount} 项排版微调按文本栏同步到${otherSideLabel}`"
          @click="$emit('sync-all-to-other')"
        >
          全部同步到{{ otherSideLabel }} ({{ overridesCount }})
        </n-button>
        <n-button size="tiny" quaternary type="error" @click="$emit('clear-all')">
          清空全部微调 ({{ overridesCount }})
        </n-button>
      </n-space>
    </div>

    <div v-else class="toolbar-active">
      <div class="toolbar-header">
        <span class="selection-title" :title="selectionLabel">
          {{ selectionLabel || '已选文字' }}（{{ selectedIndices.length }}字）
        </span>
        <n-space :size="4" align="center">
          <span v-if="isRendering" class="rendering-badge">重绘中…</span>
          <span v-else class="shortcut-tip">中键拖画布 · 方向键微移</span>
          <n-button
            v-if="canSyncOtherSide"
            size="tiny"
            secondary
            type="primary"
            :title="`将当前选中文本栏的排版微调同步到${otherSideLabel}对应文本栏`"
            @click="$emit('sync-current-to-other')"
          >
            同步到{{ otherSideLabel }}
          </n-button>
          <n-button
            v-if="canSyncOtherSide && overridesCount > 1"
            size="tiny"
            quaternary
            type="primary"
            :title="`将当前面全部 ${overridesCount} 项排版微调按文本栏同步到${otherSideLabel}`"
            @click="$emit('sync-all-to-other')"
          >
            全部同步
          </n-button>
          <n-button size="tiny" secondary @click="$emit('reset-current')">重置此项</n-button>
          <n-button v-if="overridesCount > 0" size="tiny" quaternary type="error" @click="$emit('clear-all')">
            清空全部
          </n-button>
          <n-button size="tiny" quaternary @click="$emit('clear-selection')">取消选中</n-button>
        </n-space>
      </div>

      <div class="toolbar-controls">
        <!-- 一键区域对齐 -->
        <div class="ctrl-group">
          <span class="ctrl-label">对齐</span>
          <n-button-group size="tiny">
            <n-button
              :type="current.align === 'left' ? 'primary' : 'default'"
              secondary
              title="在所属文本框内左对齐"
              @click="toggleAlign('left')"
            >左</n-button>
            <n-button
              :type="current.align === 'center' ? 'primary' : 'default'"
              secondary
              title="在所属卡名栏/文本框内一键水平居中"
              @click="toggleAlign('center')"
            >区域居中</n-button>
            <n-button
              :type="current.align === 'right' ? 'primary' : 'default'"
              secondary
              title="在所属文本框内右对齐"
              @click="toggleAlign('right')"
            >右</n-button>
          </n-button-group>
        </div>

        <!-- 字号（流式重排 + 智能推挤） -->
        <div class="ctrl-group">
          <span class="ctrl-label">字号</span>
          <n-button size="tiny" secondary title="减小字号 (-1)" @click="stepField('font_size_delta', -1, -30, 40)">A-</n-button>
          <n-input-number
            :value="current.font_size_delta || 0"
            size="tiny"
            :show-button="false"
            :min="-30"
            :max="40"
            :step="1"
            style="width: 44px"
            @update:value="(v) => patch({ font_size_delta: v ?? 0 })"
          />
          <n-button size="tiny" secondary title="增大字号 (+1，自动重排防重叠)" @click="stepField('font_size_delta', 1, -30, 40)">A+</n-button>
        </div>

        <!-- 位置微移 -->
        <div class="ctrl-group">
          <span class="ctrl-label">位置</span>
          <n-button-group size="tiny">
            <n-button secondary title="左移 1px" @click="nudgePos(-1, 0)">←</n-button>
            <n-button secondary title="上移 1px" @click="nudgePos(0, -1)">↑</n-button>
            <n-button secondary title="下移 1px" @click="nudgePos(0, 1)">↓</n-button>
            <n-button secondary title="右移 1px" @click="nudgePos(1, 0)">→</n-button>
          </n-button-group>
          <n-input-number
            :value="current.dx || 0"
            size="tiny"
            :show-button="false"
            :step="1"
            placeholder="X"
            title="水平偏移 X (px)"
            style="width: 46px"
            @update:value="(v) => patch({ dx: v ?? 0 })"
          />
          <n-input-number
            :value="current.dy || 0"
            size="tiny"
            :show-button="false"
            :step="1"
            placeholder="Y"
            title="垂直偏移 Y (px)"
            style="width: 46px"
            @update:value="(v) => patch({ dy: v ?? 0 })"
          />
        </div>

        <!-- 字距 / 填补空白 -->
        <div class="ctrl-group">
          <span class="ctrl-label">字距</span>
          <n-button size="tiny" secondary title="收紧字距 (-1)" @click="stepField('letter_spacing', -1, -20, 40)">-</n-button>
          <n-input-number
            :value="current.letter_spacing || 0"
            size="tiny"
            :show-button="false"
            :min="-20"
            :max="40"
            :step="0.5"
            style="width: 44px"
            @update:value="(v) => patch({ letter_spacing: v ?? 0 })"
          />
          <n-button size="tiny" secondary title="拉宽字距 (+1)" @click="stepField('letter_spacing', 1, -20, 40)">+</n-button>
          <n-button
            size="tiny"
            :type="(current.fill_width || 0) > 0 ? 'primary' : 'default'"
            secondary
            title="均匀拉开字距，填补当前区域空白"
            @click="toggleFillWidth"
          >
            填满空白
          </n-button>
        </div>

        <!-- 行距 -->
        <div class="ctrl-group">
          <span class="ctrl-label">行距</span>
          <n-input-number
            :value="current.line_height_delta || 0"
            size="tiny"
            :min="-20"
            :max="40"
            :step="1"
            style="width: 66px"
            @update:value="(v) => patch({ line_height_delta: v ?? 0 })"
          />
        </div>

        <!-- 换行控制 -->
        <div class="ctrl-group">
          <span class="ctrl-label">换行</span>
          <n-button
            size="tiny"
            :type="hasBreakAtFirst ? 'primary' : 'default'"
            secondary
            title="在选区第一个字之前强制换行"
            @click="toggleBreakFirst"
          >
            首字换行
          </n-button>
          <n-button
            size="tiny"
            :type="current.merge_line ? 'primary' : 'default'"
            secondary
            title="将选区内多行合并为一行"
            @click="patch({ merge_line: !current.merge_line })"
          >
            合并一行
          </n-button>
          <n-input-number
            :value="current.wrap_width || 0"
            size="tiny"
            :min="0"
            :max="1200"
            :step="10"
            placeholder="折行宽"
            title="自动折行宽度（0为不限制，单位px）"
            style="width: 76px"
            @update:value="(v) => patch({ wrap_width: v ?? 0 })"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import type { TextLayoutOverride } from '@/api/types';

interface Props {
  selectedIndices: number[];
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
  patch({
    dx: Math.round(Number(props.current.dx || 0) + ddx),
    dy: Math.round(Number(props.current.dy || 0) + ddy),
  });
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
  padding: 8px 10px;
  border-top: 1px solid var(--border, rgba(128, 128, 128, 0.2));
  background: var(--bg-2, rgba(248, 250, 252, 0.94));
  font-size: 12px;
  flex: none;
}

.toolbar-hint {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--fg-2, #64748b);
  flex-wrap: wrap;
}

.toolbar-active {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.toolbar-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.selection-title {
  font-weight: 600;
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
  gap: 6px 10px;
}

.ctrl-group {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.ctrl-label {
  color: var(--fg-2, #64748b);
  white-space: nowrap;
  margin-right: 1px;
}
</style>
