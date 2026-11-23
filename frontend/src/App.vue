<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { Columns3, LayoutGrid, PanelLeftClose, PanelLeftOpen, Type } from '@lucide/vue'
import AnchoredPopover from './AnchoredPopover.vue'
import Comparison from './Comparison.vue'
import DatasetViewer from './DatasetViewer.vue'
import { applyFontScale, fontScales } from './fontScale.js'

const page = ref('review')
const settings = ref(false)
const narrowScreen = window.matchMedia('(max-width: 959px)')
const narrow = ref(narrowScreen.matches)
const sidebar = ref(!narrow.value)
const fontScale = ref(document.documentElement.dataset.fontScale)
const fontLabel = computed(() => fontScales.find(option => option.key === fontScale.value).label)
const sidebarLabel = computed(() => sidebar.value ? '收起病例栏' : '展开病例栏')

function handleWidth(event) {
  narrow.value = event.matches
  sidebar.value = !event.matches
}

function toggleSidebar() {
  sidebar.value = !sidebar.value
  if (sidebar.value && narrow.value) settings.value = false
}

function setSettings(open) {
  settings.value = open
  if (open && narrow.value) sidebar.value = false
}

function changePage(value) {
  document.dispatchEvent(new Event('close-viewer-popovers'))
  page.value = value
  if (narrow.value) sidebar.value = false
}

function changeFontScale(value) {
  applyFontScale(value)
  fontScale.value = value
}

onMounted(() => narrowScreen.addEventListener('change', handleWidth))
onUnmounted(() => narrowScreen.removeEventListener('change', handleWidth))
</script>
<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="toolbar-start">
        <button type="button" class="icon-button sidebar-toggle" :aria-label="sidebarLabel" :title="sidebarLabel" :aria-expanded="sidebar" @click="toggleSidebar">
          <PanelLeftClose v-if="sidebar" :size="17" /><PanelLeftOpen v-else :size="17" />
        </button>
        <nav class="segments mode-nav" aria-label="页面切换">
          <button type="button" :aria-pressed="page === 'review'" aria-label="数据集 Review" title="数据集 Review" @click="changePage('review')">
            <LayoutGrid :size="15" /><span class="mode-full">数据集 Review</span><span class="mode-short">Review</span>
          </button>
          <button type="button" :aria-pressed="page === 'compare'" aria-label="推理数据对比" title="推理数据对比" @click="changePage('compare')">
            <Columns3 :size="15" /><span class="mode-full">推理数据对比</span><span class="mode-short">推理对比</span>
          </button>
        </nav>
      </div>
      <div id="workspace-tools" class="toolbar-middle"></div>
      <div class="toolbar-end">
        <div id="comparison-tools"></div>
        <AnchoredPopover label="界面字体大小" panel-class="font-popover">
          <template #trigger="{ id, open }">
            <button type="button" class="tool-button font-button" :aria-controls="open ? id : undefined" :aria-expanded="open" :aria-label="`字号：${fontLabel}`" :title="`字号：${fontLabel}`">
              <Type :size="16" /><span>字号</span><small>{{ fontLabel }}</small>
            </button>
          </template>
          <h2>界面字体大小</h2>
          <label v-for="option in fontScales" :key="option.key" class="font-option">
            <input type="radio" name="font-scale" :value="option.key" :checked="fontScale === option.key" @change="changeFontScale(option.key)" />
            <span>{{ option.label }} <small>{{ option.size }}px</small></span>
            <span :style="{ fontSize: `${option.size}px` }" aria-hidden="true">Aa 病例</span>
          </label>
        </AnchoredPopover>
      </div>
    </header>
    <DatasetViewer v-show="page === 'review'" :active="page === 'review'" :sidebar="sidebar" @close-sidebar="sidebar = false" />
    <Comparison v-show="page === 'compare'" :active="page === 'compare'" :sidebar="sidebar" :settings="settings" @close-sidebar="sidebar = false" @update:settings="setSettings" />
  </div>
</template>
