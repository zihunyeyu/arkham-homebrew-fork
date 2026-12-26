import { requestWorkspace, type WorkspaceBinding } from './workspace-request';
import type { TemplateCard } from '@/config/cardTemplates';

export interface TemplateSummary {
  id: string;
  name: string;
  type: string;
  version: string;
  revision: string;
}

export interface SavedTemplate extends TemplateSummary {
  card: TemplateCard;
}

const url = '/api/card-templates';

export const TemplateService = {
  list(binding: WorkspaceBinding) {
    return requestWorkspace<{items: TemplateSummary[]; errors: string[]}>(url, binding);
  },
  read(id: string, binding: WorkspaceBinding) {
    return requestWorkspace<SavedTemplate>(url + '/' + id, binding);
  },
  save(name: string, card: TemplateCard, original: TemplateSummary | undefined, binding: WorkspaceBinding) {
    return requestWorkspace<TemplateSummary>(original ? url + '/' + original.id : url, binding, {
      method: original ? 'PUT' : 'POST', data: { name, card, revision: original?.revision }
    });
  },
  async remove(item: TemplateSummary, binding: WorkspaceBinding) {
    await requestWorkspace(url + '/' + item.id, binding, {
      method: 'DELETE', params: { revision: item.revision }
    });
  }
};
