<template>
  <n-modal
    v-model:show="visible"
    preset="card"
    style="width: min(840px, 95vw); max-height: 92dvh;"
    content-style="overflow-y: auto;"
    :title="modalTitle"
    :mask-closable="!running"
    :closable="!running"
    :close-on-esc="!running"
  >
    <div class="std-modal-body">
      <!-- Selection & Format Bar -->
      <div class="config-strip">
        <div class="config-meta">
          <n-tag size="small" type="info">{{ modeLabel }}</n-tag>
          <n-tag size="small">{{ activeCardCount }} {{ uiText('张卡牌', 'card(s)') }}</n-tag>
        </div>
        <div class="config-controls">
          <n-input
            v-model:value="packMeta.code"
            size="small"
            style="width: 150px;"
            :disabled="running"
            :placeholder="uiText('pack_code', 'pack_code')"
          />
          <n-select
            v-model:value="imageFormat"
            size="small"
            style="width: 100px;"
            :disabled="running"
            :options="formatOptions"
          />
          <n-select
            v-model:value="renderConcurrency"
            size="small"
            style="width: 105px;"
            :disabled="running"
            :options="concurrencyOptions"
          />
        </div>
      </div>

      <!-- Related Cards Hint (Single-card mode) -->
      <div v-if="mode === 'single' && relatedCards.length > 0" class="related-strip">
        <div class="related-header">
          <span>{{ uiText('检测到关联专属卡 / 弱点，可一并勾入本次导出或推送：', 'Related signature/weakness cards detected:') }}</span>
        </div>
        <div class="related-list">
          <n-checkbox
            v-for="rel in relatedCards"
            :key="rel.path"
            size="small"
            :disabled="running"
            :checked="includedRelatedPaths.includes(rel.path)"
            @update:checked="(checked: boolean) => toggleRelated(rel, checked)"
          >
            {{ rel.name }}
            <n-text depth="3" style="font-size: 11px;">({{ rel.type || rel.reason }})</n-text>
          </n-checkbox>
        </div>
      </div>

      <!-- Channel Tabs -->
      <n-tabs v-model:value="activeTab" type="segment" size="small">
        <!-- Local Standardized Export -->
        <n-tab-pane name="export" :tab="uiText('本地标准化导出', 'Local Export')">
          <div class="tab-panel">
            <div class="zip-hint">
              <code>&lt;pack_code&gt;/pack.json</code> ·
              <code>cards.json</code> ·
              <code>cards/&lt;code&gt;.{{ imageFormat }}</code>
              <span>({{ uiText('双面卡含', 'double-sided includes') }} <code>&lt;code&gt;b.{{ imageFormat }}</code>)</span>
            </div>
            <div class="action-row">
              <n-button
                v-if="queueItems.length === 1"
                :loading="running && runKind === 'single-files'"
                :disabled="running || inspecting || queueItems.length === 0"
                @click="startExportSingleFiles"
              >
                <template #icon><n-icon :component="StandardExportIcon" /></template>
                {{ uiText('导出单卡文件 (卡图 + JSON)', 'Export Files (Image + JSON)') }}
              </n-button>
              <n-button
                type="primary"
                :loading="running && runKind === 'zip'"
                :disabled="running || inspecting || queueItems.length === 0"
                @click="startExportZip"
              >
                <template #icon><n-icon :component="StandardExportIcon" /></template>
                {{ uiText(`打包为标准 ZIP (${queueItems.length} 张)`, `Export Standard ZIP (${queueItems.length})`) }}
              </n-button>
              <n-button v-if="running" type="warning" secondary @click="cancelRun">
                {{ uiText('取消', 'Cancel') }}
              </n-button>
            </div>
          </div>
        </n-tab-pane>

        <!-- Generic Multi-Target Push -->
        <n-tab-pane name="push" :tab="uiText('通用多目标推送', 'Multi-Target Push')">
          <div class="tab-panel">
            <PushTargetProfileManager
              :disabled="running"
              @update:active-profile="activeProfile = $event"
            />
            <div class="action-row">
              <n-button
                type="primary"
                :loading="running && runKind === 'push'"
                :disabled="running || inspecting || !activeProfile || queueItems.length === 0"
                @click="startPushAll"
              >
                <template #icon><n-icon :component="PushGatewayIcon" /></template>
                {{ uiText(`推送全部 (${queueItems.length} 张)`, `Push All (${queueItems.length})`) }}
              </n-button>
              <n-button
                v-if="failedItems.length > 0 && !running"
                secondary
                type="warning"
                :disabled="!activeProfile"
                @click="retryFailed"
              >
                <template #icon><n-icon :component="RetryLoopIcon" /></template>
                {{ uiText(`重试失败项 (${failedItems.length})`, `Retry Failed (${failedItems.length})`) }}
              </n-button>
              <n-button v-if="running" type="warning" secondary @click="cancelRun">
                {{ uiText('取消队列', 'Cancel Queue') }}
              </n-button>
            </div>
          </div>
        </n-tab-pane>
      </n-tabs>

      <!-- Progress -->
      <div v-if="running || completedCount > 0 || failedItems.length > 0" class="progress-block">
        <n-progress
          type="line"
          :percentage="progressPct"
          :status="running ? 'info' : failedItems.length > 0 ? 'warning' : 'success'"
          :show-indicator="true"
        />
        <span class="progress-label">
          {{ statusSummary }}
        </span>
      </div>

      <!-- Queue List -->
      <n-spin :show="inspecting">
        <div class="queue-list">
          <div v-if="queueItems.length === 0" class="queue-empty">
            {{ uiText('没有待处理的卡牌', 'No cards selected') }}
          </div>
          <div
            v-for="item in queueItems"
            :key="item.path"
            class="queue-row"
            :class="`is-${item.status}`"
          >
            <div class="queue-info">
              <strong class="queue-name">{{ item.name }}</strong>
              <code class="queue-code">{{ item.code }}</code>
              <n-tag v-if="item.doubleSided" size="tiny" type="info">{{ uiText('双面', '2-sided') }}</n-tag>
              <n-tag v-else size="tiny">{{ uiText('单面', '1-sided') }}</n-tag>
            </div>
            <div class="queue-right">
              <span v-if="item.message" class="queue-msg" :title="item.message">{{ item.message }}</span>
              <n-tag size="tiny" :type="statusTagType(item.status)">
                {{ statusText(item) }}
              </n-tag>
              <n-button
                v-if="item.status === 'error' && activeTab === 'push' && !running"
                size="tiny"
                quaternary
                type="warning"
                :disabled="!activeProfile"
                @click="retrySingle(item)"
              >
                <template #icon><n-icon :component="RetryLoopIcon" /></template>
                {{ uiText('重试', 'Retry') }}
              </n-button>
            </div>
          </div>
        </div>
      </n-spin>
    </div>
  </n-modal>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue';
import { useMessage } from 'naive-ui';
import { uiText } from '@/locales';
import {
  inspectStandardSelection,
  pushCardToTarget,
  renderStandardCard,
  runThrottledQueue,
} from '@/api/standard-push-service';
import {
  buildStandardExportZip,
  downloadDataUrl,
  safeArchiveSegment,
  triggerBrowserDownload,
} from '@/utils/zipBuilder';
import type {
  ImageExportFormat,
  PushQueueItem,
  PushTargetProfile,
  RelatedCardHint,
  SelectionMode,
  StandardPackMeta,
  StandardRenderedCard,
} from '@/types/standard-export';
import PushTargetProfileManager from './PushTargetProfileManager.vue';
import { PushGatewayIcon, RetryLoopIcon, StandardExportIcon } from './icons/StandardExportIcons';

const props = withDefaults(
  defineProps<{
    show: boolean;
    mode: SelectionMode;
    cardPaths: string[];
    singleCardData?: Record<string, any> | null;
    packagePath?: string | null;
    initialTab?: 'export' | 'push';
  }>(),
  {
    singleCardData: null,
    packagePath: null,
    initialTab: 'export',
  }
);

const emit = defineEmits<{
  'update:show': [value: boolean];
}>();

const visible = computed({
  get: () => props.show,
  set: (v) => emit('update:show', v),
});

const message = useMessage();
const activeTab = ref<'export' | 'push'>(props.initialTab);
const imageFormat = ref<ImageExportFormat>('webp');
const renderConcurrency = ref<1 | 2>(1);
const inspecting = ref(false);
const running = ref(false);
const runKind = ref<'zip' | 'single-files' | 'push' | null>(null);
const packMeta = ref<StandardPackMeta>({ code: 'custom-pack', name: 'custom-pack', description: '' });
const queueItems = ref<PushQueueItem[]>([]);
const relatedCards = ref<RelatedCardHint[]>([]);
const includedRelatedPaths = ref<string[]>([]);
const activeProfile = ref<PushTargetProfile | null>(null);

let activeAbort: AbortController | null = null;

const formatOptions = [
  { label: 'WebP', value: 'webp' },
  { label: 'PNG', value: 'png' },
];
const concurrencyOptions = computed(() => [
  { label: uiText('串行 1', 'Serial 1'), value: 1 },
  { label: uiText('并发 2', 'Parallel 2'), value: 2 },
]);

const modeLabel = computed(() => {
  if (props.mode === 'package') return uiText('内容包整包', 'Content Pack');
  if (props.mode === 'multi') return uiText('批量多选', 'Multi-Select');
  return uiText('单张卡牌', 'Single Card');
});

const modalTitle = computed(() =>
  activeTab.value === 'push'
    ? uiText('标准化导出与通用推送 · 推送', 'Standard Export & Push')
    : uiText('标准化导出与通用推送', 'Standard Export & Push')
);

const activeCardCount = computed(() => queueItems.value.length);
const completedCount = computed(() => queueItems.value.filter((i) => i.status === 'success').length);
const failedItems = computed(() => queueItems.value.filter((i) => i.status === 'error'));
const progressPct = computed(() => {
  if (!queueItems.value.length) return 0;
  const done = queueItems.value.filter((i) =>
    i.status === 'success' || i.status === 'error' || i.status === 'cancelled'
  ).length;
  return Math.round((done / queueItems.value.length) * 100);
});

const statusSummary = computed(() => {
  const total = queueItems.value.length;
  const ok = completedCount.value;
  const err = failedItems.value.length;
  if (running.value) {
    return uiText(`处理中… ${ok}/${total} 成功${err ? `，${err} 失败` : ''}`, `Running… ${ok}/${total} ok${err ? `, ${err} failed` : ''}`);
  }
  return uiText(`已完成：${ok}/${total} 成功${err ? `，${err} 失败` : ''}`, `Done: ${ok}/${total} ok${err ? `, ${err} failed` : ''}`);
});

function statusTagType(status: PushQueueItem['status']) {
  if (status === 'success') return 'success';
  if (status === 'error') return 'error';
  if (status === 'rendering' || status === 'pushing') return 'info';
  if (status === 'cancelled') return 'warning';
  return 'default';
}

function statusText(item: PushQueueItem): string {
  switch (item.status) {
    case 'rendering': return uiText('渲染中', 'Rendering');
    case 'pushing': return uiText('推送中', 'Pushing');
    case 'success': return item.httpStatus ? `OK ${item.httpStatus}` : uiText('成功', 'Done');
    case 'error': return item.httpStatus ? `HTTP ${item.httpStatus}` : uiText('失败', 'Failed');
    case 'cancelled': return uiText('已取消', 'Cancelled');
    default: return uiText('待处理', 'Pending');
  }
}

watch(
  () => props.show,
  (show) => {
    if (show) {
      activeTab.value = props.initialTab || 'export';
      includedRelatedPaths.value = [];
      void loadInspection();
    } else if (activeAbort) {
      activeAbort.abort();
      activeAbort = null;
    }
  }
);

async function loadInspection() {
  inspecting.value = true;
  queueItems.value = [];
  relatedCards.value = [];
  try {
    const result = await inspectStandardSelection({
      card_paths: props.mode === 'package' ? undefined : props.cardPaths,
      package_path: props.packagePath || undefined,
      card_data: props.mode === 'single' ? props.singleCardData : undefined,
    });
    packMeta.value = { ...result.pack };
    queueItems.value = result.cards.map((c) => ({
      path: c.path,
      name: c.name,
      type: c.type,
      code: c.code,
      position: c.position,
      doubleSided: c.double_sided,
      status: c.error ? 'error' : 'pending',
      message: c.error || '',
    }));
    relatedCards.value = result.related_cards || [];
  } catch (err: any) {
    message.error(err?.message || uiText('读取卡牌清单失败', 'Failed to inspect cards'));
  } finally {
    inspecting.value = false;
  }
}

function toggleRelated(rel: RelatedCardHint, checked: boolean) {
  if (checked) {
    if (!includedRelatedPaths.value.includes(rel.path)) {
      includedRelatedPaths.value.push(rel.path);
    }
    if (!queueItems.value.some((q) => q.path === rel.path)) {
      queueItems.value.push({
        path: rel.path,
        name: rel.name,
        type: rel.type,
        code: safeArchiveSegment(rel.name),
        position: queueItems.value.length + 1,
        doubleSided: false,
        status: 'pending',
      });
    }
  } else {
    includedRelatedPaths.value = includedRelatedPaths.value.filter((p) => p !== rel.path);
    queueItems.value = queueItems.value.filter((q) => q.path !== rel.path);
  }
}

function isPrimaryDraft(item: PushQueueItem): boolean {
  return props.mode === 'single' && (props.cardPaths[0] || '').replace(/\\/g, '/') === item.path && !!props.singleCardData;
}

const renderKeys = new WeakMap<PushQueueItem, string>();

async function ensureRendered(item: PushQueueItem, signal: AbortSignal): Promise<StandardRenderedCard> {
  const payload = {
    card_path: item.path,
    card_data: isPrimaryDraft(item) ? props.singleCardData : undefined,
    package_path: props.packagePath || undefined,
    image_format: imageFormat.value,
    quality: 92,
    position: item.position,
    pack_code: packMeta.value.code,
  };
  const key = JSON.stringify(payload);
  if (item.rendered && renderKeys.get(item) === key) {
    return item.rendered;
  }
  const rendered = await renderStandardCard(payload, signal);
  if (!rendered.images.front || !rendered.filenames.front ||
      ((rendered.double_sided || rendered.card.back_link || rendered.card.linked_card) &&
       (!rendered.images.back || !rendered.filenames.back))) {
    throw new Error(uiText('卡图缺少必要卡面', 'A required card face is missing'));
  }
  item.rendered = rendered;
  renderKeys.set(item, key);
  item.code = rendered.code;
  item.doubleSided = rendered.double_sided;
  return rendered;
}

function cancelRun() {
  activeAbort?.abort();
}

async function startExportSingleFiles() {
  const item = queueItems.value[0];
  if (!item || running.value) return;
  activeAbort = new AbortController();
  running.value = true;
  runKind.value = 'single-files';
  item.status = 'rendering';
  item.message = '';
  try {
    const rendered = await ensureRendered(item, activeAbort.signal);
    const stem = safeArchiveSegment(rendered.code);
    const jsonBlob = new Blob([JSON.stringify(rendered.cards, null, 2)], { type: 'application/json' });
    triggerBrowserDownload(jsonBlob, `${stem}.json`);
    downloadDataUrl(rendered.images.front, rendered.filenames.front);
    if (rendered.images.back && rendered.filenames.back) {
      downloadDataUrl(rendered.images.back, rendered.filenames.back);
    }
    item.status = 'success';
    item.message = uiText('已下载卡图与 JSON', 'Downloaded image(s) & JSON');
    message.success(uiText('单卡标准化导出完成', 'Single card exported'));
  } catch (err: any) {
    if (err?.name === 'AbortError') {
      item.status = 'cancelled';
    } else {
      item.status = 'error';
      item.message = err?.message || 'Export failed';
      message.error(item.message || 'Export failed');
    }
  } finally {
    running.value = false;
    runKind.value = null;
    activeAbort = null;
  }
}

async function startExportZip() {
  if (!queueItems.value.length || running.value) return;
  activeAbort = new AbortController();
  running.value = true;
  runKind.value = 'zip';
  const renderedList: StandardRenderedCard[] = [];

  for (const item of queueItems.value) {
    item.status = 'pending';
    item.message = '';
    item.httpStatus = undefined;
  }

  try {
    await runThrottledQueue(
      queueItems.value,
      renderConcurrency.value,
      async (item, idx, signal) => {
        renderedList[idx] = await ensureRendered(item, signal);
      },
      activeAbort.signal,
      {
        onStart: (item) => { item.status = 'rendering'; },
        onSuccess: (item) => {
          item.status = 'success';
          item.message = item.doubleSided ? uiText('正反面已渲染', 'Front & back ready') : uiText('已渲染', 'Ready');
        },
        onError: (item, _idx, err: any) => {
          item.status = 'error';
          item.message = err?.message || 'Render failed';
        },
        onCancel: (item) => { item.status = 'cancelled'; },
      }
    );

    if (activeAbort.signal.aborted) return;
    if (queueItems.value.some(item => item.status !== 'success')) {
      message.error(uiText('部分卡牌渲染失败，未生成 ZIP。请检查失败项后重新打包。', 'Some cards failed to render. Check the failed cards and retry the ZIP export.'));
      return;
    }
    const { blob, filename } = buildStandardExportZip(packMeta.value, renderedList);
    triggerBrowserDownload(blob, filename);
    message.success(uiText(`已生成并下载 ${filename}`, `Downloaded ${filename}`));
  } catch (err: any) {
    message.error(err?.message || uiText('生成 ZIP 失败', 'ZIP export failed'));
  } finally {
    running.value = false;
    runKind.value = null;
    activeAbort = null;
  }
}

async function pushItems(targets: PushQueueItem[]) {
  const profile = activeProfile.value;
  if (!profile || !targets.length || running.value) return;
  activeAbort = new AbortController();
  running.value = true;
  runKind.value = 'push';

  for (const item of targets) {
    item.status = 'pending';
    item.httpStatus = undefined;
    item.message = '';
  }

  try {
    const effectiveConcurrency = Math.min(renderConcurrency.value, profile.concurrency || 1);
    await runThrottledQueue(
      targets,
      effectiveConcurrency,
      async (item, _idx, signal) => {
        item.status = 'rendering';
        const rendered = await ensureRendered(item, signal);
        item.status = 'pushing';
        const resp = await pushCardToTarget(profile, packMeta.value, rendered, signal);
        item.httpStatus = resp.status || undefined;
        if (!resp.ok) {
          throw new Error(resp.summary || `HTTP ${resp.status}`);
        }
        item.message = resp.summary || uiText('推送成功', 'Pushed');
      },
      activeAbort.signal,
      {
        onSuccess: (item) => { item.status = 'success'; },
        onError: (item, _idx, err: any) => {
          item.status = 'error';
          item.message = err?.message || 'Push failed';
        },
        onCancel: (item) => { item.status = 'cancelled'; },
      }
    );
    const failed = targets.filter((i) => i.status === 'error').length;
    if (!activeAbort.signal.aborted) {
      if (failed === 0) message.success(uiText(`已成功推送 ${targets.length} 张卡牌`, `Pushed ${targets.length} card(s)`));
      else message.warning(uiText(`推送结束：${failed} 张失败，可单独重试`, `Done: ${failed} failed; retry available`));
    }
  } finally {
    running.value = false;
    runKind.value = null;
    activeAbort = null;
  }
}

function startPushAll() {
  void pushItems(queueItems.value);
}

function retryFailed() {
  void pushItems(failedItems.value);
}

function retrySingle(item: PushQueueItem) {
  void pushItems([item]);
}
</script>

<style scoped>
.std-modal-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.config-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding: 8px 10px;
  background: var(--bg-3);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
}

.config-meta,
.config-controls {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.related-strip {
  padding: 8px 12px;
  border-radius: var(--r-sm);
  border: 1px solid var(--blue-line, var(--line-2));
  background: var(--blue-bg, var(--bg-3));
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.related-header {
  font-size: 12px;
  color: var(--fg);
}

.related-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
}

.tab-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-top: 8px;
}

.zip-hint {
  font-size: 12px;
  color: var(--fg-2);
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.zip-hint code {
  padding: 1px 5px;
  border-radius: 3px;
  background: var(--bg-3);
  border: 1px solid var(--line);
}

.action-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.progress-block {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.progress-label {
  font-size: 12px;
  color: var(--fg-2);
}

.queue-list {
  max-height: 290px;
  overflow-y: auto;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--bg-2);
}

.queue-empty {
  padding: 20px;
  text-align: center;
  font-size: 13px;
  color: var(--fg-3);
}

.queue-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--line);
  font-size: 13px;
}

.queue-row:last-child {
  border-bottom: none;
}

.queue-info,
.queue-right {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.queue-name {
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 240px;
}

.queue-code {
  font-size: 11px;
  color: var(--fg-2);
  background: var(--bg-3);
  padding: 1px 5px;
  border-radius: 3px;
}

.queue-msg {
  font-size: 12px;
  color: var(--fg-3);
  max-width: 200px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.queue-row.is-error .queue-msg {
  color: var(--red, #e5534b);
}
</style>
