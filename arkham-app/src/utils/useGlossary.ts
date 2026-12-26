import { computed, ref, shallowRef, watch } from 'vue';
import { assertWorkspaceBinding, currentWorkspaceBinding, requestWorkspace, type WorkspaceBinding } from '@/api/workspace-request';
import japanese from '@/config/glossary-ja.json';
import builtIn from '@/config/glossary.json';
import type { GlossaryEntry } from './glossary';

const preferenceKey = 'ah.trait-prediction';
export const predictionEnabled = ref(true);
try {
  predictionEnabled.value = localStorage.getItem(preferenceKey) !== 'off';
} catch { /* Storage unavailable; keep the in-memory setting. */ }
watch(predictionEnabled, enabled => {
  try {
    localStorage.setItem(preferenceKey, enabled ? 'on' : 'off');
  } catch { /* Private browsing can block local storage. */ }
});

export type GlossaryScope = 'workspace' | 'global';
export interface GlossarySnapshot {
  entries: GlossaryEntry[];
  overrides: GlossaryEntry[];
  base: GlossaryEntry[];
  revision: string;
  workspace: string;
  sources: Record<string, Record<string, 'builtin' | 'config' | GlossaryScope>>;
}

const fallback = (builtIn as GlossaryEntry[]).map(entry => {
  const ja = (japanese as Record<string, string>)[entry.id];
  return ja ? { ...entry, texts: { ja, ...entry.texts } } : entry;
});
const cache = shallowRef<{ binding: WorkspaceBinding; data?: GlossarySnapshot; loading: boolean; unavailable: boolean }>();
const activeCache = computed(() => cache.value?.binding === currentWorkspaceBinding() ? cache.value : undefined);
export const entries = computed(() => activeCache.value?.data?.entries ?? fallback);
export const loadingGlossary = computed(() => !!activeCache.value?.loading);
export const glossaryUnavailable = computed(() => !!activeCache.value?.unavailable);
let request: { binding: WorkspaceBinding; pending: Promise<GlossarySnapshot> } | undefined;

function fetchGlossary(binding: WorkspaceBinding, scope: GlossaryScope, update?: { entries: GlossaryEntry[]; revision: string }) {
  return requestWorkspace<GlossarySnapshot>('/api/glossary', binding, {
    method: update ? 'PUT' : 'GET', params: { scope }, data: update, allowEmpty: scope === 'global',
  });
}

export async function loadGlossary(refresh = false, binding = currentWorkspaceBinding()) {
  if (!binding.path || binding !== currentWorkspaceBinding()) return;
  try {
    await loadWorkspaceGlossary(binding, refresh);
  } catch { /* Template consumers can keep using the built-in glossary. */ }
}

function loadWorkspaceGlossary(binding: WorkspaceBinding, refresh: boolean) {
  assertWorkspaceBinding(binding);
  if (request?.binding === binding) return request.pending;
  const data = activeCache.value?.data;
  if (!refresh && data) return Promise.resolve(data);
  cache.value = { binding, data, loading: true, unavailable: false };
  const pending = fetchGlossary(binding, 'workspace')
    .then(data => {
      assertWorkspaceBinding(binding);
      if (pending === request?.pending) cache.value = { binding, data, loading: false, unavailable: false };
      return data;
    })
    .catch(error => {
      if (binding === currentWorkspaceBinding() && pending === request?.pending) {
        cache.value = { binding, loading: false, unavailable: true };
      }
      throw error;
    })
    .finally(() => {
      if (pending === request?.pending) request = undefined;
    });
  request = { binding, pending };
  return pending;
}

export function readGlossary(binding: WorkspaceBinding, scope: GlossaryScope) {
  return scope === 'global' ? fetchGlossary(binding, scope) : loadWorkspaceGlossary(binding, true);
}

export async function saveGlossary(binding: WorkspaceBinding, scope: GlossaryScope, revision: string, entries: GlossaryEntry[]) {
  const saved = await fetchGlossary(binding, scope, { revision, entries });
  assertWorkspaceBinding(binding);
  request = undefined;
  if (scope === 'workspace') {
    cache.value = { binding, data: saved, loading: false, unavailable: false };
  } else {
    await loadGlossary(true, binding);
  }
  assertWorkspaceBinding(binding);
  return saved;
}
