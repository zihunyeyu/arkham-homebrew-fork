import type { CardData } from '@/api/types';
import type { ContentPackageCard, ContentPackageFile } from '@/types/content-package';

export type PackageCardSource = CardData & { content_hash?: string; card_number?: string };

export interface PackageCardStatus {
  version: string;
  previewImage?: string;
  isGenerating: boolean;
  generationError?: string;
  contentHash?: string;
  modified?: boolean;
  name?: string;
  cardNumber?: string;
}

interface PreviewServices {
  statuses: Map<string, PackageCardStatus>;
  read: (filename: string) => Promise<PackageCardSource>;
  generate: (
    card: PackageCardSource,
    thumbnail: true,
    context: { package_path: string; card_filename: string }
  ) => Promise<{ image: string }>;
  versionError: () => string;
  renderError: () => string;
}

// 名称、编号、上传和印刷依赖整包版本信息。只为视口附近的卡牌生成缩略图。
export function createPackagePreviewQueue({ statuses, read, generate, versionError, renderError }: PreviewServices) {
  const pendingVersions = new Map<string, ContentPackageCard>();
  const checkedCards = new Map<string, ContentPackageCard>();
  const visible = new Set<string>();
  let running = false;
  let paused = false;
  let generation = 0;
  let pack: ContentPackageFile | undefined;
  let renderPreviews = false;

  const abort = () => {
    generation++;
    pendingVersions.clear();
    checkedCards.clear();
    for (const status of statuses.values()) {
      status.isGenerating = false;
    }
  };

  const refresh = (nextPack: ContentPackageFile, showPreviews: boolean) => {
    abort();
    if (pack?.path !== nextPack.path) {
      statuses.clear();
    } else {
      // 文件插画、图标和外部编辑可能不改变 content_hash。刷新时同步撤下旧图。
      for (const status of statuses.values()) {
        status.previewImage = undefined;
        status.generationError = undefined;
      }
    }
    pack = nextPack;
    renderPreviews = showPreviews;
    for (const card of pack.cards || []) {
      pendingVersions.set(card.filename, card);
    }
    return process();
  };

  const nextCard = () => {
    if (paused) return;
    if (renderPreviews) {
      for (const filename of visible) {
        const pending = pendingVersions.get(filename);
        if (pending) return pending;
        const checked = checkedCards.get(filename);
        const status = statuses.get(filename);
        if (checked && status?.version === '2.0' && !status.previewImage && !status.generationError) {
          return checked;
        }
      }
    }
    return pendingVersions.values().next().value;
  };

  const loadCard = async (card: ContentPackageCard, current: number, { path }: ContentPackageFile) => {
    const { filename } = card;
    const parsed = await read(filename);
    if (current !== generation) return;

    const contentHash = parsed.content_hash;
    const version = parsed.version || '1.0';
    const render = !paused && renderPreviews && visible.has(filename) && version === '2.0';
    statuses.set(filename, {
      version,
      isGenerating: render,
      contentHash,
      modified: !!card.layout_image_dirty || !!(contentHash && contentHash !== card.uploaded_hash),
      cardNumber: card.layout?.card_number ?? parsed.card_number ?? parsed.card_sequence ?? '',
      name: parsed.name || ''
    });
    checkedCards.set(filename, card);
    if (!render) return;

    const result = await generate(parsed, true, { package_path: path, card_filename: filename });
    if (current !== generation) return;
    if (!result?.image) throw new Error('缩略图为空');
    const status = statuses.get(filename)!;
    status.previewImage = result.image;
    status.isGenerating = false;
  };

  const process = async () => {
    if (running || !pack) return;
    running = true;
    try {
      // 同一编辑器只保留一个请求。切包或刷新后，旧请求结束时直接处理新队列。
      let card = nextCard();
      while (card) {
        const current = generation;
        const { filename } = card;
        pendingVersions.delete(filename);
        try {
          await loadCard(card, current, pack);
        } catch {
          if (current === generation) {
            if (checkedCards.has(filename)) {
              const status = statuses.get(filename)!;
              status.isGenerating = false;
              status.generationError = renderError();
            } else {
              statuses.set(filename, {
                version: '1.0', isGenerating: false, modified: false,
                generationError: versionError()
              });
            }
            // 仅失败时退避，避免后端不可用时连续请求。
            await new Promise(resolve => setTimeout(resolve, 500));
          }
        }
        card = nextCard();
      }
    } finally {
      running = false;
    }
  };

  const setPaused = (value: boolean) => {
    paused = value;
    if (!paused) return process();
  };

  return { visible, refresh, process, abort, setPaused };
}
