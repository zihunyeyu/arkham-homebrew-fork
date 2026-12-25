<template>
  <div class="push-profile-manager">
    <div class="profile-bar">
      <n-select
        v-model:value="selectedId"
        size="small"
        style="flex: 1; min-width: 180px;"
        :options="profileOptions"
        :placeholder="uiText('请选择或新建推送目标', 'Select or create a target profile')"
        :disabled="disabled || !profiles.length"
      />
      <n-button size="small" :disabled="disabled" @click="startCreate">
        {{ uiText('新建', 'New') }}
      </n-button>
      <n-button
        size="small"
        :disabled="disabled || !activeProfile"
        @click="startEdit"
      >
        <template #icon><n-icon :component="ProfileManageIcon" /></template>
        {{ uiText('编辑', 'Edit') }}
      </n-button>
      <n-button
        size="small"
        :loading="pinging"
        :disabled="disabled || !activeProfile || !activeProfile.pingUrl.trim()"
        @click="runPing(activeProfile)"
      >
        <template #icon><n-icon :component="PingPulseIcon" /></template>
        {{ uiText('测试连通', 'Ping') }}
      </n-button>
      <n-popconfirm v-if="activeProfile" @positive-click="removeActive">
        <template #trigger>
          <n-button size="small" quaternary type="error" :disabled="disabled">
            {{ uiText('删除', 'Delete') }}
          </n-button>
        </template>
        {{ uiText(`确定删除目标“${activeProfile.name || '未命名'}”？`, `Delete profile "${activeProfile.name || 'Untitled'}"?`) }}
      </n-popconfirm>
    </div>

    <div v-if="pingStatus" class="ping-banner" :class="pingStatus.ok ? 'is-ok' : 'is-err'">
      <span>
        {{ pingStatus.skipped
          ? uiText('未配置 Ping URL，已跳过连通测试', 'No Ping URL configured; skipped')
          : pingStatus.ok
            ? uiText(`连通正常 (HTTP ${pingStatus.status})`, `Reachable (HTTP ${pingStatus.status})`)
            : uiText(`连接失败 (${pingStatus.status || 'Network/CORS'}): ${pingStatus.summary}`, `Failed (${pingStatus.status || 'Network/CORS'}): ${pingStatus.summary}`)
        }}
      </span>
    </div>

    <div v-if="editing" class="profile-editor">
      <div class="editor-grid">
        <div class="field-item">
          <label>{{ uiText('目标名称', 'Profile Name') }}</label>
          <n-input v-model:value="draft.name" size="small" :placeholder="uiText('例如：本地工作台 / Webhook', 'e.g. Local Engine / Webhook')" />
        </div>
        <div class="field-item">
          <label>{{ uiText('推送接口地址 (POST)', 'Push Endpoint URL (POST)') }}</label>
          <n-input v-model:value="draft.endpointUrl" size="small" placeholder="http://127.0.0.1:PORT/path" />
        </div>
        <div class="field-item">
          <label>{{ uiText('健康检查地址 (可选 GET)', 'Health / Ping URL (optional GET)') }}</label>
          <n-input v-model:value="draft.pingUrl" size="small" :placeholder="uiText('留空则跳过探测', 'Leave blank to skip ping')" />
        </div>
        <div class="field-item">
          <label>{{ uiText('载荷格式', 'Payload Format') }}</label>
          <n-select v-model:value="draft.payloadMode" size="small" :options="payloadModeOptions" />
        </div>
        <div class="field-item">
          <label>{{ uiText('鉴权策略', 'Authentication') }}</label>
          <n-select v-model:value="draft.authType" size="small" :options="authTypeOptions" />
        </div>
        <div class="field-item">
          <label>{{ uiText('推送并发度', 'Concurrency') }}</label>
          <n-select v-model:value="draft.concurrency" size="small" :options="concurrencyOptions" />
        </div>
      </div>

      <div v-if="draft.authType === 'bearer'" class="field-item">
        <label>{{ uiText('Bearer Token', 'Bearer Token') }}</label>
        <n-input v-model:value="draft.authToken" size="small" type="password" show-password-on="click" :placeholder="uiText('将自动附加 Authorization: Bearer <token>', 'Sent as Authorization: Bearer <token>')" />
      </div>

      <div v-else-if="draft.authType === 'custom-header'" class="editor-grid">
        <div class="field-item">
          <label>{{ uiText('自定义 Header 名称', 'Header Name') }}</label>
          <n-input v-model:value="draft.customHeaderName" size="small" :placeholder="uiText('例如：X-API-Key', 'e.g. X-API-Key')" />
        </div>
        <div class="field-item">
          <label>{{ uiText('Header 值', 'Header Value') }}</label>
          <n-input v-model:value="draft.customHeaderValue" size="small" type="password" show-password-on="click" :placeholder="uiText('本地保存，不写入源码', 'Stored in localStorage only')" />
        </div>
      </div>

      <div class="field-item">
        <label>{{ uiText('自定义扩展参数 (Meta JSON)', 'Custom Extra Meta (JSON object)') }}</label>
        <n-input
          v-model:value="draft.customMetaJson"
          type="textarea"
          size="small"
          :autosize="{ minRows: 2, maxRows: 5 }"
          placeholder="{}"
        />
        <span v-if="metaError" class="field-error">{{ metaError }}</span>
      </div>

      <div class="editor-footer">
        <n-checkbox v-model:checked="draft.useProxy" size="small">
          {{ uiText('经制卡器后端中转请求（解决浏览器跨域 CORS）', 'Relay via backend (bypass browser CORS)') }}
        </n-checkbox>
        <n-space :size="8">
          <n-button size="small" :disabled="pinging" @click="runPing(draft)">
            <template #icon><n-icon :component="PingPulseIcon" /></template>
            {{ uiText('测试', 'Ping') }}
          </n-button>
          <n-button v-if="profiles.length > 0" size="small" @click="cancelEdit">
            {{ uiText('取消', 'Cancel') }}
          </n-button>
          <n-button size="small" type="primary" @click="saveDraft">
            {{ uiText('保存目标', 'Save Profile') }}
          </n-button>
        </n-space>
      </div>
    </div>

    <div v-else-if="activeProfile" class="profile-summary">
      <n-tag size="tiny" type="info">{{ activeProfile.payloadMode === 'multipart-form' ? 'Multipart Form-Data' : 'JSON Envelope v1' }}</n-tag>
      <n-tag size="tiny">{{ authLabel(activeProfile.authType) }}</n-tag>
      <n-tag size="tiny">{{ activeProfile.useProxy ? uiText('后端中转', 'Relay') : uiText('直连', 'Direct') }}</n-tag>
      <span class="endpoint-preview" :title="activeProfile.endpointUrl">{{ activeProfile.endpointUrl || uiText('未填写端点', 'No endpoint URL') }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue';
import { useMessage } from 'naive-ui';
import { uiText } from '@/locales';
import {
  createEmptyProfile,
  fetchServerPushProfiles,
  getActiveProfileId,
  loadPushProfiles,
  mergePushProfiles,
  parseCustomMeta,
  savePushProfiles,
  saveServerPushProfiles,
  setActiveProfileId,
  testTargetConnection,
} from '@/api/standard-push-service';
import type { PushResponseSummary, PushTargetProfile } from '@/types/standard-export';
import { PingPulseIcon, ProfileManageIcon } from './icons/StandardExportIcons';

defineProps<{
  disabled?: boolean;
}>();

const emit = defineEmits<{
  'update:activeProfile': [profile: PushTargetProfile | null];
}>();

const message = useMessage();
const profiles = ref<PushTargetProfile[]>(loadPushProfiles());
const savedActiveId = getActiveProfileId();
const selectedId = ref<string | null>(
  profiles.value.find((p) => p.id === savedActiveId)?.id ?? profiles.value[0]?.id ?? null
);

const editing = ref(profiles.value.length === 0);
const isNew = ref(profiles.value.length === 0);
const draft = ref<PushTargetProfile>(createEmptyProfile());
const pinging = ref(false);
const pingStatus = ref<PushResponseSummary | null>(null);

const activeProfile = computed<PushTargetProfile | null>(() => {
  if (!selectedId.value) return null;
  return profiles.value.find((p) => p.id === selectedId.value) ?? null;
});

const serverHydrated = ref(false);

watch(selectedId, (id) => {
  setActiveProfileId(id);
  pingStatus.value = null;
  emit('update:activeProfile', activeProfile.value);
  if (serverHydrated.value) {
    void saveServerPushProfiles(profiles.value, id);
  }
}, { immediate: true });

onMounted(async () => {
  const remote = await fetchServerPushProfiles();
  if (remote) {
    const localList = profiles.value;
    const serverIds = new Set(remote.profiles.map((p) => p.id));
    const localHasExtras = localList.some((p) => !serverIds.has(p.id));
    const merged = mergePushProfiles(remote.profiles, localList);
    if (merged.length > 0) {
      profiles.value = merged;
      savePushProfiles(merged);
      const preferredId =
        merged.find((p) => p.id === selectedId.value)?.id ??
        merged.find((p) => p.id === remote.activeProfileId)?.id ??
        merged[0].id;
      selectedId.value = preferredId;
      editing.value = false;
      isNew.value = false;
      emit('update:activeProfile', activeProfile.value);
      if (localHasExtras) {
        void saveServerPushProfiles(merged, preferredId);
      }
    }
  }
  serverHydrated.value = true;
});

const profileOptions = computed(() =>
  profiles.value.map((p) => ({
    label: p.name || p.endpointUrl || uiText('未命名目标', 'Untitled Target'),
    value: p.id,
  }))
);

const payloadModeOptions = computed(() => [
  { label: uiText('标准 JSON 信封 (json-envelope)', 'Standard JSON Envelope (json-envelope)'), value: 'json-envelope' },
  { label: uiText('二进制表单流 (multipart-form)', 'Multipart Form-Data (multipart-form)'), value: 'multipart-form' },
]);

const authTypeOptions = computed(() => [
  { label: uiText('无鉴权 (None)', 'None'), value: 'none' },
  { label: 'Bearer Token', value: 'bearer' },
  { label: uiText('自定义请求头 (Custom Header)', 'Custom Header'), value: 'custom-header' },
]);

const concurrencyOptions = computed(() => [
  { label: uiText('串行 (1)', 'Serial (1)'), value: 1 },
  { label: uiText('并发 (2)', 'Parallel (2)'), value: 2 },
]);

const metaError = computed(() => {
  try {
    parseCustomMeta(draft.value.customMetaJson);
    return '';
  } catch (err: any) {
    return err?.message || uiText('Meta 必须是合法 JSON 对象', 'Meta must be a valid JSON object');
  }
});

function authLabel(authType: PushTargetProfile['authType']): string {
  if (authType === 'bearer') return 'Bearer';
  if (authType === 'custom-header') return uiText('自定义头', 'Custom Header');
  return uiText('无鉴权', 'No Auth');
}

function startCreate() {
  draft.value = createEmptyProfile();
  isNew.value = true;
  editing.value = true;
  pingStatus.value = null;
}

function startEdit() {
  if (!activeProfile.value) return;
  draft.value = { ...activeProfile.value };
  isNew.value = false;
  editing.value = true;
  pingStatus.value = null;
}

function cancelEdit() {
  editing.value = false;
  pingStatus.value = null;
}

function saveDraft() {
  if (!draft.value.endpointUrl.trim()) {
    message.warning(uiText('请填写推送接口地址 (Endpoint URL)', 'Endpoint URL is required'));
    return;
  }
  if (!/^https?:\/\//i.test(draft.value.endpointUrl.trim())) {
    message.warning(uiText('推送地址必须以 http:// 或 https:// 开头', 'Endpoint URL must start with http:// or https://'));
    return;
  }
  if (metaError.value) {
    message.warning(metaError.value);
    return;
  }
  const normalized: PushTargetProfile = {
    ...draft.value,
    name: draft.value.name.trim() || draft.value.endpointUrl.trim(),
    endpointUrl: draft.value.endpointUrl.trim(),
    pingUrl: draft.value.pingUrl.trim(),
    customHeaderName: draft.value.customHeaderName.trim(),
    customHeaderValue: draft.value.customHeaderValue.trim(),
    customMetaJson: draft.value.customMetaJson.trim() || '{}',
    concurrency: draft.value.concurrency === 2 ? 2 : 1,
  };
  if (isNew.value) {
    profiles.value = [...profiles.value, normalized];
  } else {
    profiles.value = profiles.value.map((p) => (p.id === normalized.id ? normalized : p));
  }
  savePushProfiles(profiles.value);
  selectedId.value = normalized.id;
  void saveServerPushProfiles(profiles.value, normalized.id);
  editing.value = false;
  emit('update:activeProfile', normalized);
  message.success(uiText('推送目标已保存', 'Target profile saved'));
}

function removeActive() {
  if (!activeProfile.value) return;
  const id = activeProfile.value.id;
  profiles.value = profiles.value.filter((p) => p.id !== id);
  savePushProfiles(profiles.value);
  selectedId.value = profiles.value[0]?.id ?? null;
  void saveServerPushProfiles(profiles.value, selectedId.value);
  if (profiles.value.length === 0) {
    draft.value = createEmptyProfile();
    isNew.value = true;
    editing.value = true;
  }
  pingStatus.value = null;
  emit('update:activeProfile', activeProfile.value);
}

async function runPing(target: PushTargetProfile | null) {
  if (!target) return;
  if (!target.pingUrl.trim()) {
    pingStatus.value = { ok: true, status: 0, summary: '', skipped: true };
    return;
  }
  pinging.value = true;
  pingStatus.value = null;
  try {
    pingStatus.value = await testTargetConnection(target);
  } catch (err: any) {
    pingStatus.value = { ok: false, status: 0, summary: err?.message || 'Error' };
  } finally {
    pinging.value = false;
  }
}

defineExpose({ activeProfile });
</script>

<style scoped>
.push-profile-manager {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.profile-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.profile-editor {
  background: var(--bg-3);
  border: 1px solid var(--line);
  border-radius: var(--r);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.editor-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
}

.field-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.field-item label {
  font-size: 12px;
  color: var(--fg-2);
}

.field-error {
  font-size: 12px;
  color: var(--red, #e5534b);
}

.editor-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding-top: 4px;
}

.profile-summary {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  padding: 8px 10px;
  background: var(--bg-3);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
}

.endpoint-preview {
  font-size: 12px;
  color: var(--fg-2);
  font-family: monospace;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 100%;
}

.ping-banner {
  font-size: 12px;
  padding: 6px 10px;
  border-radius: var(--r-sm);
  border: 1px solid var(--line);
}

.ping-banner.is-ok {
  background: rgba(24, 160, 88, 0.12);
  border-color: rgba(24, 160, 88, 0.35);
}

.ping-banner.is-err {
  background: rgba(208, 48, 80, 0.12);
  border-color: rgba(208, 48, 80, 0.35);
}
</style>
