<script setup>
import { onMounted, ref } from 'vue'
import { AlertCircle, ArrowUp, Folder, FolderOpen, X } from '@lucide/vue'
import ModalDialog from './ModalDialog.vue'

const emit = defineEmits(['choose', 'close'])
const roots = ref([])
const root = ref('')
const path = ref('')
const entries = ref([])
const error = ref('')
const busy = ref(true)
const attempted = ref('')
let version = 0

async function api(url) {
  const response = await fetch(url)
  const body = await response.json()
  if (!response.ok) throw new Error(body.detail || '读取失败')
  return body
}
async function browse(value, selectedRoot = root.value) {
  const current = ++version
  attempted.value = value
  busy.value = true
  error.value = ''
  try {
    const result = await api(`/api/files/browse?${new URLSearchParams({ path: value })}`)
    if (current !== version) return
    entries.value = result.filter(item => item.directory)
    root.value = selectedRoot
    path.value = value
  } catch (failure) {
    if (current === version) error.value = failure.message
  } finally {
    if (current === version) busy.value = false
  }
}

async function loadRoots() {
  busy.value = true
  error.value = ''
  try {
    roots.value = await api('/api/files/roots')
    if (roots.value.length) await browse(roots.value[0], roots.value[0])
  } catch (failure) {
    error.value = failure.message
  } finally {
    busy.value = false
  }
}

function changeRoot(event) {
  const value = event.target.value
  event.target.value = root.value
  browse(value, value)
}

function retry() {
  const value = attempted.value
  if (value) browse(value, roots.value.includes(value) ? value : root.value)
  else loadRoots()
}

onMounted(loadRoots)
</script>
<template>
  <ModalDialog label="选择服务器目录" panel-class="folder-picker" @close="emit('close')">
    <header class="dialog-heading">
      <h2><FolderOpen :size="18" />选择服务器目录</h2>
      <button type="button" class="icon-button" title="关闭" aria-label="关闭目录选择" @click="emit('close')"><X :size="17" /></button>
    </header>
    <div class="folder-navigation">
      <label><span>根目录</span><select :value="root" :title="root" :disabled="busy || !roots.length" @change="changeRoot"><option v-for="item in roots" :key="item" :value="item">{{ item }}</option></select></label>
      <div class="directory-field"><input :value="path" :title="path" aria-label="当前目录" readonly /><button type="button" :disabled="busy || !path || path === root" @click="browse(path.slice(0, path.lastIndexOf('/')) || '/')"><ArrowUp :size="15" />上级</button></div>
    </div>
    <div class="folder-list" :aria-busy="busy">
      <template v-if="busy"><div v-for="number in 5" :key="number" class="skeleton-row"></div></template>
      <div v-else-if="error" class="case-empty" role="alert"><AlertCircle :size="24" /><span>{{ error }}</span><button type="button" @click="retry">重试</button></div>
      <div v-else-if="!entries.length" class="case-empty"><FolderOpen :size="24" /><span>{{ path ? '当前目录无子文件夹' : '没有可用的根目录' }}</span></div>
      <button v-for="item in busy || error ? [] : entries" :key="item.path" type="button" class="folder-entry" :title="item.name" @click="browse(item.path)"><Folder :size="15" /><span>{{ item.name }}</span></button>
    </div>
    <footer class="dialog-actions">
      <button type="button" @click="emit('close')">取消</button>
      <button type="button" class="primary-button" :disabled="busy || !path || Boolean(error)" @click="emit('choose', path)">确认选择</button>
    </footer>
  </ModalDialog>
</template>
