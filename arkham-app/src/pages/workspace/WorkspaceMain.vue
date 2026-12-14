<template>
  <div class="workspace-main-container" :class="{ 'is-resizing': isResizing }">
    <!-- 左侧文件树区域 -->
    <FileTreePanel
      v-if="showFileTree && shouldShowFileTree"
      :width="fileTreeWidth"
      :selected-file="selectedFile"
      :unsaved-file-paths="unsavedFilePaths"
      ref="fileTreeRef"
      @toggle="toggleFileTree"
      @go-back="goBack"
      @open-templates="openTemplates"
      @file-select="handleFileSelect"
    />

    <!-- 左侧分割条 -->
    <ResizeSplitter
      v-if="showFileTree && shouldShowFileTree"
      :is-active="isResizing && resizeType === 'fileTree'"
      :title="$t('workspaceMain.fileTree.adjustWidth')"
      @start-resize="startResize('fileTree', $event)"
    />

    <!-- 中间JSON表单编辑区 -->
    <FormEditPanel
      ref="formEditPanelRef"
      :show-file-tree="showFileTree && shouldShowFileTree"
      :selected-file="selectedFile"
      :is-mobile="isMobile"
      :unsaved-files-count="unsavedFilePaths.length"
      :active="active && !confirmExit && !batchSaving && !showTemplateGallery"
      :batch-saving="batchSaving"
      @show-preview="showPreview"
      @toggle-file-tree="toggleFileTree"
      @create-card="createCard"
      @update-preview-image="updatePreviewImage"
      @update-preview-side="updatePreviewSide"
      @update-preview-loading="updatePreviewLoading"
      @refresh-file-tree="refreshFileTree"
      @save-to-cache="saveToCache"
      :read-draft="loadFromCache"
      @clear-cache="clearCache"
      @trigger-save-all="saveAllUnsaved"
    />

    <!-- 右侧分割条 -->
    <ResizeSplitter
      v-if="showImagePreview && shouldShowImagePreview"
      :is-active="isResizing && resizeType === 'form'"
      :title="$t('workspaceMain.imagePreview.adjustWidth')"
      @start-resize="startResize('form', $event)"
    />

    <!-- 右侧图片预览区域 -->
    <ImagePreviewPanel
      v-if="showImagePreview && shouldShowImagePreview"
      :width="imageWidth"
      :current-image="currentImage"
      :image-key="typeof selectedFile?.path === 'string' ? selectedFile.path : null"
      :current-side="currentPreviewSide"
      :is-mobile="isMobile"
      :is-loading="imagePreviewLoading"
      @toggle="toggleImagePreview"
      @update-side="updatePreviewSideFromImage"
      ref="imagePreviewRef"
      :compact="selectedFile?.type === 'card'"
      @expand="showPreview"
    >
      <nav v-if="selectedFile?.type === 'card' && formEditPanelRef?.sectionOptions.length"
        class="section-links" :aria-label="t('cardEditor.nav.jump')">
        <h3>{{ t('cardEditor.nav.jump') }}</h3>
        <button v-for="section in formEditPanelRef.sectionOptions" :key="section.key" type="button"
          :aria-current="formEditPanelRef.activeSection === section.key ? 'location' : undefined"
          @click="formEditPanelRef.scrollToSection(section.key)">
          <component :is="section.icon" />{{ section.label }}
        </button>
      </nav>
    </ImagePreviewPanel>

    <!-- 拖拽时的遮罩层 -->
    <div v-if="isResizing" class="resize-overlay"></div>

    <!-- 2.0 模板库 -->
    <TemplateGallery
      v-model:show="showTemplateGallery"
      :creating="creatingTemplate"
      :blank-name="templateBlankName"
      @create="handleTemplateCreate"
    />

    <!-- 移动端全屏模态框 -->
    <n-modal v-model:show="showMobileFileTree" transform-origin="center">
      <div class="mobile-modal-content file-tree-modal" role="dialog" aria-modal="true"
        :aria-label="t('workspaceMain.fileTree.title')">
        <FileTreePanel
          :width="'100%'"
          :selected-file="selectedFile"
          :unsaved-file-paths="unsavedFilePaths"
          ref="mobileFileTreeRef"
          @toggle="closeMobileFileTree"
          @open-templates="openTemplates"
          @file-select="handleMobileFileSelect"
          @go-back="goBack"
        />
      </div>
    </n-modal>

    <n-modal v-model:show="previewDialogOpen" transform-origin="center">
      <div class="mobile-modal-content image-modal" role="dialog" aria-modal="true"
        :aria-label="t('workspaceMain.imagePreview.title')">
        <ImagePreviewPanel
          :width="'100%'"
          :current-image="currentImage"
          :image-key="typeof selectedFile?.path === 'string' ? selectedFile.path : null"
          :current-side="currentPreviewSide"
          :is-mobile="!shouldShowImagePreview"
          :is-loading="imagePreviewLoading"
          @update-side="updatePreviewSideFromImage"
          @toggle="closePreviewDialog"
          ref="mobileImagePreviewRef"
        />
      </div>
    </n-modal>
    <n-modal v-model:show="confirmExit" preset="card" style="width: min(420px, 92vw)"
      :title="t('workspaceMain.exit.title')" :mask-closable="!batchSaving" :closable="!batchSaving" :close-on-esc="!batchSaving">
      <p>{{ t('workspaceMain.exit.hint', { count: unsavedFilePaths.length }) }}</p>
      <ul class="unsaved-list"><li v-for="path in unsavedFilePaths" :key="path">{{ path }}</li></ul>
      <template #footer>
        <n-space justify="end">
          <n-button type="error" text :disabled="batchSaving" @click="emit('go-back')">{{ t('workspaceMain.exit.discard') }}</n-button>
          <n-button :disabled="batchSaving" @click="confirmExit = false">{{ t('workspaceMain.exit.stay') }}</n-button>
          <n-button type="primary" :loading="batchSaving" @click="saveAndExit">{{ t('workspaceMain.exit.save') }}</n-button>
        </n-space>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { ref, nextTick, onMounted, onUnmounted, computed, watch } from 'vue';
import { useMessage } from 'naive-ui';
import { useI18n } from 'vue-i18n';
import type { TreeOption } from 'naive-ui';
import TemplateGallery from '@/components/TemplateGallery.vue';
import type { TemplateCard } from '@/config/cardTemplates';
import FileTreePanel from '@/components/FileTreePanel.vue';
import FormEditPanel from '@/components/FormEditPanel.vue';
import ImagePreviewPanel from '@/components/ImagePreviewPanel.vue';
import ResizeSplitter from '@/components/ResizeSplitter.vue';
import { WorkspaceService } from '@/api';

// Props
const props = defineProps<{
  mode: 'file' | 'folder';
  projectPath?: string;
  projectName?: string;
  pendingOpenCard?: string | null;
  active: boolean;
}>();

// Emits
const emit = defineEmits<{
  'go-back': [];
  'update-current-file': [name: string];
  'update-panels': [state: { fileTree: boolean; preview: boolean }];
}>();

const message = useMessage();
const { t } = useI18n();

// 响应式断点
const BREAKPOINT_LARGE = 1200;  // 隐藏文件树的断点
const BREAKPOINT_MEDIUM = 1000;  // 隐藏图片预览的断点
const BREAKPOINT_MOBILE = 768;  // 移动端断点

// 窗口尺寸状态
const windowWidth = ref(window.innerWidth);
const isMobile = computed(() => windowWidth.value <= BREAKPOINT_MOBILE);

// 基于窗口大小的显示控制
const shouldShowFileTree = computed(() => {
  return windowWidth.value >= BREAKPOINT_LARGE;
});

const shouldShowImagePreview = computed(() => {
  return windowWidth.value >= BREAKPOINT_MEDIUM;
});

// 布局控制
// 面板显隐与上次打开的文件：持久化到 localStorage，重进工作区保持原样
const PANEL_KEY = 'arkham-app-workspace-panels';
const LAST_FILE_KEY = 'arkham-app-last-file:' + props.projectPath;

const savedPanels = (() => {
  try { return JSON.parse(localStorage.getItem(PANEL_KEY) || 'null'); } catch { return null; }
})();
const showFileTree = ref(savedPanels?.fileTree ?? true);
const showImagePreview = ref(savedPanels?.preview ?? true);
watch([showFileTree, showImagePreview], () => {
  localStorage.setItem(PANEL_KEY, JSON.stringify({
    fileTree: showFileTree.value,
    preview: showImagePreview.value,
  }));
});
const fileTreeWidth = ref(268);
const customWidth = ref<number>();
const imageWidth = computed(() => customWidth.value ?? Math.round(Math.max(270, Math.min(360, windowWidth.value * 0.21))));

// 移动端模态框控制
const showMobileFileTree = ref(false);
const previewDialogOpen = ref(false);
watch(
  [showFileTree, showImagePreview, shouldShowFileTree, shouldShowImagePreview, showMobileFileTree, previewDialogOpen],
  () => emit('update-panels', {
    fileTree: shouldShowFileTree.value ? showFileTree.value : showMobileFileTree.value,
    preview: shouldShowImagePreview.value ? showImagePreview.value : previewDialogOpen.value
  }), { immediate: true }
);

// 文件选择
const selectedFile = ref<TreeOption | null>(null);
watch(selectedFile, (f) => {
  const name = (f as any)?.label || (f as any)?.key || '';
  emit('update-current-file', String(name));
  const p = (f as any)?.path;
  if (p && String(p).endsWith('.card')) {
    localStorage.setItem(LAST_FILE_KEY, String(p));
  }
});

// 图片预览
type PreviewImage = string | { front: string; back?: string };
const currentImage = ref<PreviewImage>('');
const currentPreviewSide = ref<'front' | 'back'>('front');

// 图片预览加载状态
const imagePreviewLoading = ref(false);
const imagePreviewRef = ref();
const formEditPanelRef = ref();
const fileTreeRef = ref();
const mobileFileTreeRef = ref();
const mobileImagePreviewRef = ref();

// 多文件编辑暂存管理
const unsavedFilesCache = ref<Map<string, any>>(new Map());

// 计算未保存文件路径列表（用于FileTreePanel显示"*"）
const unsavedFilePaths = computed(() => {
  const paths = new Set(unsavedFilesCache.value.keys());
  const path = selectedFile.value?.path;
  if (typeof path === 'string' && formEditPanelRef.value?.hasUnsavedChanges) paths.add(path);
  return [...paths];
});
const confirmExit = ref(false);
const batchSaving = ref(false);
const preventLostEdits = (event: BeforeUnloadEvent) => {
  if (!unsavedFilePaths.value.length && !batchSaving.value && !formEditPanelRef.value?.saving) return;
  event.preventDefault();
  event.returnValue = true;
};

watch(() => props.active, active => {
  if (!active) {
    showMobileFileTree.value = false;
    previewDialogOpen.value = false;
  }
});

const showPreview = () => { previewDialogOpen.value = true; };

// 窗口大小变化监听
const handleResize = () => {
  windowWidth.value = window.innerWidth;
  
  if (shouldShowFileTree.value) closeMobileFileTree();
};

// 模板草稿独立于文件树，切换到移动布局时仍保留正在编辑的内容。
const showTemplateGallery = ref(false);
const creatingTemplate = ref(false);
const templateParent = ref<string>();
const templateBlankName = ref<string>();
function openTemplates(parent?: string, blankName?: string) {
  templateBlankName.value = blankName;
  templateParent.value = parent === '.' ? undefined : parent;
  showTemplateGallery.value = true;
}

const handleTemplateCreate = async (payload: { card: TemplateCard; name: string }) => {
  if (creatingTemplate.value) return;
  creatingTemplate.value = true;
  try {
    const fileName = `${payload.name}.card`;
    const parentPath = templateParent.value;
    const content = JSON.stringify(payload.card, null, 2);
    await WorkspaceService.createFile(fileName, content, parentPath);

    const newPath = parentPath ? `${parentPath}/${fileName}` : fileName;
    const newNode = {
      label: fileName,
      key: newPath,
      type: 'card',
      path: newPath,
      card_type: String(payload.card.type ?? '')
    };
    fileTreeRef.value?.addCreatedCard(parentPath, newNode);
    await handleFileSelect([newPath], newNode);
    closeMobileFileTree();
    showTemplateGallery.value = false;
    message.success(t('workspaceMain.fileTree.template.created'));
  } catch (error: any) {
    console.error('从模板创建卡牌失败:', error);
    message.error(`${t('workspaceMain.fileTree.template.createFailed')}: ${error?.message ?? error}`);
  } finally {
    creatingTemplate.value = false;
  }
};

// 普通新建仍复用文件树的创建对话框。
const createCard = async (kind: 'card' | 'template') => {
  if (kind === 'template') return openTemplates();
  if (shouldShowFileTree.value) showFileTree.value = true;
  else showMobileFileTree.value = true;
  await nextTick();
  const tree = shouldShowFileTree.value ? fileTreeRef : mobileFileTreeRef;
  if (tree.value) tree.value.handleCreateSelect(kind);
  else watch(tree, panel => panel?.handleCreateSelect(kind), { once: true });
};

// 移动端控制函数
const toggleMobileFileTree = () => {
  showMobileFileTree.value = true;
};

const closeMobileFileTree = () => {
  showMobileFileTree.value = false;
};

const closePreviewDialog = () => {
  previewDialogOpen.value = false;
};

const handleMobileFileSelect = async (keys: Array<string | number>, option?: TreeOption) => {
  // 处理文件选择
  await handleFileSelect(keys, option);

  // 图片转到预览，卡牌进入表单。
  if (option && isImageFile(option) && currentImage.value) {
    closeMobileFileTree();
    if (!shouldShowImagePreview.value) previewDialogOpen.value = true;
    else showImagePreview.value = true;
  } else if (option?.type === 'card') {
    // 关闭移动端文件树模态框
    closeMobileFileTree();
  }
  // 文件夹保持打开，允许继续浏览。
};

const toggleFileTree = () => {
  if (!shouldShowFileTree.value) {
    showMobileFileTree.value ? closeMobileFileTree() : toggleMobileFileTree();
  } else {
    showFileTree.value = !showFileTree.value;
  }
};

const toggleImagePreview = () => {
  if (!shouldShowImagePreview.value) {
    previewDialogOpen.value ? closePreviewDialog() : showPreview();
  } else {
    showImagePreview.value = !showImagePreview.value;
  }
};

// 注意：必须放在两个函数都定义之后，否则 setup 期间触发 TDZ 报错，整个工作区渲染不出来
defineExpose({ toggleFileTree, toggleImagePreview, requestExit: () => goBack() });

const goBack = () => {
  if (batchSaving.value || formEditPanelRef.value?.saving) return;
  if (unsavedFilePaths.value.length) confirmExit.value = true;
  else emit('go-back');
};

// 检查是否是图片文件
const isImageFile = (option: TreeOption): boolean => {
  if (option.type === 'image') return true;
  
  if (typeof option.key === 'string' && option.path) {
    const extension = option.path.split('.').pop()?.toLowerCase() || '';
    return ['png', 'jpg', 'jpeg', 'gif', 'svg', 'webp', 'bmp', 'tiff', 'ico'].includes(extension);
  }
  
  return false;
};

// 从文件路径加载图片
const loadImageFromPath = async (imagePath: string): Promise<string | null> => {
  try {
    const fileInfo = await WorkspaceService.getFileInfo(imagePath);
    
    if (!fileInfo.is_image) {
      console.warn(t('workspaceMain.messages.notImageFormat'));
      return null;
    }
    
    const imageContent = await WorkspaceService.getImageContent(imagePath);
    return imageContent;
    
  } catch (error) {
    console.error('加载图片失败:', error);
    message.error(t('workspaceMain.messages.imageLoadFailed'));
    return null;
  }
};

const handleFileSelect = async (keys: Array<string | number>, option?: TreeOption) => {
  if (batchSaving.value || formEditPanelRef.value?.saving) {
    message.info(t('workspaceMain.exit.saving'));
    return;
  }
  if (option?.path && selectedFile.value?.path === option.path && option.type === 'card' && !formEditPanelRef.value?.loadFailed) return;
  selectedFile.value = option || null;
  currentImage.value = '';
  
  if (option && isImageFile(option)) {
    if (option.path) {
      const imageData = await loadImageFromPath(option.path);
      if (imageData && selectedFile.value?.path === option.path) {
        currentImage.value = imageData;
        // 移除手动调用 fitToContainer
      }
    }
  } else {
    // 如果选择的不是图片文件（比如一个 .card 文件），清空 currentImage
    // FormEditPanel 会在生成预览时通过 updatePreviewImage 来更新它
    // 这样可以避免切换文件时短暂显示旧图片
    if (option?.type !== 'card') {
      currentImage.value = '';
    }
  }
};

// 从内容包卡片管理跳转过来：选中指定卡牌文件
watch(
  () => props.pendingOpenCard,
  (filename) => {
    if (!filename) return;
    const option: TreeOption = {
      label: filename.split('/').pop() || filename,
      key: filename,
      type: 'card',
      path: filename,
      level: 1,
      mtime: 0,
      size: 0,
    };
    handleFileSelect([filename], option);
  },
  { immediate: true }
);

const updatePreviewImage = (image: PreviewImage) => {
  currentImage.value = image;
};

// 处理图片预览加载状态更新
const updatePreviewLoading = (loading: boolean) => {
  imagePreviewLoading.value = loading;
  console.log(`🔄 WorkspaceMain 接收到加载状态更新: ${loading ? '显示' : '隐藏'} 加载动画`);
};

// 处理编辑器端的面切换
const updatePreviewSide = (side: 'front' | 'back') => {
  currentPreviewSide.value = side;
  console.log(`📝 编辑器切换到${side}面，通知图片预览同步切换`);
};

// 处理图片预览端的面切换
const updatePreviewSideFromImage = (side: 'front' | 'back') => {
  currentPreviewSide.value = side;
  // 需要通知FormEditPanel切换
  if (formEditPanelRef.value && formEditPanelRef.value.setSideFromExternal) {
    formEditPanelRef.value.setSideFromExternal(side);
    console.log(`🖼️ 图片预览切换到${side}面，通知编辑器同步切换`);
  }
};

const refreshFileTree = () => {
  const treeRef = shouldShowFileTree.value ? fileTreeRef : mobileFileTreeRef;
  if (treeRef.value && typeof treeRef.value.refreshFileTree === 'function') {
    treeRef.value.refreshFileTree();
  }
};

// 暂存文件数据到缓存
const saveToCache = (filePath: string, data: any) => {
  if (!filePath) return;
  // 深拷贝数据，避免引用问题
  unsavedFilesCache.value.set(filePath, JSON.parse(JSON.stringify(data)));
  console.log(`💾 暂存文件数据: ${filePath}`, unsavedFilesCache.value.size, '个未保存文件');
};

// 从缓存加载文件数据
const loadFromCache = (filePath: string): any | null => {
  if (!filePath) return null;
  const cachedData = unsavedFilesCache.value.get(filePath);
  if (cachedData) {
    console.log(`📂 从暂存加载: ${filePath}`);
    // 返回深拷贝，避免修改缓存数据
    return JSON.parse(JSON.stringify(cachedData));
  }
  return null;
};

// 清除文件的暂存数据
const clearCache = (filePath: string) => {
  if (!filePath) return;
  const hadCache = unsavedFilesCache.value.has(filePath);
  unsavedFilesCache.value.delete(filePath);
  if (hadCache) {
    console.log(`🗑️ 清除暂存: ${filePath}`, unsavedFilesCache.value.size, '个未保存文件');
  }
};

// 保存所有未保存的文件
const saveAllUnsaved = async () => {
  const panel = formEditPanelRef.value;
  if (!panel || batchSaving.value || panel.saving) return false;
  batchSaving.value = true;
  try {
    // 当前卡面可能比切换文件前的快照更新，优先保存编辑器中的实时内容。
    if (panel.hasUnsavedChanges && !await panel.saveCard()) return false;
    const paths = Array.from(unsavedFilesCache.value.keys());
    if (paths.length) await panel.saveAllUnsaved(paths, unsavedFilesCache.value);
    return unsavedFilePaths.value.length === 0;
  } finally {
    batchSaving.value = false;
  }
};

const saveAndExit = async () => {
  if (await saveAllUnsaved()) emit('go-back');
};

// 拖拽调整大小相关代码保持不变
const isResizing = ref(false);
const resizeType = ref('');
let startX = 0;
let startWidth = 0;
let animationFrameId: number;

const throttledResize = (callback: Function) => {
  if (animationFrameId) {
    cancelAnimationFrame(animationFrameId);
  }
  animationFrameId = requestAnimationFrame(() => {
    callback();
  });
};

const startResize = (type: string, event: MouseEvent) => {
  isResizing.value = true;
  resizeType.value = type;
  startX = event.clientX;
  startWidth = type === 'fileTree' ? fileTreeWidth.value : imageWidth.value;

  document.body.style.cursor = 'col-resize';
  document.body.style.userSelect = 'none';
  document.body.style.pointerEvents = 'none';
  document.documentElement.style.setProperty('--resize-transition', 'none');

  document.addEventListener('mousemove', handleResizeEvent, { passive: true });
  document.addEventListener('mouseup', stopResize);
  event.preventDefault();
  event.stopPropagation();
};

const handleResizeEvent = (event: MouseEvent) => {
  if (!isResizing.value) return;
  throttledResize(() => {
    const deltaX = event.clientX - startX;
    if (resizeType.value === 'fileTree') {
      const newWidth = Math.max(200, Math.min(600, startWidth + deltaX));
      fileTreeWidth.value = newWidth;
    } else if (resizeType.value === 'form') {
      const newWidth = Math.max(250, Math.min(700, startWidth - deltaX));
      customWidth.value = newWidth;
    }
  });
};

const stopResize = () => {
  isResizing.value = false;
  resizeType.value = '';
  document.body.style.cursor = '';
  document.body.style.userSelect = '';
  document.body.style.pointerEvents = '';
  document.documentElement.style.setProperty('--resize-transition', '0.3s cubic-bezier(0.4, 0, 0.2, 1)');
  document.removeEventListener('mousemove', handleResizeEvent);
  document.removeEventListener('mouseup', stopResize);
  if (animationFrameId) {
    cancelAnimationFrame(animationFrameId);
  }
};

onMounted(() => {
  window.addEventListener('beforeunload', preventLostEdits);
  window.addEventListener('resize', handleResize, { passive: true });
  handleResize(); // 初始化

  // 恢复上次打开的文件（只恢复 .card）
  const last = localStorage.getItem(LAST_FILE_KEY);
  if (last && last.endsWith('.card') && !selectedFile.value) {
    const label = last.split('/').pop() || last;
    selectedFile.value = { key: last, path: last, type: 'card', label, isLeaf: true } as any;
  }
});

onUnmounted(() => {
  window.removeEventListener('beforeunload', preventLostEdits);
  window.removeEventListener('resize', handleResize);
  document.removeEventListener('mousemove', handleResizeEvent);
  document.removeEventListener('mouseup', stopResize);
  if (animationFrameId) {
    cancelAnimationFrame(animationFrameId);
  }
});
</script>

<!-- style 部分保持不变 -->
<style scoped>
.unsaved-list { max-height: 32vh; overflow: auto; overflow-wrap: anywhere; padding-left: 20px; color: var(--fg-2); }
:root {
  --resize-transition: 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

.workspace-main-container {
  display: flex;
  height: 100%;
  width: 100%;
  overflow: hidden;
  background: var(--bg);
  position: relative;
}

.workspace-main-container.is-resizing * {
  transition: none !important;
  pointer-events: none;
}

.resize-overlay {
  position: fixed;
  top: 0;
  left: 0;
  width: 100vw;
  height: 100vh;
  background: transparent;
  cursor: col-resize;
  z-index: 9999;
  pointer-events: all;
}

.mobile-modal-content {
  width: calc(100vw - 24px);
  height: 92vh;
  height: 92dvh;
  overflow: hidden;
  border-radius: var(--r-lg);
  box-shadow: var(--shadow);
}
.file-tree-modal { max-width: 480px; }
.image-modal { max-width: 1100px; }
.section-links {
  padding: 14px 12px;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(108px, 100%), 1fr));
  gap: 4px;
  border-top: 1px solid var(--line);
  background: var(--bg-2);
}
.section-links h3 { grid-column: 1 / -1; font-size: var(--fs-sm); margin: 0 6px 6px; font-weight: 600; }
.section-links button {
  display: flex;
  align-items: center;
  gap: 8px;
  text-align: left;
  font-size: var(--fs-sm);
  color: var(--fg-2);
  padding: 8px;
  border-radius: var(--r);
}
.section-links button:hover { background: var(--bg-3); }
.section-links button[aria-current] { color: var(--blue); background: var(--blue-bg); }
.section-links :deep(.n-icon) { flex: none; font-size: 16px; }
</style>
