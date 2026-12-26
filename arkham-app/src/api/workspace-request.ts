import { shallowRef } from 'vue'
import { matchesWorkspace } from '@/utils/workspaceSession'
import { uiText } from '@/locales'
import { toolText } from '@/locales/translationTools'

export interface WorkspaceBinding {
  readonly path: string
}

const active = shallowRef<WorkspaceBinding>({ path: '' })

export function setWorkspaceBinding(path: string) {
  active.value = { path }
}

export function currentWorkspaceBinding() {
  return active.value
}

function workspaceChangedError() {
  return Object.assign(new Error(toolText('workspaceChanged')), {
    code: 6002, status: 409, reason: 'workspace_changed',
  })
}

export function isWorkspaceChangedError(error: unknown): error is Error & { reason: 'workspace_changed' } {
  return error instanceof Error && 'reason' in error && error.reason === 'workspace_changed'
}

export function assertWorkspaceBinding(binding: WorkspaceBinding) {
  if (binding !== active.value) throw workspaceChangedError()
}

export async function requestWorkspace<T>(path: string, binding: WorkspaceBinding, options: {
  method?: string
  data?: object
  params?: Record<string, string>
  timeout?: number
  allowEmpty?: boolean
} = {}): Promise<T> {
  assertWorkspaceBinding(binding)
  if (!binding.path && !options.allowEmpty) throw workspaceChangedError()
  const query = options.params ? '?' + new URLSearchParams(options.params) : ''
  const data = options.data
  const multipart = data instanceof FormData
  // Do not send credentials or card text through HTTP debug interceptors.
  const response = await fetch(path + query, {
    method: options.method ?? 'GET',
    cache: 'no-store',
    signal: AbortSignal.timeout(options.timeout ?? 15000),
    headers: {
      ...(multipart ? {} : { 'Content-Type': 'application/json' }),
      'X-Card-Editor': '1',
      'X-Workspace-Path': encodeURIComponent(binding.path),
    },
    body: multipart ? data : data && JSON.stringify(data),
  })
  const payload = await response.json()
  assertWorkspaceBinding(binding)
  const actual = payload.data?.workspace_path
  const matches = typeof actual === 'string' &&
    (binding.path ? matchesWorkspace(binding.path, actual) : actual === '')
  if (!response.ok || payload.code !== 0) {
    if (response.status === 409 && payload.data?.reason === 'workspace_changed') throw workspaceChangedError()
    const { issues, partial } = payload.data ?? {}
    const hasPartial = response.ok && payload.code === 6002 && Array.isArray(issues) && Array.isArray(partial)
    if (hasPartial && !matches) throw workspaceChangedError()
    throw Object.assign(new Error(payload.msg || uiText('请求失败', 'Request failed')), {
      status: response.status, code: payload.code, issues,
      ...(hasPartial ? { partial } : {}),
    })
  }
  if (!matches) throw workspaceChangedError()
  return payload.data as T
}
