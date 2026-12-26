<template>
  <div class="image-pane" :class="{ rows }" :style="{ width: typeof width === 'number' ? width + 'px' : width }">
    <div class="pane-header">
      <div class="preview-heading" :class="{ 'has-switch': canFlip }">
        <span class="pane-title">{{ $t('workspaceMain.imagePreview.title') }}</span>
        <div v-if="canFlip" class="face-strip">
          <button v-for="side in sides" :key="side" type="button"
            :aria-pressed="side === currentDisplaySide" @click="switchSide(side)">
            <img v-if="!paired && isDoubleSided && faceImage(side)" :src="faceImage(side)" alt="" draggable="false" />
            {{ sideLabel(side) }}
          </button>
        </div>
        <div v-show="rows" ref="rowControls" class="row-controls"></div>
        <n-space align="center" :size="4" :wrap="false" class="preview-actions">
          <n-button v-if="docked && canSplit" size="small" quaternary @click="$emit('switch-layout')"
            :title="layoutLabel" :aria-label="layoutLabel">
            <svg width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6">
              <rect x="2" y="3" width="16" height="14" rx="2" />
              <path :d="rows ? 'M10 3V17' : 'M2 10H18'" />
            </svg>
          </n-button>
          <n-button v-if="docked && displayedImage" size="small" quaternary @click="$emit('expand')"
            :title="t('workspaceMain.imagePreview.controls.expand')"
            :aria-label="t('workspaceMain.imagePreview.controls.expand')">
            <n-icon :component="ExpandOutline" />
          </n-button>
          <n-button :title="$t('workspaceMain.modals.close')" :aria-label="$t('workspaceMain.modals.close')"
            size="tiny" quaternary @click="$emit('toggle')">
            <n-icon :component="Close" />
          </n-button>
        </n-space>
      </div>
    </div>

    <div class="image-content">
      <!-- 双面卡牌切换按钮 - 仅PC端显示 -->
      <div v-if="isDoubleSided && !isMobile && !docked" class="card-side-switch">
        <n-button-group size="small">
          <n-button
            :type="currentDisplaySide === 'front' ? 'primary' : 'default'"
            @click="switchSide('front')"
          >
            {{ $t('workspaceMain.imagePreview.frontSide') }}
          </n-button>
          <n-button
            :type="currentDisplaySide === 'back' ? 'primary' : 'default'"
            @click="switchSide('back')"
          >
            {{ $t('workspaceMain.imagePreview.backSide') }}
          </n-button>
        </n-button-group>
      </div>

      <!-- 加载动画 - 卡牌形状毛玻璃背景 -->
      <div v-if="props.isLoading" class="card-loading-animation">
        <div class="card-shape">
          <div class="card-content">
            <div class="loading-spinner"></div>
            <div class="loading-text">{{ $t('workspaceMain.imagePreview.loadingText') }}</div>
          </div>
        </div>
      </div>

      <template v-else-if="displayedImage">
        <div ref="canvasArea" class="canvas-area" :class="{ paired }">
          <div v-for="side in visibleSides" :key="side" class="image-viewer" :data-side="side"
            :class="{ 'is-dragging': isDragging && side === currentDisplaySide, 'is-mobile': isMobile }"
            :role="paired ? 'button' : undefined" :tabindex="paired || layoutEditMode ? 0 : undefined"
            :aria-pressed="paired ? side === currentDisplaySide : undefined"
            :style="{ '--ratio': views[side].ratio }"
            @click="switchSide(side)" @keydown.enter.prevent="switchSide(side)" @keydown.space="handleViewerSpace($event, side)"
            @wheel="handleImageWheel($event, side)" @mousedown="startImageDrag($event, side)" @auxclick.prevent
            @touchstart="handleTouchStart"
            @touchmove="handleTouchMove"
            @touchend="handleTouchEnd"
            @touchcancel="handleTouchEnd"
          >
            <div
              class="preview-stage"
              :style="{
                transform: `translate(${views[side].x}px, ${views[side].y}px) scale(${views[side].scale})`,
                '--edge': 2 / views[side].scale + 'px',
                transformOrigin: 'center center'
              }"
            >
              <img
                :src="displayStageImage(side)"
                :alt="sideLabel(side)"
                :style="{
                  cursor: isMobile ? 'default' : (layoutEditMode ? 'crosshair' : 'grab')
                }"
                draggable="false"
                class="preview-image"
                @load="onImageLoad($event, side)"
              />
              <CardVectorLayer
                v-if="sideVectorPreview(side)"
                :preview="sideVectorPreview(side)"
                @ready-change="(ok) => { vectorReady[side] = ok; }"
              />
              <CardLayoutOverlay
                v-if="active && layoutEditMode && !isMobile && sideTextLayout(side)"
                :key="imageKey ?? undefined"
                :layout="visibleLayout[side]!"
                :snap="snapEnabled"
                :selected-indices="side === currentDisplaySide ? selectedIndices : []"
                :overrides="sideOverrides(side)"
                :space-pan="spacePressed"
                @select="(indices, label) => handleOverlaySelect(side, indices, label)"
                @nudge="(dx, dy) => handleOverlayNudge(side, dx, dy)"
              />
            </div>
          </div>
        </div>
        <CardLayoutToolbar
          v-if="layoutEditMode && !isMobile && sideTextLayout(currentDisplaySide)"
          :selected-indices="selectedIndices"
          :selection-label="displaySelectionLabel"
          :snap="snapEnabled"
          :block-count="arrangedBlockCount"
          @toggle-snap="snapEnabled = !snapEnabled"
          @arrange="handleArrange"
          @nudge="(dx, dy) => handleOverlayNudge(currentDisplaySide, dx, dy)"
          :selection-width="selectionWidth"
          :current="activeOverrideDraft"
          :overrides-count="activeSideOverrides.length"
          :is-rendering="props.isLayoutRendering"
          :can-sync-other-side="canSyncOtherSide"
          :other-side-label="otherSideLabel"
          @patch="handleToolbarPatch"
          @reset-current="handleResetCurrent"
          @clear-all="handleClearAll"
          @clear-selection="clearSelection"
          @sync-current-to-other="syncOverrides(true)"
          @sync-all-to-other="syncOverrides(false)"
        />
        <Teleport v-if="!isMobile && rowControls" :to="rowControls" :disabled="!rows">
          <div class="image-controls">
            <n-button-group size="small">
              <n-button @click="zoomIn" :title="$t('workspaceMain.imagePreview.controls.zoomIn')"
                :aria-label="$t('workspaceMain.imagePreview.controls.zoomIn')">
                <n-icon :component="AddOutline" />
              </n-button>
              <n-button @click="resetImageView">
                {{ Math.round(activeView.scale * 100) }}%
              </n-button>
              <n-button @click="zoomOut" :title="$t('workspaceMain.imagePreview.controls.zoomOut')"
                :aria-label="$t('workspaceMain.imagePreview.controls.zoomOut')">
                <n-icon :component="RemoveOutline" />
              </n-button>
              <n-button @click="fitToContainer" :aria-label="t('workspaceMain.imagePreview.controls.fitToWindow')" :title="$t('workspaceMain.imagePreview.controls.fitToWindow')">
                <n-icon :component="ScanOutline" />
                <span class="tool-label">{{ $t('workspaceMain.imagePreview.controls.fitToWindow') }}</span>
              </n-button>
              <n-button @click="copyImageToClipboard" :loading="isCopying" :aria-label="t('workspaceMain.imagePreview.controls.copyImage')"
                :title="$t('workspaceMain.imagePreview.controls.copyImage')">
                <n-icon :component="CopyOutline" />
                <span class="tool-label">{{ $t('workspaceMain.imagePreview.controls.copyImage') }}</span>
              </n-button>
              <n-button
                v-if="sideTextLayout(currentDisplaySide)"
                :type="layoutEditMode ? 'primary' : 'default'"
                @click="toggleLayoutEditMode"
                data-layout-toggle
                :aria-pressed="layoutEditMode"
                :title="layoutEditLabel"
                :aria-label="layoutEditLabel"
              >
                <n-icon class="compact-icon" :component="TextOutline" />
                <span class="tool-label">{{ layoutEditLabel }}</span>
              </n-button>
              <n-button
                v-if="layoutEditMode && isDoubleSided && props.rows && props.canFlip"
                :type="singleFocusInEdit ? 'primary' : 'default'"
                secondary
                @click="toggleSingleFocus"
                data-layout-focus
                :aria-pressed="singleFocusInEdit"
                :title="lt(singleFocusInEdit ? 'paired' : 'single')"
                :aria-label="lt(singleFocusInEdit ? 'paired' : 'single')"
              >
                <n-icon class="compact-icon" :component="singleFocusInEdit ? BrowsersOutline : ScanOutline" />
                <span class="tool-label">{{ lt(singleFocusInEdit ? 'single' : 'paired') }}</span>
              </n-button>
              <n-button
                v-if="layoutEditMode && docked"
                :type="props.formCollapsed ? 'primary' : 'default'"
                secondary
                @click="$emit('toggle-form-collapse')"
                :title="lt(props.formCollapsed ? 'expand' : 'collapse')"
                :aria-label="lt(props.formCollapsed ? 'expand' : 'collapse')"
              >
                <n-icon class="compact-icon" :component="props.formCollapsed ? ExpandOutline : ContractOutline" />
                <span class="tool-label">{{ lt(props.formCollapsed ? 'expand' : 'collapse') }}</span>
              </n-button>
            </n-button-group>
          </div>
        </Teleport>
      </template>

      <!-- 空状态占位符 -->
      <div v-else class="image-placeholder">
        <n-empty :description="$t('workspaceMain.imagePreview.emptyText')" size="large">
          <template #icon>
            <n-icon :component="ImageOutline" />
          </template>
        </n-empty>
      </div>


      <!-- 移动端简化控制 - 显示双面切换按钮 -->
      <div v-if="displayedImage && isMobile" class="mobile-controls">
        <div class="mobile-card-side-switch">
          <n-button-group size="medium">
            <n-button v-if="isDoubleSided"
              :type="currentDisplaySide === 'front' ? 'primary' : 'default'"
              @click="switchSide('front')"
              round
            >
              {{ $t('workspaceMain.imagePreview.frontSide') }}
            </n-button>
            <n-button
              v-if="isDoubleSided"
              :type="currentDisplaySide === 'back' ? 'primary' : 'default'"
              @click="switchSide('back')"
              round
            >
              {{ $t('workspaceMain.imagePreview.backSide') }}
            </n-button>
            <n-button @click="fitToContainer">
              {{ $t('workspaceMain.imagePreview.controls.fitToWindow') }}
            </n-button>
          </n-button-group>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, shallowReactive, computed, onMounted, onUnmounted, watch, nextTick } from 'vue';
import { ExpandOutline, ScanOutline, ImageOutline, Close, AddOutline, RemoveOutline, CopyOutline, TextOutline, BrowsersOutline, ContractOutline } from '@vicons/ionicons5';
import { useMessage } from 'naive-ui';
import { useI18n } from 'vue-i18n';
import CardLayoutOverlay from './CardLayoutOverlay.vue';
import CardLayoutToolbar from './CardLayoutToolbar.vue';
import CardVectorLayer from './CardVectorLayer.vue';
import { applyMoves, arrangeBlocks, bounds, canArrange, clampMove, pendingLayout, selectedBlocks, selectionKey,
  type Arrangement, type Delta, type Move } from '@/utils/cardLayout';
import { useLayoutText } from '@/utils/cardLayoutMessages';
import type { CardTextLayout, CardVectorPreview, TextLayoutOverride } from '@/api/types';

interface Props {
  width: number | string;
  currentImage: string | { front: string; back?: string };
  // 新增：用于识别图片是否为新文件的唯一标识
  imageKey: string | null;
  // 新增：当前要显示的面
  currentSide: 'front' | 'back';
  // 新增：是否显示加载动画
  isLoading?: boolean;
  isMobile?: boolean;
  active?: boolean;
  docked?: boolean;
  canSplit?: boolean;
  canFlip?: boolean;
  rows?: boolean;
  textLayout?: { front?: CardTextLayout; back?: CardTextLayout };
  vectorPreview?: { front?: CardVectorPreview; back?: CardVectorPreview };
  layoutOverrides?: { front?: TextLayoutOverride[]; back?: TextLayoutOverride[] };
  isLayoutRendering?: boolean;
  formCollapsed?: boolean;
}

const props = withDefaults(defineProps<Props>(), { active: true });

const emit = defineEmits<{
  'toggle': [];
  'expand': [];
  'switch-layout': [];
  'update-side': [side: 'front' | 'back'];
  'update-layout-overrides': [side: 'front' | 'back', overrides: TextLayoutOverride[], group?: string];
  'layout-mode-change': [active: boolean];
  'toggle-form-collapse': [];
}>();

const message = useMessage();
const { t } = useI18n();
const lt = useLayoutText();

// 移动端检测
const isMobile = computed(() => props.isMobile);
const rowControls = ref<HTMLElement | null>(null);

// 双面卡牌状态
const currentDisplaySide = computed(() => props.currentSide);

// 移动端触摸状态
const touchStartDistance = ref(0);
const touchStartScale = ref(1);
const touchStartX = ref(0);
const touchStartY = ref(0);
const touchStartOffsetX = ref(0);
const touchStartOffsetY = ref(0);
const isTouching = ref(false);

const switchSide = (side: 'front' | 'back') => {
  if (side !== currentDisplaySide.value) emit('update-side', side);
};

// 判断是否为双面卡牌
const isDoubleSided = computed(() => {
  return typeof props.currentImage === 'object' && !!props.currentImage.back;
});

type Side = Props['currentSide'];
const sides: Side[] = ['front', 'back'];
// 排版微调开关需在 paired computed 之前声明，避免双面卡已加载后关闭再重开预览时触发 TDZ ReferenceError
const layoutEditMode = ref(false);
const singleFocusInEdit = ref(true);
const paired = computed(() => props.rows && props.canFlip && isDoubleSided.value && !(layoutEditMode.value && singleFocusInEdit.value));
const visibleSides = computed(() => paired.value ? sides : [currentDisplaySide.value]);
const layoutLabel = computed(() => t(props.rows ? 'workspaceMain.imagePreview.split' : 'workspaceMain.imagePreview.stack'));
const sideLabel = (side: Side) => props.canFlip || isDoubleSided.value
  ? t('workspaceMain.imagePreview.' + side + 'Side')
  : t('workspaceMain.imagePreview.title');
const faceImage = (side: Side) => {
  const image = props.currentImage;
  return typeof image === 'string' ? image : image[side] || image.front;
};
const displayedImage = computed(() => faceImage(currentDisplaySide.value));

const createView = () => ({ ratio: .71, scale: 1, x: 0, y: 0, manual: false });
const views = reactive({ front: createView(), back: createView() });
const activeView = computed(() => views[currentDisplaySide.value]);
const canvasArea = ref<HTMLElement>();
const isDragging = ref(false);
const isCopying = ref(false);

let dragSide: Side = 'front';
let dragStartX = 0;
let dragStartY = 0;
let dragStartOffsetX = 0;
let dragStartOffsetY = 0;
let dragAnimationFrameId: number;

// The viewer changes size when switching orientation, hiding the sidebar or loading a new card.
const observer = new ResizeObserver(() => fitAutomaticView());
watch(canvasArea, (element, previous) => {
  if (previous) observer.unobserve(previous);
  if (element) observer.observe(element);
}, { flush: 'post' });

// 将 JPEG Blob 转为 PNG Blob（其他类型原样返回）
const convertBlobToPng = async (blob: Blob): Promise<Blob> => {
  // 仅在 JPG/JPEG 时进行转换
  const isJpeg = /^image\/jpe?g$/i.test(blob.type);
  if (!isJpeg) return blob;

  // 优先使用 createImageBitmap，失败则回退到 <img>
  try {
    const bitmap = await (window as any).createImageBitmap?.(blob);
    if (bitmap) {
      const canvas = document.createElement('canvas');
      canvas.width = bitmap.width;
      canvas.height = bitmap.height;
      const ctx = canvas.getContext('2d');
      if (!ctx) throw new Error('Canvas context not available');
      ctx.drawImage(bitmap, 0, 0);
      const pngBlob: Blob = await new Promise((resolve, reject) => {
        canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('PNG conversion failed'))), 'image/png');
      });
      return pngBlob;
    }
  } catch (e) {
    // fallthrough to <img> fallback
  }

  // Fallback: 使用 <img> + objectURL
  const url = URL.createObjectURL(blob);
  try {
    const img = new Image();
    // 对于 blob: URL 跨域设置无影响，保持安全
    const loadPromise = new Promise<HTMLImageElement>((resolve, reject) => {
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error('Image load failed'));
    });
    img.src = url;
    await loadPromise;
    const canvas = document.createElement('canvas');
    canvas.width = img.naturalWidth || img.width;
    canvas.height = img.naturalHeight || img.height;
    const ctx = canvas.getContext('2d');
    if (!ctx) throw new Error('Canvas context not available');
    ctx.drawImage(img, 0, 0);
    const pngBlob: Blob = await new Promise((resolve, reject) => {
      canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('PNG conversion failed'))), 'image/png');
    });
    return pngBlob;
  } finally {
    URL.revokeObjectURL(url);
  }
};

// 复制图片到剪贴板（JPG 时自动转为 PNG）
const copyImageToClipboard = async () => {
  if (!displayedImage.value || isCopying.value) return;

  try {
    isCopying.value = true;

    // 检查浏览器是否支持 Clipboard API
    if (!navigator.clipboard || !navigator.clipboard.write) {
      message.warning(t('workspaceMain.imagePreview.messages.copyNotSupported'));
      return;
    }

    // 获取图片数据
    const response = await fetch(displayedImage.value);
    if (!response.ok) {
      throw new Error('获取图片失败');
    }

    const blob = await response.blob();

    // 检查是否为图片类型
    if (!blob.type.startsWith('image/')) {
      throw new Error('不是有效的图片格式');
    }

    // JPG 转 PNG（解决部分浏览器/站点复制 JPG 的限制）
    const targetBlob = await convertBlobToPng(blob);

    // 复制到剪贴板
    await navigator.clipboard.write([
      new ClipboardItem({
        [targetBlob.type]: targetBlob
      })
    ]);

    message.success(t('workspaceMain.imagePreview.messages.copySuccess'));
  } catch (error) {
    console.error('复制图片失败:', error);

    // 如果是权限错误，给出特殊提示
    if (error instanceof Error && error.name === 'NotAllowedError') {
      message.error(t('workspaceMain.imagePreview.messages.copyPermissionDenied'));
    } else if (error instanceof Error && error.message.includes('获取图片失败')) {
      message.error(t('workspaceMain.imagePreview.messages.copyImageFetchFailed'));
    } else if (error instanceof Error && error.message.includes('不是有效的图片格式')) {
      message.error(t('workspaceMain.imagePreview.messages.copyInvalidFormat'));
    } else {
      message.error(t('workspaceMain.imagePreview.messages.copyFailed'));
    }
  } finally {
    isCopying.value = false;
  }
};

// 使用布局尺寸，避免弹窗入场动画影响缩放比例。图片本身保持原始尺寸。
const fitSide = (side: Side) => {
  const container = canvasArea.value?.querySelector<HTMLElement>(`[data-side="${side}"]`);
  const img = container?.querySelector<HTMLImageElement>('.preview-image');
  if (!container || !img?.naturalWidth || !img.naturalHeight) return;
  const width = container.clientWidth - 24;
  const height = container.clientHeight - 16;
  if (width <= 0 || height <= 0) return;
  const view = views[side];
  view.manual = false;
  view.scale = Math.min(width / img.naturalWidth, height / img.naturalHeight, 1);
  view.x = view.y = 0;
};

const fitToContainer = () => fitSide(currentDisplaySide.value);
const fitAutomaticView = () => {
  for (const side of visibleSides.value) {
    if (!views[side].manual) fitSide(side);
  }
};
function onImageLoad(event: Event, side: Side) {
  const image = event.target as HTMLImageElement;
  if (image.naturalHeight) views[side].ratio = image.naturalWidth / image.naturalHeight;
  nextTick(fitAutomaticView);
}
watch(currentDisplaySide, fitAutomaticView, { flush: 'post' });
watch([() => props.rows, paired], () => {
  views.front.manual = views.back.manual = false;
  nextTick(fitAutomaticView);
});

// 【修复】鼠标滚轮缩放 - PC端专用
const handleImageWheel = (event: WheelEvent, side: Side) => {
  // 如果是移动端，阻止PC端的滚轮缩放
  if (isMobile.value) return;

  event.preventDefault();
  switchSide(side);
  const view = views[side];
  view.manual = true;
  const delta = event.deltaY > 0 ? -0.1 : 0.1;
  view.scale = Math.max(0.1, Math.min(5, view.scale + delta));
};

// 【核心修改】放大 - 标记为用户控制
const zoomIn = () => {
  activeView.value.manual = true;
  activeView.value.scale = Math.min(5, activeView.value.scale + 0.2);
};

// 【核心修改】缩小 - 标记为用户控制
const zoomOut = () => {
  activeView.value.manual = true;
  activeView.value.scale = Math.max(0.1, activeView.value.scale - 0.2);
};

// 【核心修改】重置视图 - 标记为用户控制
const resetImageView = () => {
  activeView.value.manual = true;
  activeView.value.scale = 1;
  activeView.value.x = 0;
  activeView.value.y = 0;
};

// 排版微调状态
const spacePressed = ref(false);
const selectedIndices = ref<number[]>([]);
const selectionLabel = ref('');
const selectionSide = ref<Side>();
const snapEnabled = ref(true);
const renderedOverrides = shallowReactive<{ front: TextLayoutOverride[]; back: TextLayoutOverride[] }>({ front: [], back: [] });
const visibleLayout = computed(() => {
  const front = props.textLayout?.front;
  const back = props.textLayout?.back;
  return {
    front: front && pendingLayout(front, renderedOverrides.front, sideOverrides('front')),
    back: back && pendingLayout(back, renderedOverrides.back, sideOverrides('back')),
  };
});

const sideTextLayout = (side: Side): CardTextLayout | undefined => visibleLayout.value[side];
const activeBlocks = computed(() => {
  const layout = sideTextLayout(currentDisplaySide.value);
  return layout ? selectedBlocks(layout, selectedIndices.value) : [];
});
const arrangedBlockCount = computed(() =>
  canArrange(activeBlocks.value, selectedIndices.value) ? activeBlocks.value.length : 0,
);
const displaySelectionLabel = computed(() => arrangedBlockCount.value
  ? activeBlocks.value.map(({ text }) => {
      const snippet = Array.from(text.trim().replace(/\s+/g, ' '));
      return snippet.length > 14 ? snippet.slice(0, 14).join('') + '…' : snippet.join('');
    }).join(' · ')
  : selectionLabel.value);
const sideVectorPreview = (side: Side): CardVectorPreview | undefined => props.vectorPreview?.[side];
const vectorReady = reactive({ front: false, back: false });
const displayStageImage = (side: Side): string => {
  const vp = sideVectorPreview(side);
  if (vp && vectorReady[side] && vp.base_image) {
    return vp.base_image;
  }
  return faceImage(side);
};
const sideOverrides = (side: Side): TextLayoutOverride[] => props.layoutOverrides?.[side] || [];
const activeSideOverrides = computed(() => sideOverrides(currentDisplaySide.value));
const layoutEditLabel = computed(() => {
  const count = activeSideOverrides.value.length;
  return count ? `${lt('layout')} (${count})` : lt('layout');
});
const otherSide = computed<Side>(() => (currentDisplaySide.value === 'front' ? 'back' : 'front'));
const otherSideLabel = computed(() => sideLabel(otherSide.value));
const canSyncOtherSide = computed(() => {
  if (!isDoubleSided.value) return false;
  const targetLayout = sideTextLayout(otherSide.value);
  return !!targetLayout?.blocks?.length;
});

const activeOverrideDraft = computed<Partial<TextLayoutOverride>>(() => {
  if (!selectedIndices.value.length) return {};
  const key = selectionKey(selectedIndices.value);
  const existing = activeSideOverrides.value.find((ov) => selectionKey(ov.indices) === key);
  return existing || {};
});

const selectionWidth = computed(() => {
  const layout = sideTextLayout(currentDisplaySide.value);
  if (!layout || !selectedIndices.value.length) return 120;
  const set = new Set(selectedIndices.value);
  let x0 = Infinity;
  let x1 = -Infinity;
  for (const it of layout.items) {
    if (set.has(it.idx)) {
      if (it.x < x0) x0 = it.x;
      if (it.x + it.w > x1) x1 = it.x + it.w;
    }
  }
  return Number.isFinite(x0) && Number.isFinite(x1) ? Math.max(20, x1 - x0) : 120;
});

const toggleLayoutEditMode = () => {
  layoutEditMode.value = !layoutEditMode.value;
  if (!layoutEditMode.value) {
    clearSelection();
    releaseKeys();
  }
  emit('layout-mode-change', layoutEditMode.value);
  nextTick(() => {
    if (layoutEditMode.value && singleFocusInEdit.value) {
      views[currentDisplaySide.value].manual = false;
      fitToContainer();
    } else {
      views.front.manual = false;
      views.back.manual = false;
      fitAutomaticView();
    }
  });
};

const toggleSingleFocus = () => {
  singleFocusInEdit.value = !singleFocusInEdit.value;
  nextTick(() => {
    views[currentDisplaySide.value].manual = false;
    fitToContainer();
  });
};

const clearSelection = () => {
  selectionSide.value = undefined;
  selectedIndices.value = [];
  selectionLabel.value = '';
};

const handleOverlaySelect = (side: Side, indices: number[], label: string) => {
  if (!props.active) return;
  selectionSide.value = side;
  switchSide(side);
  selectedIndices.value = [...indices].sort((a, b) => a - b);
  selectionLabel.value = label;
};

const upsertOverride = (side: Side, indices: number[], label: string, changes: Partial<TextLayoutOverride>) => {
  if (!indices.length) return;
  const sorted = [...indices].sort((a, b) => a - b);
  const key = selectionKey(sorted);
  const list = sideOverrides(side).map((ov) => ({ ...ov, indices: [...ov.indices] }));
  const pos = list.findIndex((ov) => selectionKey(ov.indices) === key);
  if (pos >= 0) {
    list[pos] = { ...list[pos], ...changes, indices: sorted };
  } else {
    list.push({
      id: `ov_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
      label,
      indices: sorted,
      ...changes,
    });
  }
  emit('update-layout-overrides', side, list);
};

function commitMoves(side: Side, moves: Move[], group?: string) {
  if (!moves.length || selectionSide.value !== side || side !== currentDisplaySide.value) return;
  const list = applyMoves(sideOverrides(side), moves, () => `ov_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`);
  emit('update-layout-overrides', side, list, group);
}

function handleOverlayNudge(side: Side, dx: number, dy: number, group?: string) {
  if (!props.active) return;
  const layout = sideTextLayout(side);
  if (!layout || !selectedIndices.value.length || side !== selectionSide.value) return;
  const selected = new Set(selectedIndices.value);
  const boxes = layout.items.filter(item => selected.has(item.idx))
    .map(({ x, y, w, h }) => [x, y, x + w, y + h] as [number, number, number, number]);
  if (!boxes.length) return;
  const delta = clampMove(bounds(boxes), { x: dx, y: dy }, layout);
  if (!delta.x && !delta.y) return;
  const moves = canArrange(activeBlocks.value, selectedIndices.value)
    ? activeBlocks.value.map(block => ({ indices: block.indices.filter(idx => selected.has(idx)), label: block.label, delta }))
    : [{ indices: selectedIndices.value, label: selectionLabel.value, delta }];
  commitMoves(side, moves, group);
}

function handleArrange(action: Arrangement) {
  const side = currentDisplaySide.value;
  const layout = sideTextLayout(side);
  if (!layout || !canArrange(activeBlocks.value, selectedIndices.value)) return;
  const moves = arrangeBlocks(layout, selectedIndices.value, action);
  if (!moves.length && (action === 'horizontal' || action === 'vertical')) {
    const axis = action === 'horizontal' ? 0 : 1;
    const frame = bounds(activeBlocks.value.map(block => block.bbox));
    const size = activeBlocks.value.reduce((total, block) => total + block.bbox[axis + 2] - block.bbox[axis], 0);
    if (size > frame[axis + 2] - frame[axis]) message.warning(lt('noSpace'));
  }
  commitMoves(side, moves);
}

function selectedOverrideKeys() {
  const selected = new Set(selectedIndices.value);
  const keys = new Set([selectionKey(selectedIndices.value)]);
  for (const block of activeBlocks.value) {
    keys.add(selectionKey(block.indices.filter(idx => selected.has(idx))));
  }
  return keys;
}

const handleToolbarPatch = (changes: Partial<TextLayoutOverride>) => {
  if (!selectedIndices.value.length) return;
  upsertOverride(currentDisplaySide.value, selectedIndices.value, selectionLabel.value, changes);
};

const handleResetCurrent = () => {
  if (!selectedIndices.value.length) return;
  const keys = selectedOverrideKeys();
  const next = activeSideOverrides.value.filter(ov => !keys.has(selectionKey(ov.indices)));
  if (next.length !== activeSideOverrides.value.length) {
    emit('update-layout-overrides', currentDisplaySide.value, next);
  }
};

const handleClearAll = () => {
  emit('update-layout-overrides', currentDisplaySide.value, []);
  clearSelection();
};

const findContainingBlock = (layout: CardTextLayout | undefined, indices: number[]) => {
  if (!layout?.blocks?.length || !indices.length) return null;
  const set = new Set(indices);
  let best = null as CardTextLayout['blocks'][number] | null;
  let bestOverlap = 0;
  for (const blk of layout.blocks) {
    let overlap = 0;
    for (const idx of blk.indices) {
      if (set.has(idx)) overlap++;
    }
    if (overlap > bestOverlap) {
      bestOverlap = overlap;
      best = blk;
    }
  }
  return best;
};

const extractSelectedText = (layout: CardTextLayout | undefined, indices: number[]): string => {
  if (!layout?.items?.length || !indices.length) return '';
  const byIdx = new Map(layout.items.map((it) => [it.idx, it.text]));
  return [...indices]
    .sort((a, b) => a - b)
    .map((idx) => byIdx.get(idx) || '')
    .join('');
};

const mapOverrideToOtherSide = (
  ov: TextLayoutOverride,
  fromSide: Side,
  toSide: Side,
): { target: TextLayoutOverride; sourceLabel: string; targetLabel: string } | null => {
  const fromLayout = sideTextLayout(fromSide);
  const toLayout = sideTextLayout(toSide);
  if (!fromLayout?.blocks?.length || !toLayout?.blocks?.length) return null;

  const srcBlock = findContainingBlock(fromLayout, ov.indices);
  if (!srcBlock || !ov.indices.every(idx => srcBlock.indices.includes(idx))) return null;

  const fromSameRegion = fromLayout.blocks.filter((b) => b.region === srcBlock.region);
  const ord = fromSameRegion.findIndex((b) => b.id === srcBlock.id);
  const toSameRegion = toLayout.blocks.filter((b) => b.region === srcBlock.region);
  if (!toSameRegion.length) return null;

  const srcTextTrim = (srcBlock.text || '').trim();
  const matches = srcTextTrim ? toSameRegion.filter(b => b.text.trim() === srcTextTrim) : [];
  const dstBlock = matches.length === 1 ? matches[0] : toSameRegion[ord];

  if (!dstBlock || !dstBlock.indices.length) return null;

  // 局部微调只同步精确匹配的字形，防止误改整个文本栏。
  let targetIndices = [...dstBlock.indices].sort((a, b) => a - b);
  let targetLabel = dstBlock.label;
  const sortedSrcIndices = [...ov.indices].sort((a, b) => a - b);
  const isPartial = sortedSrcIndices.length < srcBlock.indices.length;
  if (isPartial) {
    const partialText = extractSelectedText(fromLayout, sortedSrcIndices);
    if (!partialText) return null;
    const text = new Map(toLayout.items.map(item => [item.idx, item.text]));
    const matching: number[][] = [];
    for (let start = 0; start < targetIndices.length; start++) {
      let candidate = '';
      for (let end = start; end < targetIndices.length && candidate.length < partialText.length; end++) {
        candidate += text.get(targetIndices[end]) ?? '';
        if (candidate === partialText) matching.push(targetIndices.slice(start, end + 1));
      }
    }
    if (matching.length !== 1) return null;
    targetIndices = matching[0];
    targetLabel = partialText.slice(0, 14);
  }

  // 若使用了「填满空白」，按对侧文本栏区域宽度比例平滑换算
  let syncedFillWidth = ov.fill_width;
  if ((ov.fill_width || 0) > 0 && srcBlock.region_bounds && dstBlock.region_bounds) {
    const srcW = srcBlock.region_bounds[1] - srcBlock.region_bounds[0];
    const dstW = dstBlock.region_bounds[1] - dstBlock.region_bounds[0];
    if (srcW > 10 && dstW > 10) {
      syncedFillWidth = Math.max(40, Math.round((ov.fill_width || 0) * (dstW / srcW)));
    }
  }

  // 若长度一致，按相对下标映射首字换行点
  let syncedBreakBefore: number[] | undefined;
  if (Array.isArray(ov.break_before) && ov.break_before.length && sortedSrcIndices.length === targetIndices.length) {
    const mapped = ov.break_before
      .map((idx) => {
        const rel = sortedSrcIndices.indexOf(idx);
        return rel >= 0 ? targetIndices[rel] : -1;
      })
      .filter((idx) => idx >= 0);
    if (mapped.length) syncedBreakBefore = mapped;
  }

  const target: TextLayoutOverride = {
    id: `ov_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
    label: targetLabel,
    indices: targetIndices,
    ...(ov.dx !== undefined ? { dx: ov.dx } : {}),
    ...(ov.dy !== undefined ? { dy: ov.dy } : {}),
    ...(ov.font_size_delta !== undefined ? { font_size_delta: ov.font_size_delta } : {}),
    ...(ov.letter_spacing !== undefined ? { letter_spacing: ov.letter_spacing } : {}),
    ...(ov.line_height_delta !== undefined ? { line_height_delta: ov.line_height_delta } : {}),
    ...(syncedFillWidth !== undefined ? { fill_width: syncedFillWidth } : {}),
    ...(ov.wrap_width !== undefined ? { wrap_width: ov.wrap_width } : {}),
    ...(ov.align !== undefined ? { align: ov.align } : {}),
    ...(ov.merge_line !== undefined ? { merge_line: ov.merge_line } : {}),
    ...(syncedBreakBefore ? { break_before: syncedBreakBefore } : {}),
  };

  return {
    target,
    sourceLabel: ov.label || srcBlock.label,
    targetLabel,
  };
};

const hasEffectiveTweak = (ov: Partial<TextLayoutOverride>): boolean => {
  return Boolean(
    (ov.dx && ov.dx !== 0) ||
    (ov.dy && ov.dy !== 0) ||
    (ov.font_size_delta && ov.font_size_delta !== 0) ||
    (ov.letter_spacing && ov.letter_spacing !== 0) ||
    (ov.line_height_delta && ov.line_height_delta !== 0) ||
    (ov.fill_width && ov.fill_width > 0) ||
    (ov.wrap_width && ov.wrap_width > 0) ||
    ov.align ||
    ov.merge_line ||
    (ov.break_before && ov.break_before.length > 0)
  );
};

const upsertOverrideIntoList = (list: TextLayoutOverride[], nextOv: TextLayoutOverride): TextLayoutOverride[] => {
  const key = selectionKey(nextOv.indices);
  const pos = list.findIndex((item) => selectionKey(item.indices) === key);
  if (pos >= 0) {
    list[pos] = { ...nextOv, id: list[pos].id };
  } else {
    list.push(nextOv);
  }
  return list;
};

function syncOverrides(onlySelected: boolean) {
  if (!canSyncOtherSide.value) return;
  const fromSide = currentDisplaySide.value;
  const toSide = otherSide.value;
  const keys = selectedOverrideKeys();
  const source = activeSideOverrides.value.filter(ov =>
    hasEffectiveTweak(ov) && (!onlySelected || keys.has(selectionKey(ov.indices))));
  if (!source.length) {
    message.warning(lt('noChanges'));
    return;
  }
  const nextList = [...sideOverrides(toSide)];
  let count = 0;
  const synced = new Set<string>();
  for (const ov of source) {
    const mapped = mapOverrideToOtherSide(ov, fromSide, toSide);
    if (!mapped) continue;
    const key = selectionKey(mapped.target.indices);
    if (synced.has(key)) continue;
    synced.add(key);
    upsertOverrideIntoList(nextList, mapped.target);
    count++;
  }
  const side = otherSideLabel.value;
  if (!count) {
    message.warning(lt('noMatch', { side }));
    return;
  }
  emit('update-layout-overrides', toSide, nextList);
  const skipped = source.length - count;
  message.success(lt(skipped ? 'skipped' : 'synced', { count, side, skipped }));
}

let nudgeGroup: string | undefined;
function handleViewerSpace(event: KeyboardEvent, side: Side) {
  if (!props.active) return;
  event.preventDefault();
  if (!layoutEditMode.value) switchSide(side);
  else spacePressed.value = true;
}

const handleLayoutKeydown = (event: KeyboardEvent) => {
  if (!props.active || !layoutEditMode.value || event.defaultPrevented || event.isComposing || event.keyCode === 229
    || event.ctrlKey || event.metaKey || event.altKey) return;
  const target = event.target as HTMLElement | null;
  if (target?.isContentEditable || target?.closest('input,textarea,select,button,[role="textbox"],[role="dialog"]')) return;
  if (target && target !== document.body && !canvasArea.value?.contains(target)) return;
  if (event.code === 'Space') {
    spacePressed.value = true;
    event.preventDefault();
    return;
  }
  if (!selectedIndices.value.length) return;
  if (event.key === 'Escape') {
    clearSelection();
    return;
  }
  const step = event.shiftKey ? 5 : 1;
  const arrows: Record<string, Delta> = {
    ArrowLeft: { x: -step, y: 0 }, ArrowRight: { x: step, y: 0 },
    ArrowUp: { x: 0, y: -step }, ArrowDown: { x: 0, y: step },
  };
  const delta = arrows[event.key];
  if (!delta) return;
  event.preventDefault();
  if (!event.repeat || !nudgeGroup) nudgeGroup = `layout-${event.key}-${event.timeStamp}`;
  handleOverlayNudge(currentDisplaySide.value, delta.x, delta.y, nudgeGroup);
};

const handleLayoutKeyup = (event: KeyboardEvent) => {
  if (event.code === 'Space') spacePressed.value = false;
  if (event.key.startsWith('Arrow')) nudgeGroup = undefined;
};

function releaseKeys() {
  spacePressed.value = false;
  nudgeGroup = undefined;
}
onMounted(() => {
  window.addEventListener('keydown', handleLayoutKeydown);
  window.addEventListener('keyup', handleLayoutKeyup);
  window.addEventListener('blur', releaseKeys);
});
onUnmounted(() => {
  window.removeEventListener('keydown', handleLayoutKeydown);
  window.removeEventListener('keyup', handleLayoutKeyup);
  window.removeEventListener('blur', releaseKeys);
});

for (const side of sides) {
  watch(() => props.textLayout?.[side], layout => {
    renderedOverrides[side] = sideOverrides(side);
    if (selectionSide.value !== side) return;
    const available = new Set(layout?.items.map(item => item.idx));
    if (selectedIndices.value.some(idx => !available.has(idx))) clearSelection();
  }, { immediate: true });
}

watch(() => props.imageKey, () => {
  clearSelection();
  releaseKeys();
  renderedOverrides.front = sideOverrides('front');
  renderedOverrides.back = sideOverrides('back');
});

watch(currentDisplaySide, side => {
  if (selectionSide.value !== side) clearSelection();
  if (layoutEditMode.value && singleFocusInEdit.value) {
    nextTick(() => {
      views[side].manual = false;
      fitToContainer();
    });
  }
});

// 【修复】开始拖拽 - PC端专用
const startImageDrag = (event: MouseEvent, side: Side) => {
  // 如果是移动端，阻止PC端的拖拽
  if (!props.active || isMobile.value) return;
  // 排版微调模式下：中键 或 空格+左键 拖动画布，普通左键交给框选/文字拖拽
  if (layoutEditMode.value && event.button === 0 && !spacePressed.value) return;

  if (event.button !== 0 && event.button !== 1) return;
  dragSide = side;
  isDragging.value = true;
  dragStartX = event.clientX;
  dragStartY = event.clientY;
  dragStartOffsetX = views[side].x;
  dragStartOffsetY = views[side].y;

  document.addEventListener('mousemove', handleImageDrag, { passive: true });
  document.addEventListener('mouseup', stopImageDrag);
  event.preventDefault();
};

const handleImageDrag = (event: MouseEvent) => {
  if (!isDragging.value) return;

  if (dragAnimationFrameId) {
    cancelAnimationFrame(dragAnimationFrameId);
  }

  dragAnimationFrameId = requestAnimationFrame(() => {
    const deltaX = event.clientX - dragStartX;
    const deltaY = event.clientY - dragStartY;

    if (!deltaX && !deltaY) return;
    switchSide(dragSide);
    views[dragSide].manual = true;
    views[dragSide].x = dragStartOffsetX + deltaX;
    views[dragSide].y = dragStartOffsetY + deltaY;
  });
};

const stopImageDrag = () => {
  isDragging.value = false;
  document.removeEventListener('mousemove', handleImageDrag);
  document.removeEventListener('mouseup', stopImageDrag);

  if (dragAnimationFrameId) {
    cancelAnimationFrame(dragAnimationFrameId);
  }
};

// 计算两点之间的距离
const getDistance = (touch1: Touch, touch2: Touch) => {
  const dx = touch1.clientX - touch2.clientX;
  const dy = touch1.clientY - touch2.clientY;
  return Math.sqrt(dx * dx + dy * dy);
};

// 移动端触摸开始事件
const handleTouchStart = (event: TouchEvent) => {
  if (!isMobile.value) return;

  // 强制阻止所有默认行为
  event.preventDefault();
  event.stopPropagation();
  isTouching.value = true;

  if (event.touches.length === 1) {
    // 单指触摸 - 准备拖动
    const touch = event.touches[0];
    touchStartX.value = touch.clientX;
    touchStartY.value = touch.clientY;
    touchStartOffsetX.value = activeView.value.x;
    touchStartOffsetY.value = activeView.value.y;
    console.log('👆 单指触摸开始，位置:', touch.clientX, touch.clientY);
  } else if (event.touches.length === 2) {
    // 双指触摸 - 准备缩放
    touchStartDistance.value = getDistance(event.touches[0], event.touches[1]);
    touchStartScale.value = activeView.value.scale;
    console.log('🤚 双指触摸开始，初始距离:', touchStartDistance.value);
  }
};

// 移动端触摸移动事件
const handleTouchMove = (event: TouchEvent) => {
  if (!isMobile.value || !isTouching.value) return;

  // 强制阻止所有默认行为，包括页面滚动
  event.preventDefault();
  event.stopPropagation();

  if (event.touches.length === 1) {
    // 单指拖动
    const touch = event.touches[0];
    const deltaX = touch.clientX - touchStartX.value;
    const deltaY = touch.clientY - touchStartY.value;

    activeView.value.x = touchStartOffsetX.value + deltaX;
    activeView.value.y = touchStartOffsetY.value + deltaY;

    // 标记为用户控制
    activeView.value.manual = true;
  } else if (event.touches.length === 2) {
    // 双指缩放
    const currentDistance = getDistance(event.touches[0], event.touches[1]);
    const scale = currentDistance / Math.max(1, touchStartDistance.value);

    activeView.value.scale = Math.max(0.1, Math.min(5, touchStartScale.value * scale));

    // 标记为用户控制
    activeView.value.manual = true;
    console.log('🔍 双指缩放:', activeView.value.scale.toFixed(2));
  }
};

// 移动端触摸结束事件
const handleTouchEnd = (event: TouchEvent) => {
  if (!isMobile.value) return;

  event.preventDefault();
  event.stopPropagation();
  isTouching.value = event.touches.length > 0;
  if (event.touches.length === 1) {
    touchStartX.value = event.touches[0].clientX;
    touchStartY.value = event.touches[0].clientY;
    touchStartOffsetX.value = activeView.value.x;
    touchStartOffsetY.value = activeView.value.y;
  }
};

// 同一张卡的两个预览各自保留缩放和拖动位置。
watch(() => props.imageKey, () => {
  views.front = createView();
  views.back = createView();
  nextTick(fitAutomaticView);
});

watch(() => props.active, active => {
  if (active) return;
  releaseKeys();
  stopImageDrag();
  isTouching.value = false;
});

// 导出方法供父组件调用
defineExpose({
  resetImageView,
  fitToContainer,
  copyImageToClipboard
});

// 清理事件监听器
onUnmounted(() => {
  stopImageDrag();
  observer.disconnect();
});
</script>


<style scoped>
.image-pane {
  display: flex;
  flex-direction: column;
  background: var(--bg-2);
  flex: none;
  container-type: inline-size;
  position: relative;
  height: 100%;
  min-height: 0;
}

.pane-header {
  flex-shrink: 0;
  min-height: var(--pane-header-h);
  box-sizing: border-box;
  display: flex;
  align-items: center;
  padding: 0 var(--sp3) 0 var(--pane-gutter);
  background: var(--bg-3);
  color: var(--fg);
  border-bottom: 1px solid var(--line);
}

.pane-title {
  font-weight: 650;
  font-size: var(--fs-md);
  color: var(--fg);
}

.image-content {
  flex: 1;
  overflow: hidden;
  background: var(--stage) radial-gradient(var(--stage-dot) 0.8px, transparent 1px) center / 18px 18px;
  display: flex;
  flex-direction: column;
  min-height: 0; /* 确保flex子元素能正确计算高度 */
}

.image-viewer {
  width: 100%;
  height: 100%;
  display: flex;
  justify-content: center;
  align-items: center;
  cursor: grab;
  overflow: hidden;

  flex: 1; /* 确保image-viewer能占据所有可用空间 */
  min-height: 0; /* 确保flex子元素能正确计算高度 */
}

.image-viewer:active,
.image-viewer.is-dragging {
  cursor: grabbing;
}

.preview-stage {
  position: relative;
  flex: none;
  line-height: 0;
  will-change: transform;
}

.preview-image {
  display: block;
  flex: none;
  max-width: none;
  max-height: none;
  user-select: none;
  border-radius: 8px;
  box-shadow: var(--shadow);
}

.image-placeholder :deep(.n-empty__description),
.image-placeholder :deep(.n-empty__icon) { color: var(--fg-3); }

.image-placeholder {
  width: 100%;
  height: 100%;
  display: flex;
  justify-content: center;
  align-items: center;
}

.card-side-switch {
  display: flex;
  justify-content: center;
  padding: 10px 10px 2px;
  flex: none;
}
.card-side-switch :deep(.n-button) { min-width: 64px; }
.image-controls :deep(.n-icon:not(.compact-icon)) + .tool-label { margin-left: 6px; }
.image-controls :deep(.compact-icon) { display: none; }
.canvas-area {
  min-height: 0;
  display: flex;
  flex: 1;
  align-items: stretch;
  padding: 10px 6px;
}
.image-viewer { min-width: 0; }
.canvas-area.paired {
  container-type: size;
  justify-content: center;
  gap: clamp(4px, 1vw, 20px);
}
.paired .image-viewer {
  max-width: calc(100cqh * var(--ratio) * 1.22 + 24px);
  border-radius: var(--r);
}
.paired .image-viewer[aria-pressed="true"] .preview-image {
  outline: var(--edge) solid var(--blue);
  outline-offset: var(--edge);
}
.paired .image-viewer[aria-pressed="false"]:hover .preview-image {
  outline: var(--edge) solid var(--blue-line);
  outline-offset: var(--edge);
}
.preview-heading {
  display: grid;
  width: 100%;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  gap: 4px 8px;
}
.preview-actions { grid-column: 3; justify-self: end; }
.rows .preview-heading { grid-template-columns: minmax(max-content, 1fr) auto minmax(max-content, 1fr); }
.row-controls { grid-column: 2; justify-self: center; min-width: 0; max-width: 100%; }
.face-strip {
  display: inline-flex;
  flex-wrap: wrap;
  max-width: 100%;
  gap: 2px;
  background: var(--bg-2);
  border: 1px solid var(--line-2);
  border-radius: var(--r);
  padding: 2px;
}
.face-strip button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 30px;
  min-width: 0;
  padding: 0 10px;
  color: var(--fg-2);
  font-size: var(--fs-sm);
  border-radius: var(--r-sm);
  cursor: pointer;
}
.face-strip button:hover { color: var(--blue); background: var(--bg-3); }
.face-strip button[aria-pressed="true"] {
  color: var(--blue);
  background: var(--blue-bg);
  font-weight: 600;
}
.face-strip img { width: 28px; height: 24px; object-fit: contain; }
.rows .has-switch .pane-title { display: none; }
.rows .face-strip { grid-column: 1; justify-self: start; }
.image-controls {
  box-sizing: border-box;
  min-height: var(--pane-footer-h);
  flex: none;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 4px 10px;
  border-top: 1px solid var(--line);
  background: var(--bg-2);
}
.image-controls :deep(.n-button-group) {
  flex-wrap: wrap;
  justify-content: center;
  max-width: 100%;
}
.rows .image-controls {
  min-height: 0;
  padding: 0;
  border: none;
  background: transparent;
}
@container (max-width: 1200px) {
  .rows .preview-heading {
    display: flex;
    flex-wrap: wrap;
    padding-block: 4px;
  }
  .rows .row-controls {
    flex: 1 1 max-content;
    min-width: 0;
  }
  .rows .preview-actions { margin-inline-start: auto; }
  .rows .tool-label { display: none; }
  .rows .image-controls :deep(.compact-icon) { display: inline-flex; }
}
@container (max-width: 680px) {
  .rows .face-strip img { display: none; }
}
@container (max-width: 550px) {
  .rows .row-controls { order: 1; flex-basis: 100%; }
}
@container (max-width: 495px) {
  .has-switch .pane-title { display: none; }
  .face-strip { grid-column: 1; justify-self: start; }
}
@container (max-width: 435px) {
  .tool-label { display: none; }
  .image-controls :deep(.compact-icon) { display: inline-flex; }
}
@container (max-width: 390px) {
  .face-strip img { display: none; }
}

/* 卡牌加载动画样式 */
.card-loading-animation {
  width: 100%;
  height: 100%;
  display: flex;
  justify-content: center;
  align-items: center;
}

.card-shape {
  width: 280px;
  height: 390px;
  background: linear-gradient(135deg,
    rgba(255, 255, 255, 0.1) 0%,
    rgba(255, 255, 255, 0.05) 50%,
    rgba(255, 255, 255, 0.1) 100%);
  backdrop-filter: blur(20px);
  border-radius: 16px;
  border: 2px solid rgba(255, 255, 255, 0.2);
  box-shadow:
    0 20px 40px rgba(0, 0, 0, 0.1),
    0 0 80px var(--blue-bg),
    inset 0 0 20px rgba(255, 255, 255, 0.1);
  position: relative;
  overflow: hidden;
  animation: cardFloat 3s ease-in-out infinite;
}

.card-shape::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: linear-gradient(45deg,
    transparent 30%,
    var(--blue-bg) 50%,
    transparent 70%);
  animation: cardShine 4s ease-in-out infinite;
}

.card-content {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  position: relative;
  z-index: 2;
}

.loading-spinner {
  width: 48px;
  height: 48px;
  border: 4px solid var(--blue-bg);
  border-top: 4px solid var(--blue);
  border-radius: 50%;
  animation: spinnerRotation 1s linear infinite;
  margin-bottom: 20px;
}

.loading-text {
  font-size: 16px;
  font-weight: 500;
  color: var(--blue);
  text-align: center;
  animation: textPulse 2s ease-in-out infinite;
}

/* 加载动画关键帧 */
@keyframes cardFloat {
  0%, 100% {
    transform: translateY(0px) scale(1);
  }
  50% {
    transform: translateY(-8px) scale(1.02);
  }
}

@keyframes cardShine {
  0% {
    transform: translateX(-100%) translateY(-100%) rotate(45deg);
  }
  50% {
    transform: translateX(100%) translateY(100%) rotate(45deg);
  }
  100% {
    transform: translateX(-100%) translateY(-100%) rotate(45deg);
  }
}

@keyframes spinnerRotation {
  0% {
    transform: rotate(0deg);
  }
  100% {
    transform: rotate(360deg);
  }
}

@keyframes textPulse {
  0%, 100% {
    opacity: 0.7;
    transform: scale(1);
  }
  50% {
    opacity: 1;
    transform: scale(1.05);
  }
}

/* 操作区独占一行，横屏时也不会挡住卡面。 */
.mobile-controls {
  flex: none;
  text-align: center;
  background: var(--bg-2);
  border-top: 1px solid var(--line);
  padding: 10px 0 max(10px, env(safe-area-inset-bottom));
}

.image-viewer.is-mobile {
  cursor: default;
  touch-action: none; /* 防止浏览器默认的触摸行为 */
  user-select: none; /* 防止文本选择 */
  -webkit-user-select: none; /* Safari兼容 */
  -moz-user-select: none; /* Firefox兼容 */
  -ms-user-select: none; /* IE兼容 */
  overscroll-behavior: contain; /* 防止滚动传播 */
}

.image-viewer.is-mobile .preview-image {
  cursor: default;
}

/* 确保PC端光标样式不受影响 */
.image-viewer:not(.is-mobile) {
  cursor: grab;
}

.image-viewer:not(.is-mobile):active,
.image-viewer:not(.is-mobile).is-dragging {
  cursor: grabbing;
}

/* 响应式调整 */
@media (max-width: 768px) {
  .card-shape {
    width: 220px;
    height: 308px;
  }

  .loading-spinner {
    width: 36px;
    height: 36px;
    border-width: 3px;
    margin-bottom: 16px;
  }

  .loading-text {
    font-size: 14px;
  }

  /* 移动端隐藏PC端控件 - 只在小屏幕设备上生效 */
  .card-side-switch {
    display: none;
  }

  .image-controls {
    display: none;
  }

  /* 移动端内容区域优化 - 只在移动设备上生效 */
  .image-content {
    overflow: hidden;
  }

  /* 移动端图片查看器优化 - 只在移动设备上生效 */
  .image-viewer {
    box-sizing: border-box;
    touch-action: none;
    position: relative;
    /* 强制阻止所有触摸行为 */
    -webkit-touch-callout: none;
    -webkit-tap-highlight-color: transparent;
    flex: 1; /* 确保移动端也能占满空间 */
    min-height: 0; /* 确保flex子元素能正确计算高度 */
  }

  .preview-image {
    pointer-events: none;
  }
}

@media (max-width: 480px) {
  .card-shape {
    width: 180px;
    height: 252px;
  }

  .loading-spinner {
    width: 32px;
    height: 32px;
    margin-bottom: 12px;
  }

  .loading-text {
    font-size: 12px;
  }

  /* 更小的标题栏 */
  .pane-header {
    padding: 6px 10px;
    min-height: 35px;
  }

  .pane-title {
    font-size: 12px;
  }
}
</style>
