import {
  PUSH_SCHEMA_VERSION,
  type ImageExportFormat,
  type PushResponseSummary,
  type PushTargetProfile,
  type StandardInspectResult,
  type StandardPackMeta,
  type StandardPushEnvelope,
  type StandardRenderedCard,
} from '@/types/standard-export';
import { dataUrlToBytes } from '@/utils/zipBuilder';

const PROFILES_KEY = 'arkham-homebrew-push-profiles-v1';
const ACTIVE_PROFILE_KEY = 'arkham-homebrew-active-push-profile-v1';

function generateProfileId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `profile-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

export function createEmptyProfile(overrides?: Partial<PushTargetProfile>): PushTargetProfile {
  return {
    id: generateProfileId(),
    name: '',
    endpointUrl: '',
    pingUrl: '',
    authType: 'none',
    authToken: '',
    customHeaderName: '',
    customHeaderValue: '',
    payloadMode: 'json-envelope',
    customMetaJson: '{}',
    concurrency: 1,
    useProxy: false,
    ...overrides,
  };
}

export function loadPushProfiles(): PushTargetProfile[] {
  try {
    const raw = localStorage.getItem(PROFILES_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.map((item) => ({
      ...createEmptyProfile(),
      ...(typeof item === 'object' && item ? item : {}),
      concurrency: item?.concurrency === 2 ? 2 : 1,
    }));
  } catch {
    return [];
  }
}

export function savePushProfiles(profiles: PushTargetProfile[]): void {
  try {
    localStorage.setItem(PROFILES_KEY, JSON.stringify(profiles));
  } catch {
    // Ignore storage quota errors cleanly
  }
}

export function getActiveProfileId(): string | null {
  try {
    return localStorage.getItem(ACTIVE_PROFILE_KEY);
  } catch {
    return null;
  }
}

export function setActiveProfileId(id: string | null): void {
  try {
    if (id) localStorage.setItem(ACTIVE_PROFILE_KEY, id);
    else localStorage.removeItem(ACTIVE_PROFILE_KEY);
  } catch {
    // Ignore storage errors cleanly
  }
}

export function mergePushProfiles(
  serverProfiles: PushTargetProfile[],
  localProfiles: PushTargetProfile[]
): PushTargetProfile[] {
  const merged: PushTargetProfile[] = [];
  const seen = new Set<string>();
  for (const p of [...serverProfiles, ...localProfiles]) {
    if (!p || !p.id || seen.has(p.id)) continue;
    seen.add(p.id);
    merged.push({
      ...createEmptyProfile(),
      ...p,
      concurrency: p.concurrency === 2 ? 2 : 1,
    });
  }
  return merged;
}

export async function fetchServerPushProfiles(): Promise<{
  profiles: PushTargetProfile[];
  activeProfileId: string | null;
} | null> {
  try {
    const resp = await fetch('/api/standard-push/profiles', { method: 'GET' });
    const json = await resp.json().catch(() => null);
    if (!resp.ok || !json || json.code !== 0 || !json.data) {
      return null;
    }
    const rawProfiles = Array.isArray(json.data.profiles) ? json.data.profiles : [];
    const profiles = rawProfiles
      .filter((item: any) => item && typeof item === 'object' && item.id)
      .map((item: any) => ({
        ...createEmptyProfile(),
        ...item,
        concurrency: item.concurrency === 2 ? 2 : 1,
      }));
    const activeProfileId =
      typeof json.data.active_profile_id === 'string' && json.data.active_profile_id
        ? json.data.active_profile_id
        : null;
    return { profiles, activeProfileId };
  } catch {
    return null;
  }
}

export async function saveServerPushProfiles(
  profiles: PushTargetProfile[],
  activeProfileId: string | null
): Promise<boolean> {
  try {
    const resp = await fetch('/api/standard-push/profiles', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        profiles,
        active_profile_id: activeProfileId,
      }),
    });
    const json = await resp.json().catch(() => null);
    return Boolean(resp.ok && json && json.code === 0);
  } catch {
    return false;
  }
}

export function parseCustomMeta(raw: string): Record<string, unknown> {
  const trimmed = String(raw || '').trim();
  if (!trimmed) return {};
  const parsed = JSON.parse(trimmed);
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error('Meta JSON must be an object (e.g. {})');
  }
  return parsed as Record<string, unknown>;
}

export function buildAuthHeaders(profile: PushTargetProfile): Record<string, string> {
  const headers: Record<string, string> = {};
  if (profile.authType === 'bearer') {
    const token = profile.authToken.trim();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  } else if (profile.authType === 'custom-header') {
    const name = profile.customHeaderName.trim();
    const value = profile.customHeaderValue.trim();
    if (name && value) {
      headers[name] = value;
    }
  }
  return headers;
}

export function buildPushEnvelope(
  pack: StandardPackMeta,
  rendered: StandardRenderedCard,
  meta: Record<string, unknown> = {}
): StandardPushEnvelope {
  const images: { front: string; back?: string } = {
    front: rendered.images.front,
  };
  if (rendered.images.back) {
    images.back = rendered.images.back;
  }
  return {
    schema: PUSH_SCHEMA_VERSION,
    pack,
    card: rendered.card,
    images,
    meta,
  };
}

export function buildPushMultipartFormData(
  envelope: StandardPushEnvelope,
  filenames: { front: string; back: string | null }
): FormData {
  const form = new FormData();
  form.append('schema', envelope.schema);
  form.append('pack', JSON.stringify(envelope.pack));
  form.append('card', JSON.stringify(envelope.card));
  form.append('meta', JSON.stringify(envelope.meta));

  if (envelope.images.front) {
    const { bytes, mime } = dataUrlToBytes(envelope.images.front);
    const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
    const blob = new Blob([buffer], { type: mime });
    form.append('front', blob, filenames.front || 'front.webp');
  }
  if (envelope.images.back) {
    const { bytes, mime } = dataUrlToBytes(envelope.images.back);
    const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
    const blob = new Blob([buffer], { type: mime });
    form.append('back', blob, filenames.back || 'back.webp');
  }
  return form;
}

async function readLocalApiResponse<T>(resp: Response): Promise<T> {
  const json = await resp.json().catch(() => null);
  if (!resp.ok || !json || json.code !== 0) {
    const msg = json?.msg || `HTTP ${resp.status}`;
    throw new Error(msg);
  }
  return json.data as T;
}

export async function inspectStandardSelection(
  payload: {
    card_paths?: string[];
    package_path?: string | null;
    card_data?: Record<string, any> | null;
  },
  signal?: AbortSignal
): Promise<StandardInspectResult> {
  const resp = await fetch('/api/standard-export/inspect', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  });
  return readLocalApiResponse<StandardInspectResult>(resp);
}

export async function renderStandardCard(
  payload: {
    card_path?: string;
    card_data?: Record<string, any> | null;
    package_path?: string | null;
    image_format?: ImageExportFormat;
    quality?: number;
    position?: number;
    pack_code?: string;
  },
  signal?: AbortSignal
): Promise<StandardRenderedCard> {
  const resp = await fetch('/api/standard-export/render-card', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  });
  return readLocalApiResponse<StandardRenderedCard>(resp);
}

export async function testTargetConnection(
  profile: PushTargetProfile,
  signal?: AbortSignal
): Promise<PushResponseSummary> {
  const pingUrl = profile.pingUrl.trim();
  if (!pingUrl) {
    return { ok: true, status: 0, summary: '', skipped: true };
  }
  const headers = buildAuthHeaders(profile);
  if (profile.useProxy) {
    const resp = await fetch('/api/standard-push/ping', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: pingUrl, headers, timeout: 10 }),
      signal,
    });
    return readLocalApiResponse<PushResponseSummary>(resp);
  }

  try {
    const resp = await fetch(pingUrl, { method: 'GET', headers, signal });
    const text = await resp.text().catch(() => '');
    return {
      ok: resp.status >= 200 && resp.status < 400,
      status: resp.status,
      summary: text.slice(0, 300),
    };
  } catch (err: any) {
    if (err?.name === 'AbortError') throw err;
    return {
      ok: false,
      status: 0,
      summary: err?.message || 'Network/CORS error',
    };
  }
}

export async function pushCardToTarget(
  profile: PushTargetProfile,
  pack: StandardPackMeta,
  rendered: StandardRenderedCard,
  signal?: AbortSignal
): Promise<PushResponseSummary> {
  const endpointUrl = profile.endpointUrl.trim();
  if (!endpointUrl) {
    throw new Error('Endpoint URL is required');
  }
  const meta = parseCustomMeta(profile.customMetaJson);
  const headers = buildAuthHeaders(profile);
  const envelope = buildPushEnvelope(pack, rendered, meta);

  if (profile.useProxy) {
    const resp = await fetch('/api/standard-push/relay', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        url: endpointUrl,
        headers,
        payload_mode: profile.payloadMode,
        envelope,
        filenames: rendered.filenames,
        timeout: 60,
      }),
      signal,
    });
    return readLocalApiResponse<PushResponseSummary>(resp);
  }

  try {
    let resp: Response;
    if (profile.payloadMode === 'multipart-form') {
      const formData = buildPushMultipartFormData(envelope, rendered.filenames);
      resp = await fetch(endpointUrl, {
        method: 'POST',
        headers,
        body: formData,
        signal,
      });
    } else {
      resp = await fetch(endpointUrl, {
        method: 'POST',
        headers: {
          ...headers,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(envelope),
        signal,
      });
    }
    const text = await resp.text().catch(() => '');
    return {
      ok: resp.status >= 200 && resp.status < 300,
      status: resp.status,
      summary: text.slice(0, 300),
    };
  } catch (err: any) {
    if (err?.name === 'AbortError') throw err;
    return {
      ok: false,
      status: 0,
      summary: err?.message || 'Network/CORS error',
    };
  }
}

export interface ThrottledQueueCallbacks<T> {
  onStart?: (item: T, index: number) => void;
  onSuccess?: (item: T, index: number) => void;
  onError?: (item: T, index: number, error: unknown) => void;
  onCancel?: (item: T, index: number) => void;
}

/**
 * Execute async tasks over items with strict concurrency cap (1..2).
 * Single-item failures never abort the rest of the queue.
 */
export async function runThrottledQueue<T>(
  items: T[],
  concurrency: number,
  worker: (item: T, index: number, signal: AbortSignal) => Promise<void>,
  signal: AbortSignal,
  callbacks: ThrottledQueueCallbacks<T> = {}
): Promise<void> {
  const limit = Math.min(2, Math.max(1, Math.floor(concurrency || 1)));
  let nextIndex = 0;

  async function runWorker(): Promise<void> {
    while (true) {
      if (signal.aborted) return;
      const idx = nextIndex++;
      if (idx >= items.length) return;
      const item = items[idx];
      callbacks.onStart?.(item, idx);
      try {
        await worker(item, idx, signal);
        if (signal.aborted) {
          callbacks.onCancel?.(item, idx);
          return;
        }
        callbacks.onSuccess?.(item, idx);
      } catch (err: any) {
        if (signal.aborted || err?.name === 'AbortError') {
          callbacks.onCancel?.(item, idx);
          return;
        }
        callbacks.onError?.(item, idx, err);
      }
    }
  }

  const workers = Array.from({ length: Math.min(limit, items.length) }, () => runWorker());
  await Promise.all(workers);
}
