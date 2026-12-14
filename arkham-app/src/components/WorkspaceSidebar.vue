<template>
  <aside class="workspace-sidebar" :class="{collapsed}">
    <div class="sidebar-header">
      <span class="studio-mark" aria-hidden="true"></span>
      <strong>{{ t('home.brand') }}<small>Arkham Horror</small></strong>
    </div>
    <button class="collapse-btn" :aria-expanded="!collapsed" :title="t(collapsed ? 'home.expand' : 'home.collapse')"
      @click="collapsed = !collapsed">
      <n-icon :component="collapsed ? ChevronForwardOutline : ChevronBackOutline" />
    </button>
    <nav :aria-label="t('workspace.sidebar.title')">
      <button v-for="item in items" :key="item.key" class="nav-item"
        :title="item.label" :aria-label="item.label" :aria-current="activeItem === item.key ? 'page' : undefined"
        @click="emit('item-select', item.key)">
        <n-icon size="19" :component="item.icon" />
        <span>{{ item.label }}</span>
      </button>
    </nav>
    <button class="nav-item home" :title="t('workspace.sidebar.backToHome')" @click="emit('go-back')">
      <n-icon size="19" :component="HomeOutline" />
      <span>{{ t('workspace.sidebar.backToHome') }}</span>
    </button>
  </aside>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  AlbumsOutline, CubeOutline, LanguageOutline, SettingsOutline, InformationCircleOutline,
  ChevronForwardOutline, ChevronBackOutline, HomeOutline
} from '@vicons/ionicons5'

defineProps<{ activeItem: string }>()
const emit = defineEmits<{ 'item-select': [key: string]; 'go-back': [] }>()
const { t } = useI18n()
const key = 'arkham-app-rail-collapsed'
const collapsed = ref(localStorage.getItem(key) === '1')
watch(collapsed, value => localStorage.setItem(key, value ? '1' : '0'))
const items = computed(() => [
  { key: 'workspace', label: t('workspace.sidebar.navItems.workspace'), icon: AlbumsOutline },
  { key: 'content-package', label: t('workspace.sidebar.navItems.contentPackage'), icon: CubeOutline },
  { key: 'language-config', label: t('workspace.sidebar.navItems.languageConfig'), icon: LanguageOutline },
  { key: 'settings', label: t('workspace.sidebar.navItems.settings'), icon: SettingsOutline },
  { key: 'about', label: t('workspace.sidebar.navItems.about'), icon: InformationCircleOutline }
])
</script>

<style scoped>
.workspace-sidebar {
  display: flex; flex-direction: column; position: relative; flex: 0 0 var(--rail-w);
  background: var(--rail-bg); border-right: 1px solid var(--line); min-width: 0;
}
.sidebar-header {
  display: flex; align-items: center; gap: 10px; padding: 0 16px;
  flex: 0 0 var(--topbar-h); box-sizing: border-box; border-bottom: 1px solid var(--line);
  font-size: 16px;
}
.sidebar-header strong { line-height:1.25; }
.sidebar-header small { display:block; font-size:12px; font-weight:400; color:var(--fg-3); }
.collapse-btn {
  position: absolute; top: calc(var(--topbar-h) + 23px); right: -11px; z-index: 5;
  background: var(--bg-2); border: 1px solid var(--line); color: var(--fg-2);
  border-radius: 50%; width: 22px; height: 22px; display: grid; place-items: center;
}
nav { flex: 1; overflow: auto; padding: 14px 10px; }
.nav-item {
  display: flex; align-items: center; gap: 12px; text-align: left; width: 100%;
  min-height: 38px; padding: 8px 12px; margin-bottom: 4px; border-radius: var(--r); color: var(--fg-2);
}
.home { margin: 12px 10px; width: auto; }
.nav-item:hover, .collapse-btn:hover { background: var(--bg-3); color: var(--blue); }
.nav-item[aria-current] { color: var(--blue); background: var(--blue-bg); font-weight: 600; }
@media (min-width: 769px) {
  .nav-item:nth-child(4) { margin-top:16px; position:relative; }
  .nav-item:nth-child(4)::before { content:""; position:absolute; inset:-9px 8px auto; border-top:1px solid var(--line); }
  .collapsed { flex-basis: var(--rail-mini); }
  .collapsed strong, .collapsed button span { display: none; }
  .collapsed .nav-item { justify-content: center; }
}
@media (max-width: 768px) {
  .workspace-sidebar { order: 1; flex: none; border-top: 1px solid var(--line); padding-bottom: env(safe-area-inset-bottom); }
  .home, .sidebar-header, .collapse-btn { display: none; }
  nav { display: grid; grid-template-columns: repeat(5, minmax(0,1fr)); padding: 4px; }
  .nav-item { flex-direction: column; padding: 6px 0; margin: 0; gap: 4px; font-size: 11px; }
  .nav-item span { text-overflow: ellipsis; white-space: nowrap; overflow: hidden; max-width: 100%; }
}
</style>
