<script setup lang="ts">
import { ref, computed, watch, defineAsyncComponent } from 'vue';
import { NConfigProvider, NGlobalStyle, NMessageProvider, darkTheme, zhCN, dateZhCN } from 'naive-ui';
import { useI18n } from 'vue-i18n';
import type { GlobalTheme, GlobalThemeOverrides } from 'naive-ui';
import HomePage from './pages/HomePage.vue';
const WorkspacePage = defineAsyncComponent(() => import("./pages/WorkspacePage.vue"));

// 主题状态：优先读本地记录，其次跟随系统（参考 mc-i10n 的双主题）
const THEME_KEY = 'arkham-app-theme';
const initialDark = (() => {
  const saved = localStorage.getItem(THEME_KEY);
  if (saved === 'dark') return true;
  if (saved === 'light') return false;
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false;
})();
const theme = ref<GlobalTheme | null>(initialDark ? darkTheme : null);

// 计算属性，方便传递给子组件
const isDark = computed(() => theme.value !== null);

// 切换主题的函数
const toggleTheme = () => {
  theme.value = theme.value === null ? darkTheme : null;
};

// CSS 令牌与 Naive UI 主题保持同步：<html data-theme="dark|light">
const syncThemeAttr = () => {
  const mode = isDark.value ? 'dark' : 'light';
  document.documentElement.dataset.theme = mode;
  localStorage.setItem(THEME_KEY, mode);
};
watch(isDark, syncThemeAttr, { immediate: true, flush: 'sync' });
const { locale } = useI18n();
watch(locale, lang => { document.documentElement.lang = lang === 'zh' ? 'zh-CN' : lang }, { immediate: true });
// Naive UI 会对传入的颜色计算透明度，读取实际色值而非 CSS var() 表达式。
const overrides = computed<GlobalThemeOverrides>(() => {
  const css = getComputedStyle(document.documentElement);
  const color = (name: string) => css.getPropertyValue('--' + name).trim();
  return { common: {
    fontFamily: color('font'), borderRadius: color('r'), borderRadiusSmall: color('r-sm'),
    primaryColor: color('blue'), primaryColorHover: isDark.value ? '#a4e1d6' : '#10584a',
    primaryColorPressed: isDark.value ? '#66b7ad' : '#133e39', primaryColorSuppl: color('blue'),
    bodyColor: color('bg'), cardColor: color('bg-2'), modalColor: color('bg-2'),
    popoverColor: color('bg-2'), hoverColor: color('bg-3'), dividerColor: color('line'),
    borderColor: color('line-2'), textColor1: color('fg'), textColor2: color('fg-2'),
    textColor3: color('fg-3')
  }, Button: {
    colorPrimary: color('action'), colorHoverPrimary: color('action-hover'),
    colorPressedPrimary: color('action-hover'), colorFocusPrimary: color('action-hover'),
    textColorPrimary: color('on-action'), textColorHoverPrimary: color('on-action'),
    textColorFocusPrimary: color('on-action'), textColorPressedPrimary: color('on-action'),
    borderPrimary: '1px solid transparent', borderHoverPrimary: '1px solid transparent',
    borderFocusPrimary: '1px solid transparent', borderPressedPrimary: '1px solid transparent'
  } };
});

// ========== 页面路由状态 ==========
const currentPage = ref<'home' | 'workspace'>('home');

// 工作区页面参数
interface WorkspaceParams {
  mode: 'file' | 'folder';
  projectPath: string;
  projectName: string;
}

const workspaceParams = ref<WorkspaceParams>({
  mode: 'file',
  projectPath: '',
  projectName: ''
});

// 导航到工作区
const navigateToWorkspace = (params: WorkspaceParams) => {
  workspaceParams.value = params;
  currentPage.value = 'workspace';
};

// 返回首页
const navigateToHome = () => {
  currentPage.value = 'home';
};
</script>

<template>
  <n-config-provider :theme="theme" :theme-overrides="overrides"
    :locale="locale === 'zh' ? zhCN : null" :date-locale="locale === 'zh' ? dateZhCN : null" >
    <n-global-style />
    <n-message-provider>
      <!-- 首页 -->
      <HomePage 
        v-if="currentPage === 'home'"
        :is-dark="isDark" 
        @toggle-theme="toggleTheme"
        @navigate-to-workspace="navigateToWorkspace"
      />
      
      <!-- 工作区页面 -->
      <WorkspacePage
        v-else-if="currentPage === 'workspace'"
        :mode="workspaceParams.mode"
        :project-path="workspaceParams.projectPath"
        :project-name="workspaceParams.projectName"
        :is-dark="isDark"
        @toggle-theme="toggleTheme"
        @navigate-to-home="navigateToHome"
      />
    </n-message-provider>
  </n-config-provider>
</template>

<style>
/* ================= 全局样式重置 ================= */
/* 
  从根源上禁止页面滚动，这是桌面端应用的关键。
  内容滚动应在各自的容器内处理。
*/
html, body, #app {
  height: 100%;
  width: 100%;
  margin: 0;
  padding: 0;
  overflow: hidden; /* 核心：禁止任何滚动 */
  font-family: var(--font);
}
</style>
