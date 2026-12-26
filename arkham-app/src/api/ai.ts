import { requestWorkspace, type WorkspaceBinding } from './workspace-request'

export interface AISettings {
  workspace: string
  revision: string
  provider: 'off' | 'local' | 'cloud'
  baseUrl: string
  model: string
  hasKey: boolean
  instructions: string
  prompts: Record<string, string>
}

export interface AIDetectResult {
  provider: 'local' | 'cloud'
  vendor: string
  baseUrl: string
  models: string[]
  recommendedModel: string
}

export interface TranslationInput {
  field?: string
  text: string
  role: 'title' | 'rules' | 'trait' | 'flavor'
  terms?: Record<string, string>
}

export interface TranslationIssue {
  index: number
  line: number
  code: 'markup' | 'number' | 'icon' | 'line' | 'empty' | 'keyword'
  message: string
}

export type ValidationInput = TranslationInput & { translation?: string }

export interface TranslationResult {
  translations: string[]
  cached: number
  sent: number
  local?: number
  tokens: number | null
}

export type TranslationFailure = Error & {
  reason?: string
  issues?: TranslationIssue[]
  partial?: { index: number; translation: string }[]
}

function request<T>(binding: WorkspaceBinding, path: string, method = 'GET', data?: object) {
  return requestWorkspace<T>('/api/ai/' + path, binding, {
    method, data, timeout: ['settings', 'validate'].includes(path) ? 15000 : 105000,
  })
}

export function getAISettings(binding: WorkspaceBinding) {
  return request<AISettings>(binding, 'settings')
}
export function saveAISettings(binding: WorkspaceBinding, settings: AISettings & { apiKey?: string; clearKey?: boolean }) {
  const { revision, provider, baseUrl, model, instructions, apiKey, clearKey } = settings
  return request<AISettings>(binding, 'settings', 'PUT', { revision, provider, baseUrl, model, instructions, apiKey, clearKey })
}
export function testAISettings(binding: WorkspaceBinding, revision: string) {
  return request<{ok: boolean}>(binding, 'test', 'POST', { revision })
}
export function detectAISettings(binding: WorkspaceBinding, params: {
  revision: string
  baseUrl: string
  apiKey?: string
  clearKey?: boolean
  model?: string
}) {
  return request<AIDetectResult>(binding, 'detect', 'POST', params)
}
export async function translateFields(binding: WorkspaceBinding, settings: AISettings, source: string, target: string, fields: TranslationInput[]) {
  try {
    return await request<TranslationResult>(binding, 'translate', 'POST', { revision: settings.revision, source, target, fields })
  } catch (e) {
    const failure = e as TranslationFailure
    if (Array.isArray(failure.partial)) {
      const failed = new Set(failure.issues?.map(issue => issue?.index))
      const seen = new Set<number>()
      for (const value of failure.partial) {
        if (!value || !Number.isInteger(value.index) || value.index < 0 || value.index >= fields.length ||
          typeof value.translation !== 'string' || !value.translation.trim() || failed.has(value.index) || seen.has(value.index)) {
          delete failure.partial
          break
        }
        seen.add(value.index)
      }
    }
    throw e
  }
}
export function validateFields(binding: WorkspaceBinding, source: string, target: string, fields: ValidationInput[]) {
  return request<{ issues: TranslationIssue[] }>(binding, 'validate', 'POST', { source, target, fields })
}
