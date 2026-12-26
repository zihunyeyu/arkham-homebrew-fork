<template>
  <n-modal :show="true" preset="card" style="width:min(1000px,96vw)"
    :title="tr('词汇库', 'Glossary')" :closable="!saving" :close-on-esc="!saving"
    :mask-closable="!saving" @update:show="!$event && emit('close')">
    <section class="glossary">
      <div class="bar">
        <n-radio-group class="scope" :value="scope" :disabled="loading || saving || !!editor || !!staged"
          size="small" @update:value="changeScope">
          <n-radio-button value="workspace">{{ tt('workspace') }}</n-radio-button>
          <n-radio-button value="global">{{ tt('global') }}</n-radio-button>
        </n-radio-group>
        <small>{{ tt('priority') }} · {{ tt('workspace') }} › {{ tt('global') }} › {{ tt('config') }} › {{ tt('builtin') }}</small>
        <label>
          {{ tr('特性输入预测', 'Suggest traits') }}
          <n-switch size="small" v-model:value="predictionEnabled" :aria-label="tr('特性输入预测', 'Suggest traits')" />
        </label>
      </div>
      <n-alert v-if="revisionStale || error" :type="revisionStale ? 'warning' : 'error'" :show-icon="false">
        <div v-if="revisionStale">{{ tt('stale') }}</div>
        <div v-if="error">{{ error }}</div>
        <n-button class="reload" size="small" :type="revisionStale ? 'primary' : 'default'"
          :loading="loading" :disabled="loading || saving || !isCurrent()" @click="reload">{{ tt('reload') }}</n-button>
      </n-alert>
      <n-alert v-else-if="reviewRefreshed" type="info">{{ tt('glossaryRefreshed') }}</n-alert>
      <template v-if="editor">
        <div class="bar">
          <strong>{{ editor.id ? tt('edit') : tt('add') }}</strong>
          <n-select class="category" v-model:value="editor.category" :options="options.slice(1)"
            :aria-label="tr('词汇分类', 'Category')" :disabled="!!editor.id || saving" />
          <code v-if="editor.id">{{ editor.id }}</code>
        </div>
        <small>{{ tt('inherit') }}</small>
        <div class="translations">
          <label v-for="lang in columns" :key="lang.code">
            <span>{{ lang.name }} · {{ lang.code }}</span>
            <n-input v-model:value="editor.texts[lang.code]" :disabled="saving" :maxlength="120"
              :placeholder="inherited?.texts[lang.code] || '—'" :input-props="{ 'aria-label': lang.code }" />
            <small v-if="reviewRefreshed && editor.id && editor.texts[lang.code] !== undefined &&
              currentTerm?.texts[lang.code] !== editor.texts[lang.code]">
              {{ tt('glossaryCurrent') }} · {{ currentTerm?.texts[lang.code] || '—' }}
            </small>
          </label>
        </div>
        <n-alert v-if="conflict" type="warning">{{ conflict }}</n-alert>
        <div class="tools">
          <n-button size="small" :disabled="saving" @click="cancel">{{ tr('取消', 'Cancel') }}</n-button>
          <n-button type="primary" size="small" :loading="saving" :disabled="mutationBlocked || !editedEntry || !!conflict"
            @click="saveEdit">{{ tt('save') }}</n-button>
        </div>
      </template>
      <template v-else>
        <div class="bar">
          <n-input v-model:value="query" class="search" clearable :placeholder="tr('搜索各语言词汇或 ID', 'Search all languages or IDs')">
            <template #prefix><n-icon :component="SearchOutline" /></template>
          </n-input>
          <n-select class="category" v-model:value="category" :options="options" :aria-label="tr('词汇分类', 'Category')" />
          <n-select class="language" v-model:value="language" :options="languageOptions" :aria-label="tt('all')" />
          <n-checkbox class="missing" v-model:checked="missing" :disabled="!language">{{ tt('missing') }}</n-checkbox>
          <n-checkbox v-model:checked="onlyCustom">{{ tt('custom') }}</n-checkbox>
          <n-button type="primary" size="small" :disabled="busy || !!staged" @click="editTerm()">{{ tt('add') }}</n-button>
        </div>
        <div class="results">
          <table>
            <thead>
              <tr>
                <th scope="col">{{ tr('分类', 'Category') }}</th>
                <th v-for="lang in columns" :key="lang.code" scope="col">{{ lang.name }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="entry in rows" :key="entry.id" :data-id="entry.id">
                <td>
                  <div class="actions">
                    <span class="tag">{{ labels[entry.category] }}</span>
                    <n-button class="edit-term" text size="small" type="primary" :disabled="busy || !!staged"
                      @click="editTerm(entry)">{{ tt('edit') }}</n-button>
                    <n-popconfirm v-if="overrides.has(entry.id)" @positive-click="remove(entry.id)">
                      <template #trigger>
                        <n-button text size="small" type="error" :disabled="mutationBlocked || !!staged">{{ tt('remove') }}</n-button>
                      </template>
                      {{ tt('confirmRemove') }} {{ entry.id }}
                    </n-popconfirm>
                  </div>
                  <small>{{ entry.id }}</small>
                </td>
                <td v-for="lang in columns" :key="lang.code" :class="{ active: language === lang.code }">
                  {{ entry.texts[lang.code] || '—' }}
                  <small v-if="sourceOf(entry.id, lang.code)" class="origin">{{ sourceOf(entry.id, lang.code) }}</small>
                </td>
              </tr>
            </tbody>
          </table>
          <p v-if="!rows.length">{{ tr('没有匹配的词条', 'No matching entries') }}</p>
        </div>
        <div class="bar footer">
          <span>{{ filtered.length }} {{ tr('条', 'entries') }}</span>
          <n-pagination v-if="filtered.length > limit" simple size="small" v-model:page="page"
            :item-count="filtered.length" :page-size="limit" />
          <div class="tools">
            <input hidden ref="fileInput" type="file" accept=".json,application/json" @change="stageFile" />
            <n-button size="small" :disabled="mutationBlocked || !!staged" @click="fileInput?.click()">
              <template #icon><n-icon :component="CloudUploadOutline" /></template>
              {{ tr('导入 JSON', 'Import JSON') }}
            </n-button>
            <n-button size="small" :disabled="busy || !overrides.size" @click="download(true)">{{ tt('exportCustom') }}</n-button>
            <n-button size="small" :disabled="busy" @click="download(false)">
              <template #icon><n-icon :component="DownloadOutline" /></template>
              {{ tr('导出全部', 'Export all') }}
            </n-button>
          </div>
        </div>
        <n-alert v-if="staged" :type="conflict ? 'warning' : 'info'" :show-icon="false">
          {{ tt(scope) }} · {{ tr('即将导入', 'Import') }} {{ staged.length }} · {{ tt('updated') }} {{ existingCount }}
          · {{ tt('importInfo') }}
          <div v-if="conflict">{{ conflict }}</div>
          <div class="tools confirm">
            <n-button size="small" :disabled="saving" @click="cancel">{{ tr('取消', 'Cancel') }}</n-button>
            <n-button size="small" type="primary" :loading="saving" :disabled="mutationBlocked || !!conflict" @click="commit(changes)">
              {{ tr('确认导入', 'Confirm import') }}
            </n-button>
          </div>
        </n-alert>
        <details v-else>
          <summary>{{ tr('查看导入格式', 'Import format') }}</summary>
          <code>[{"id":"trait:item","category":"trait","texts":{"zh":"道具","en":"Item"}}]</code>
          <code>trait · class · type · keyword · action · icon</code>
        </details>
      </template>
    </section>
  </n-modal>
</template>

<script setup lang="ts">
import { uiText } from '@/locales';
import { toolText as tt } from '@/locales/translationTools';
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
import { useMessage } from 'naive-ui';
import { CloudUploadOutline, DownloadOutline, SearchOutline } from '@vicons/ionicons5';
import { currentWorkspaceBinding } from '@/api/workspace-request';
import { filterGlossary, mergeGlossary, glossaryConflict, type GlossaryEntry } from '@/utils/glossary';
import {
  readGlossary, saveGlossary, predictionEnabled, entries as localEntries, type GlossaryScope, type GlossarySnapshot,
} from '@/utils/useGlossary';

const props = defineProps<{ languages: { name: string; code: string }[] }>();
const emit = defineEmits<{ close: [] }>();
const message = useMessage();
const tr = uiText;
const binding = currentWorkspaceBinding();
let mounted = true;
onBeforeUnmount(() => { mounted = false; });
function isCurrent() { return mounted && binding === currentWorkspaceBinding(); }
const scope = ref<GlossaryScope>('workspace');
const data = shallowRef<GlossarySnapshot>();
const loading = ref(false);
const saving = ref(false);
const error = ref('');
const revisionStale = ref(false);
const reviewRefreshed = ref(false);
const editor = ref<GlossaryEntry>();
let editorBase: GlossaryEntry['texts'] = {};
const staged = shallowRef<GlossaryEntry[] | null>(null);
const busy = computed(() => loading.value || saving.value || !data.value || !isCurrent());
const mutationBlocked = computed(() => busy.value || revisionStale.value);
const entries = computed(() => data.value?.entries ?? localEntries.value);
const currentTerm = computed(() => entries.value.find(entry => entry.id === editor.value?.id));
const overrides = computed(() => new Map(data.value?.overrides.map(entry => [entry.id, entry])));
const query = ref('');
const category = ref('');
const language = ref('');
const missing = ref(false);
const onlyCustom = ref(false);
const labels = computed(() => ({
  trait: tr('特性', 'Trait'), class: tr('职阶', 'Class'),
  type: tr('卡牌类型', 'Card type'), keyword: tr('关键词', 'Keyword'),
  action: tt('action'), icon: tt('icon'),
}));
const options = computed(() => [
  { label: tr('全部分类', 'All categories'), value: '' },
  ...Object.entries(labels.value).map(([value, label]) => ({ label, value })),
]);
const columns = computed(() => {
  const names = new Map(props.languages.map(lang => [lang.code, lang.name]));
  const codes = new Set(['zh', 'en', 'zh-CHT', 'pl', 'ru', 'ja', ...names.keys()]);
  for (const entry of entries.value) {
    for (const code of Object.keys(entry.texts)) codes.add(code);
  }
  return [...codes].map(code => ({ code, name: names.get(code) || code }));
});
const languageOptions = computed(() => [
  { label: tt('all'), value: '' },
  ...columns.value.map(lang => ({ label: lang.name, value: lang.code })),
]);
const limit = 40;
const page = ref(1);
const filtered = computed(() => {
  const list = onlyCustom.value ? entries.value.filter(entry => overrides.value.has(entry.id)) : entries.value;
  return filterGlossary(list, query.value, category.value, language.value, !!language.value && missing.value);
});
const rows = computed(() => filtered.value.slice((page.value - 1) * limit, page.value * limit));
watch(filtered, () => { page.value = 1; });
watch(language, value => { if (!value) missing.value = false; });

function sourceOf(id: string, language: string) {
  const source = data.value?.sources?.[id]?.[language];
  return source ? tt(source) : '';
}
async function reload() {
  if (!isCurrent() || loading.value || saving.value) return;
  loading.value = true;
  error.value = '';
  try {
    const snapshot = await readGlossary(binding, scope.value);
    if (!isCurrent()) return;
    const draft = editor.value;
    if (draft?.id) {
      const latest = snapshot.overrides.find(entry => entry.id === draft.id)?.texts ?? {};
      const refreshed = { ...latest };
      for (const [code, text] of Object.entries(draft.texts)) {
        if (text.trim() !== (editorBase[code] ?? '')) refreshed[code] = text;
      }
      editorBase = latest;
      draft.texts = refreshed;
    }
    data.value = snapshot;
    if (revisionStale.value) reviewRefreshed.value = !!(draft || staged.value);
    revisionStale.value = false;
  } catch (e) {
    if (!isCurrent()) return;
    reportFailure(e);
  } finally {
    loading.value = false;
  }
}
function changeScope(value: GlossaryScope) {
  if (!isCurrent() || value === scope.value || loading.value || saving.value || editor.value || staged.value) return;
  scope.value = value;
  data.value = undefined;
  revisionStale.value = false;
  reviewRefreshed.value = false;
  void reload();
}
void reload();

const fileInput = ref<HTMLInputElement>();
const inherited = computed(() => data.value?.base.find(entry => entry.id === editor.value?.id));
const editedEntry = computed(() => {
  if (!editor.value) return;
  const texts = Object.fromEntries(Object.entries(editor.value.texts)
    .map(([code, text]) => [code, text.trim()]).filter(([, text]) => text));
  if (Object.keys(texts).length) return { ...editor.value, texts };
});
const changes = computed(() => {
  const existing = data.value?.overrides ?? [];
  if (staged.value) return mergeGlossary(existing, staged.value);
  if (!editedEntry.value) return existing;
  return [...existing.filter(entry => entry.id !== editedEntry.value?.id), editedEntry.value];
});
const existingCount = computed(() => {
  const ids = new Set(entries.value.map(entry => entry.id));
  return staged.value?.filter(entry => ids.has(entry.id)).length ?? 0;
});
const conflict = computed(() => {
  if (!data.value || (!staged.value && !editedEntry.value)) return '';
  const changed = staged.value || [editedEntry.value!];
  const merged = mergeGlossary(data.value.base, changes.value);
  const problem = glossaryConflict(entries.value, merged, changed);
  return problem ? [tt('collision'), problem.language, problem.text, ...problem.ids].join(' · ') : '';
});
function editTerm(entry?: GlossaryEntry) {
  error.value = '';
  editorBase = overrides.value.get(entry?.id || '')?.texts ?? {};
  editor.value = {
    id: entry?.id || '',
    category: entry?.category || (category.value as GlossaryEntry['category']) || 'trait',
    texts: { ...editorBase },
  };
}
function cancel() {
  editor.value = undefined;
  editorBase = {};
  staged.value = null;
  error.value = '';
  reviewRefreshed.value = false;
}
function reportFailure(e: unknown) {
  const failure = e as Error & { reason?: string };
  if (failure.reason === 'workspace_changed') {
    data.value = undefined;
    revisionStale.value = false;
    reviewRefreshed.value = false;
  }
  error.value = failure.message;
}
async function commit(list: GlossaryEntry[]) {
  if (mutationBlocked.value || !data.value || conflict.value) return;
  saving.value = true;
  error.value = '';
  try {
    const snapshot = await saveGlossary(binding, scope.value, data.value.revision, list);
    if (!isCurrent()) return;
    data.value = snapshot;
    cancel();
    message.success(tt('saved'));
  } catch (e) {
    if (!isCurrent()) return;
    const failure = e as Error & { status?: number; reason?: string };
    if (failure.status === 409 && !failure.reason) {
      revisionStale.value = true;
      reviewRefreshed.value = false;
    } else {
      reportFailure(failure);
    }
  } finally {
    saving.value = false;
  }
}
function saveEdit() {
  const entry = editedEntry.value;
  if (!entry) return;
  const id = entry.id || entry.category + ':' + crypto.randomUUID();
  void commit(changes.value.map(item => item === entry ? { ...entry, id } : item));
}
function remove(id: string) {
  return commit((data.value?.overrides ?? []).filter(entry => entry.id !== id));
}
async function stageFile(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = '';
  if (!file || mutationBlocked.value) return;
  staged.value = null;
  if (file.size > 2 * 1024 * 1024) {
    message.error(tr('词汇文件不能超过 2 MiB', 'File exceeds 2 MiB'));
    return;
  }
  loading.value = true;
  try {
    const text = await file.text();
    if (!isCurrent()) return;
    const batch = JSON.parse(text);
    if (!Array.isArray(batch) || !batch.length || batch.length > 10000) throw new Error();
    const ids = new Set();
    for (const entry of batch) {
      if (!entry || !Object.prototype.hasOwnProperty.call(labels.value, entry.category) || typeof entry.id !== 'string' ||
          !entry.id.startsWith(entry.category + ':') || !/^[a-z]+:[a-z0-9][a-z0-9_-]{0,95}$/.test(entry.id) ||
          Object.keys(entry).length !== 3 || ids.has(entry.id) || !entry.texts ||
          Array.isArray(entry.texts) || typeof entry.texts !== 'object' ||
          !Object.keys(entry.texts).length || Object.keys(entry.texts).length > 64 ||
          Object.entries(entry.texts).some(([lang, value]) =>
            !/^[a-zA-Z]{2,8}(?:[-_][a-zA-Z0-9]{1,8}){0,3}$/.test(lang) ||
            typeof value !== 'string' || !value.trim() || Array.from(value.trim()).length > 120)) {
        throw new Error();
      }
      ids.add(entry.id);
      for (const code of Object.keys(entry.texts)) entry.texts[code] = entry.texts[code].trim();
    }
    staged.value = batch;
  } catch {
    if (isCurrent()) message.error(tr('请选择包含词条数组的 JSON 文件', 'Choose a JSON array of entries'));
  } finally {
    loading.value = false;
  }
}
function download(custom: boolean) {
  const list = custom ? data.value?.overrides : entries.value;
  const file = new Blob([JSON.stringify(list)], { type: 'application/json' });
  const link = document.createElement('a');
  link.href = URL.createObjectURL(file);
  link.download = custom ? 'glossary-' + scope.value + '.json' : 'glossary.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
</script>

<style scoped>
.glossary { display:flex; flex-direction:column; gap:12px; color:var(--fg); max-height:74dvh; overflow:auto; }
.bar, .tools, .actions { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
.bar label, .tools { margin-left:auto; }
.search { flex:1 1 175px; }
.category, .language { width:138px; }
.results { flex:1 1 46vh; min-height:145px; overflow:auto; border:1px solid var(--line); border-radius:var(--r); }
table { width:100%; text-align:left; border-collapse:separate; border-spacing:0; }
td, th { padding:9px 13px; border-bottom:1px solid var(--line); min-width:96px; overflow-wrap:anywhere; }
th { position:sticky; top:0; background:var(--bg-3); font-weight:600; z-index:1; }
td:first-child, th:first-child { position:sticky; left:0; min-width:170px; max-width:220px; background:var(--bg-2); border-right:1px solid var(--line); }
th:first-child { z-index:2; background:var(--bg-3); }
tbody tr:hover td, .active { background:var(--bg-3); }
.tag { color:var(--blue); background:var(--blue-bg); border-radius:var(--r-sm); padding:2px 7px; font-size:12px; }
.footer, details, p, small { color:var(--fg-2); font-size:13px; }
.origin { display:block; font-size:11px; }
p { padding:30px; text-align:center; }
.confirm { justify-content:flex-end; margin-top:8px; }
.reload { margin-top:8px; }
summary { cursor:pointer; color:var(--blue); }
code { display:block; margin:6px 0; overflow-wrap:anywhere; }
.translations { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr)); gap:12px; }
.translations label { display:grid; min-width:0; gap:5px; }
@media (max-width:520px) {
  td:first-child, th:first-child { min-width:112px; max-width:128px; padding:8px; }
  .actions { gap:5px; }
}
</style>
