export type AuthType = 'none' | 'bearer' | 'custom-header';
export type PayloadMode = 'json-envelope' | 'multipart-form';
export type ImageExportFormat = 'webp' | 'png';
export type SelectionMode = 'single' | 'package' | 'multi';

export const PUSH_SCHEMA_VERSION = 'arkham-homebrew-push/v1' as const;

export interface PushTargetProfile {
  id: string;
  name: string;
  endpointUrl: string;
  pingUrl: string;
  authType: AuthType;
  authToken: string;
  customHeaderName: string;
  customHeaderValue: string;
  payloadMode: PayloadMode;
  customMetaJson: string;
  concurrency: 1 | 2;
  useProxy: boolean;
}

export interface StandardPackMeta {
  code: string;
  name: string;
  description?: string;
  author?: string;
  language?: string;
  version?: string;
  slug?: string;
}

export interface StandardCardSummary {
  path: string;
  name: string;
  type: string;
  code: string;
  double_sided: boolean;
  position: number;
  error?: string;
}

export interface RelatedCardHint {
  path: string;
  name: string;
  type: string;
  reason: string;
}

export interface StandardInspectResult {
  pack: StandardPackMeta;
  cards: StandardCardSummary[];
  related_cards: RelatedCardHint[];
}

export interface StandardRenderedCard {
  code: string;
  pack: StandardPackMeta;
  card: Record<string, any>;
  cards: Record<string, any>[];
  double_sided: boolean;
  images: {
    front: string;
    back?: string;
  };
  filenames: {
    front: string;
    back: string | null;
  };
}

export interface StandardPushEnvelope {
  schema: typeof PUSH_SCHEMA_VERSION;
  pack: StandardPackMeta;
  card: Record<string, any>;
  images: {
    front: string;
    back?: string;
  };
  meta: Record<string, unknown>;
}

export interface PushResponseSummary {
  ok: boolean;
  status: number;
  summary: string;
  skipped?: boolean;
}

export type QueueItemStatus =
  | 'pending'
  | 'rendering'
  | 'pushing'
  | 'success'
  | 'error'
  | 'cancelled';

export interface PushQueueItem {
  path: string;
  name: string;
  type: string;
  code: string;
  position: number;
  doubleSided: boolean;
  status: QueueItemStatus;
  httpStatus?: number;
  message?: string;
  rendered?: StandardRenderedCard;
}
