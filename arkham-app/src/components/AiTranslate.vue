<template>
  <n-button size="small" secondary type="primary" :disabled="disabled || !fields.length || source === target" @click="open">
    <template #icon><n-icon :component="LanguageOutline" /></template>
    {{ tr('AI 翻译', 'AI translate') }}
  </n-button>
  <n-modal v-model:show="show" preset="card" :title="title" class="ai-translate-modal" :auto-focus="false"
    :style="{ width: 'min(810px, 95vw)', maxHeight: '90dvh' }"
    :content-style="{ overflow: 'auto', padding: '12px 18px' }"
    :closable="!busy" :close-on-esc="!busy" :mask-closable="!busy" @keydown.stop>
    <section class="translator">
      <div class="line">
        <strong>{{ source }} → {{ target }}</strong>
        <span v-if="settings && settings.provider !== 'off'" class="host">
          {{ settings.provider === 'cloud' ? tr('云端', 'Cloud') : tr('本地', 'Local') }}
          · {{ settings.model }} · {{ settings.baseUrl }}
        </span>
        <span v-else>{{ tr('仅用本地词库', 'Glossary only') }}</span>
        <n-button text type="primary" size="small" :disabled="busy || loading" @click="configure = !configure">
          {{ configure ? tr('返回译文', 'Back') : tr('AI 设置', 'AI settings') }}
        </n-button>
      </div>
      <AiSettings v-if="configure" @saved="saved" @busy="configBusy = $event" />
      <template v-else>
        <n-alert v-if="error" type="error">{{ error }}</n-alert>
        <n-alert v-if="glossaryUnavailable" type="warning">
          {{ tr('无法读取自定义词汇，暂时仅显示内置词汇。', 'Only built-in terms are available.') }}
          <n-button text @click="loadGlossary(true)">{{ tr('重试', 'Retry') }}</n-button>
        </n-alert>
        <n-spin v-if="loading" size="small" />
        <template v-else>
          <p v-if="review">{{ stats }} {{ tt('corrected') }}</p>
          <p v-else>
            {{ tr('只发送勾选的原文、相关术语和提示词。图片、数值属性与文件路径留在本机。', 'Only selected text, relevant terms and prompts are sent. Images, attributes and paths stay local.') }}
          </p>
          <p v-if="!review && Object.keys(draft).length">{{ tt('keep') }}</p>
          <div v-if="!review" class="line">
            <n-button text type="primary" size="small" :disabled="busy" @click="selectMissing">
              {{ tr('仅选未译', 'Untranslated') }}
            </n-button>
            <n-button text size="small" :disabled="busy" @click="selection = []">{{ tr('清空选择', 'Clear selection') }}</n-button>
            <small>{{ localCount }} {{ tr('项词库直填', 'glossary matches') }} · {{ charCount }} {{ tr('个待翻译字符', 'characters before cache') }}</small>
          </div>
          <div v-if="problemFields.length" class="line">
            <strong>{{ tt('review') }} · {{ problemFields.length }}</strong>
            <n-button text type="primary" @click="nextIssue">{{ tt('next') }}</n-button>
          </div>
          <div v-for="field in visible" :key="field.key" class="item" :ref="el => setRow(field.key, el)">
            <n-checkbox :checked="selection.includes(field.key)" :disabled="busy" @update:checked="toggle(field.key, $event)">
              {{ field.label }}
              <span v-if="field.current?.trim()" class="note">{{ tr('已有译文', 'Already translated') }}</span>
              <span v-if="local[field.key]" class="note">{{ tr('词库', 'Glossary') }}</span>
            </n-checkbox>
            <div class="source" tabindex="-1">{{ field.source }}</div>
            <div v-if="issues[field.key]?.length" class="issues" role="alert">
              <strong v-if="!review">{{ tt('sourceIssue') }}</strong>
              <button v-for="(issue, i) in issues[field.key]" :key="i" type="button" @click="locate(field.key, issue.line)">
                {{ tt('line') }} {{ issue.line }} · {{ issueText(issue) }}
              </button>
            </div>
            <div class="pair" :class="{ split: review && field.current?.trim() }">
              <div v-if="field.current?.trim()" class="previous">{{ tr('现有', 'Current') }} · {{ field.current }}</div>
              <n-input v-if="review" :value="draft[field.key]" :disabled="busy" type="textarea"
                :autosize="{ minRows: 1, maxRows: 7 }" :input-props="{ 'aria-label': field.label }"
                @update:value="edit(field.key, $event)" />
            </div>
          </div>
        </template>
      </template>
    </section>
    <template #footer>
      <div v-if="!configure" class="line">
        <small>{{ checking ? tt('checking') : canApply && review ? tt('checked') : tr('已选', 'Selected') }} {{ selection.length }} / {{ visible.length }}</small>
        <n-button :disabled="busy" size="small" @click="review ? back() : show = false">
          {{ review ? tr('重新选择', 'Back') : tr('取消', 'Cancel') }}
        </n-button>
        <n-button v-if="!review" size="small" :disabled="busy || loading || !selection.length" @click="manual">{{ tt('manual') }}</n-button>
        <n-button v-if="review && pending.length" size="small" :disabled="busy" @click="generate">
          {{ needsSetup ? tr('配置翻译服务', 'Set up translation') : tt('retry') }} ({{ pending.length }})
        </n-button>
        <n-button v-if="review" size="small" :disabled="busy || !selection.length" @click="check">{{ tt('check') }}</n-button>
        <n-button v-if="review" type="primary" size="small" :disabled="busy || !canApply" @click="apply">
          {{ tr('应用所选译文', 'Apply selection') }} ({{ canApply ? selection.length : 0 }})
        </n-button>
        <n-button v-else type="primary" size="small" :disabled="!selection.length || loading || busy" :loading="translating" @click="generate">
          {{ needsSetup ? tr('配置翻译服务', 'Set up translation') : charCount ? tr('生成译文', 'Translate') : tr('预览词库译文', 'Preview glossary') }}
        </n-button>
      </div>
      <div v-else class="line"><n-button size="small" :disabled="busy" @click="configure = false">{{ tr('返回翻译', 'Back to translation') }}</n-button></div>
    </template>
  </n-modal>
</template>
<script setup lang="ts">
import { uiText } from '@/locales'
import { toolText as tt } from '@/locales/translationTools'
import { computed, ref, watch, onBeforeUnmount, nextTick } from 'vue'
import { LanguageOutline } from '@vicons/ionicons5'
import AiSettings from './AiSettings.vue'
import { getAISettings, translateFields, validateFields, type AISettings, type TranslationFailure, type TranslationIssue } from '@/api/ai'
import { currentWorkspaceBinding } from '@/api/workspace-request'
import { entries, loadGlossary, glossaryUnavailable } from '@/utils/useGlossary'
import { missingTraitTranslations } from '@/utils/glossary'
import { groupIssues, lineRange, translationInput, type TranslationField } from '@/utils/translationReview'

const props = defineProps<{ source: string; target: string; fields: TranslationField[]; disabled?: boolean }>()
const emit = defineEmits<{ apply: [changes: Record<string, string>]; working: [value: boolean] }>()
const tr = uiText
const show = ref(false), configure = ref(false), review = ref(false), loading = ref(false)
const configBusy = ref(false), translating = ref(false), checking = ref(false)
const busy = computed(() => translating.value || configBusy.value || checking.value)
const settings = ref<AISettings>()
const selection = ref<string[]>([]), draft = ref<Record<string, string>>({})
const edited = ref(new Set<string>())
const error = ref(''), stats = ref(''), checked = ref('')
const issues = ref<Record<string, TranslationIssue[]>>({})
const title = computed(() => configure.value ? tr('工作区 AI 设置', 'Workspace AI') :
  review.value ? tr('核对译文', 'Review') : tr('选择翻译内容', 'Select text'))
const local = computed(() => missingTraitTranslations(entries.value,
  props.fields.filter(f => f.key.startsWith('trait:')).map(f => f.source), props.source, props.target, {}))
const selected = computed(() => props.fields.filter(f => selection.value.includes(f.key)))
const visible = computed(() => review.value ? props.fields.filter(f => Object.prototype.hasOwnProperty.call(draft.value, f.key)) : props.fields)
const needsDraft = (field: TranslationField) => !edited.value.has(field.key) && !draft.value[field.key]?.trim()
const pending = computed(() => selected.value.filter(f => needsDraft(f) && !local.value[f.key]))
const localCount = computed(() => selected.value.filter(f => local.value[f.key] && needsDraft(f)).length)
const charCount = computed(() => pending.value.reduce((n, f) => n + f.source.length, 0))
const needsSetup = computed(() => charCount.value && (!settings.value || settings.value.provider === 'off'))
const fingerprint = computed(() => JSON.stringify([props.source, props.target, props.fields]))
const snapshot = computed(() => JSON.stringify(selected.value.map(f => [f.key, draft.value[f.key]])))
const canApply = computed(() => !props.disabled && selection.value.length > 0 && checked.value === snapshot.value &&
  selected.value.every(f => draft.value[f.key]?.trim() && !issues.value[f.key]?.length))
const problemFields = computed(() => visible.value.filter(f => issues.value[f.key]?.length))
const rows = new Map<string, HTMLElement>()
const binding = currentWorkspaceBinding()
let generation = 0
let cursor = 0

function invalidate() {
  generation++
  show.value = configure.value = loading.value = translating.value = checking.value = false
  settings.value = undefined
  checked.value = ''
  if (configBusy.value) configBusy.value = false
  emit('working', false)
}
watch([fingerprint, currentWorkspaceBinding], invalidate, { flush: 'sync' })
onBeforeUnmount(invalidate)
function toggle(key: string, on: boolean) {
  selection.value = on ? [...selection.value, key] : selection.value.filter(k => k !== key)
}
function selectMissing() { selection.value = props.fields.filter(f => !f.current?.trim()).map(f => f.key) }
function back() {
  review.value = false
  error.value = checked.value = ''
  issues.value = {}
}
function saved(value: AISettings) {
  if (binding !== currentWorkspaceBinding()) return
  settings.value = value
  error.value = ''
}
function edit(key: string, value: string) {
  edited.value.add(key)
  draft.value[key] = value
  checked.value = ''
  delete issues.value[key]
}
function setRow(key: string, el: unknown) {
  if (el instanceof HTMLElement) rows.set(key, el)
  else rows.delete(key)
}
function issueText(issue: TranslationIssue) {
  if (issue.code === 'line') return tt('breaks')
  if (issue.code === 'icon') return tt('icons')
  return tt(issue.code) || issue.message
}
function locate(key: string, line: number) {
  const row = rows.get(key)
  if (!row) return
  row.scrollIntoView({ block: 'center' })
  const input = row.querySelector('textarea')
  if (input) {
    input.focus()
    input.setSelectionRange(...lineRange(input.value, line))
  } else row.querySelector<HTMLElement>('.source')?.focus()
}
function nextIssue() {
  const field = problemFields.value[cursor++ % problemFields.value.length]
  if (field) locate(field.key, issues.value[field.key][0].line)
}
async function open() {
  back()
  draft.value = {}
  edited.value.clear()
  selectMissing()
  const id = ++generation
  configure.value = false
  show.value = loading.value = true
  settings.value = undefined
  try {
    const [cfg] = await Promise.all([getAISettings(binding), loadGlossary(true, binding)])
    if (generation === id) settings.value = cfg
  } catch (e) {
    if (generation === id) error.value = (e as Error).message
  } finally {
    if (generation === id) loading.value = false
  }
}
function payload(field: TranslationField) {
  return translationInput(field, props.source, props.target, entries.value)
}
async function validate(withDraft: boolean) {
  const id = generation
  const fields = selected.value
  const current = snapshot.value
  checked.value = ''
  if (!fields.length) return false
  const inputs = fields.map(f => withDraft ? { ...payload(f), translation: draft.value[f.key] || '' } : payload(f))
  if (inputs.length > 48 || inputs.some(f => Array.from(f.text).length > 5000)) {
    error.value = tt('limit')
    return false
  }
  checking.value = true
  try {
    const result = await validateFields(binding, props.source, props.target, inputs)
    if (id !== generation || current !== snapshot.value) return false
    const related = groupIssues(fields, result.issues)
    if (withDraft || !review.value) {
      for (const f of fields) delete issues.value[f.key]
    }
    Object.assign(issues.value, related)
    cursor = 0
    if (result.issues.length) {
      await nextTick()
      if (id !== generation) return false
      const issue = result.issues[0]
      locate(fields[issue.index].key, issue.line)
      return false
    }
    if (withDraft) checked.value = current
    return true
  } catch (e) {
    const failure = e as TranslationFailure
    if (id === generation) error.value = failure.reason === 'workspace_changed' ? failure.message : tt('checkFailed') + ' ' + failure.message
    return false
  } finally {
    if (id === generation) checking.value = false
  }
}
async function check() {
  if (busy.value) return false
  error.value = ''
  return validate(true)
}
async function manual() {
  if (busy.value || loading.value || !selection.value.length) return
  const id = generation
  error.value = stats.value = ''
  if (!await validate(false) || id !== generation) return
  for (const field of selected.value) {
    draft.value[field.key] ??= field.current || local.value[field.key] || ''
  }
  review.value = true
  await validate(true)
}
async function generate() {
  if (busy.value || loading.value || !selection.value.length) return
  if (needsSetup.value) { configure.value = true; return }
  const id = generation
  const inputs = pending.value
  const count = localCount.value
  translating.value = true
  emit('working', true)
  error.value = ''
  try {
    if (!await validate(false) || id !== generation) return
    for (const field of selected.value) {
      if (needsDraft(field)) draft.value[field.key] = local.value[field.key] || ''
    }
    review.value = true
    stats.value = ''
    if (inputs.length && settings.value) {
      const r = await translateFields(binding, settings.value, props.source, props.target, inputs.map(payload))
      if (id !== generation) return
      if (r.translations.length !== inputs.length || r.translations.some(value => !value?.trim())) {
        throw new Error(tt('empty'))
      }
      inputs.forEach((f, i) => {
        if (needsDraft(f)) draft.value[f.key] = r.translations[i]
      })
      stats.value = tr('模型处理 {sent} 项，缓存或去重 {cached} 项，词库 {local} 项', 'Model {sent} · cached {cached} · glossary {local}')
        .replace('{sent}', String(r.sent)).replace('{cached}', String(r.cached)).replace('{local}', String(count + (r.local ?? 0))) +
        (r.tokens == null ? '' : ` · ${r.tokens} tokens`)
    } else if (count) {
      stats.value = tr('本地词库已匹配，未请求模型。', 'Matched locally without a model request.')
    }
    await validate(true)
  } catch (e) {
    if (id !== generation) return
    const failure = e as TranslationFailure
    error.value = failure.reason === 'workspace_changed' ? failure.message : tt('failed') + ' ' + failure.message
    if (failure.issues?.length) {
      const related = groupIssues(inputs, failure.issues)
      for (const { index, translation } of failure.partial ?? []) {
        const field = inputs[index]
        if (field && needsDraft(field) && !related[field.key]?.length) draft.value[field.key] = translation
      }
      for (const field of inputs) {
        if (edited.value.has(field.key)) continue
        if (related[field.key]) issues.value[field.key] = related[field.key]
        else if (draft.value[field.key]?.trim()) delete issues.value[field.key]
      }
      await nextTick()
      if (id === generation) nextIssue()
    }
  } finally {
    if (id === generation) {
      translating.value = false
      emit('working', false)
    }
  }
}
async function apply() {
  const id = generation
  if (busy.value || !canApply.value || !await check() || id !== generation || !canApply.value) return
  emit('apply', Object.fromEntries(selection.value.map(k => [k, draft.value[k]])))
  show.value = false
}
</script>
<style scoped>
.translator { display:grid; gap:12px; color:var(--fg); min-width:0 }
.line { display:flex; flex-wrap:wrap; align-items:center; gap:10px; justify-content:flex-end }
.line > :first-child { margin-right:auto }
.host { overflow-wrap:anywhere; font-size:12px }
.note,.previous,.host,small,p { color:var(--fg-2) }
p { margin:0; line-height:1.6; font-size:13px }
.item { border-top:1px solid var(--line); padding:9px 0 0; display:grid; gap:6px; min-width:0 }
.source, .previous, .item :deep(.n-input textarea) { font-family: var(--card-text-font); }
.source,.previous { white-space:pre-wrap; overflow-wrap:anywhere; font-size:13px; line-height:1.55; padding-left:22px }
.note { margin-left:6px; font-size:12px; color:var(--blue) }
.pair { display:grid; gap:12px; min-width:0 }
.pair.split { grid-template-columns: repeat(2, minmax(0,1fr)) }
.issues { display:flex; flex-wrap:wrap; gap:8px; align-items:center; font-size:13px }
.issues button { text-align:left; color:var(--fg); background:var(--bg-3); border:1px solid var(--line); border-radius:var(--r-sm); cursor:pointer; padding:4px 8px }
.issues button:hover, .issues button:focus-visible { color:var(--blue); border-color:var(--blue) }
.source:focus { outline:1px solid var(--blue) }
@media (max-width: 600px) { .pair.split { grid-template-columns:minmax(0,1fr) } }
</style>
