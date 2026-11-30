<script setup>
import { computed, onMounted, onUnmounted, provide, reactive, ref } from 'vue'
import { Columns3, LayoutGrid, LoaderCircle, LogOut, PanelLeftClose, PanelLeftOpen, Shield, Type, User } from '@lucide/vue'
import AnchoredPopover from './AnchoredPopover.vue'
import Comparison from './Comparison.vue'
import DatasetViewer from './DatasetViewer.vue'
import LoginView from './LoginView.vue'
import { applyFontScale, fontScales } from './fontScale.js'
import { clearSliceCache } from './sliceCache.js'

const page = ref('review')
const settings = ref(false)
const narrowScreen = window.matchMedia('(max-width: 959px)')
const narrow = ref(narrowScreen.matches)
const sidebar = ref(!narrow.value)
const fontScale = ref(document.documentElement.dataset.fontScale)
const fontLabel = computed(() => fontScales.find(option => option.key === fontScale.value)?.label ?? '标准')
const sidebarLabel = computed(() => sidebar.value ? '收起病例栏' : '展开病例栏')

const authReady = ref(false)
const auth = reactive({
  mode: 'none',
  authenticated: false,
  user: null,
  get isAdmin() {
    return this.mode === 'none' || this.user?.role === 'admin'
  },
  get isReviewer() {
    return this.mode === 'none' || this.user?.role === 'admin' || this.user?.role === 'reviewer'
  },
})
provide('auth', auth)

const showLogin = computed(() => authReady.value && auth.mode !== 'none' && !auth.authenticated)

function applyAuthStatus(status) {
  auth.mode = status.mode || 'none'
  auth.authenticated = Boolean(status.authenticated)
  auth.user = status.user || null
}

async function checkAuth() {
  try {
    const response = await fetch('/api/auth/status')
    if (response.ok) applyAuthStatus(await response.json())
    else applyAuthStatus({ mode: 'none', authenticated: true, user: { username: 'local', role: 'admin' } })
  } catch {
    applyAuthStatus({ mode: 'none', authenticated: true, user: { username: 'local', role: 'admin' } })
  } finally {
    authReady.value = true
  }
}

function handleAuthenticated(status) {
  clearSliceCache()
  applyAuthStatus(status)
}

function handleAuthExpired() {
  if (auth.mode !== 'none') {
    clearSliceCache()
    auth.authenticated = false
    auth.user = null
  }
}

async function logout() {
  await fetch('/api/auth/logout', { method: 'POST' }).catch(() => null)
  clearSliceCache()
  auth.authenticated = false
  auth.user = null
}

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

onMounted(() => {
  narrowScreen.addEventListener('change', handleWidth)
  window.addEventListener('viewer-auth-expired', handleAuthExpired)
  checkAuth()
})
onUnmounted(() => {
  narrowScreen.removeEventListener('change', handleWidth)
  window.removeEventListener('viewer-auth-expired', handleAuthExpired)
})
</script>
<template>
  <div v-if="!authReady" class="app-shell">
    <div class="workspace-state">
      <span class="loading-indicator" role="status"><LoaderCircle :size="15" class="spin" />正在初始化工作台…</span>
    </div>
  </div>
  <LoginView v-else-if="showLogin" :mode="auth.mode" @authenticated="handleAuthenticated" />
  <div v-else class="app-shell">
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
              <Type :size="16" /><span class="font-label-text">字号</span><small>{{ fontLabel }}</small>
            </button>
          </template>
          <h2>界面字体大小</h2>
          <label v-for="option in fontScales" :key="option.key" class="font-option">
            <input type="radio" name="font-scale" :value="option.key" :checked="fontScale === option.key" @change="changeFontScale(option.key)" />
            <span>{{ option.label }} <small>{{ option.size }}px</small></span>
            <span :style="{ fontSize: `${option.size}px` }" aria-hidden="true">Aa 病例</span>
          </label>
        </AnchoredPopover>
        <div v-if="auth.mode !== 'none' && auth.authenticated" class="user-chip" :title="`当前账号：${auth.user?.username} (${auth.user?.role})`">
          <Shield v-if="auth.isAdmin" :size="13" /><User v-else :size="13" />
          <span class="user-name">{{ auth.user?.username }}</span>
          <button type="button" class="icon-button user-logout" aria-label="退出登录" title="退出登录" @click="logout">
            <LogOut :size="14" />
          </button>
        </div>
      </div>
    </header>
    <DatasetViewer v-show="page === 'review'" :active="page === 'review'" :sidebar="sidebar" @close-sidebar="sidebar = false" />
    <Comparison v-show="page === 'compare'" :active="page === 'compare'" :sidebar="sidebar" :settings="settings" @close-sidebar="sidebar = false" @update:settings="setSettings" />
  </div>
</template>
