<script setup>
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { Search, RotateCcw, Crosshair, ChevronLeft, ChevronRight, LoaderCircle, Scan, AlertCircle } from '@lucide/vue'
import ImagePane from './ImagePane.vue'

const datasets = ref([])
const dataset = ref('curated')
const cases = ref([])
const selected = ref('')
const query = ref('')
const info = ref(null)
const error = ref('')
const busy = ref(false)
const axis = ref('axial')
const crosshair = ref(true)
const zoom = ref(1)
const pan = reactive({ x: 0, y: 0 })
const cursor = reactive({ x: 0, y: 0, z: 0 })
const panes = reactive(['T1W', 'T1c', 'T2W', 'T2FLAIR', 'CBV', 'CBF'].map((modality, id) => ({ id, modality, channel: 0 })))
const axisIndex = computed(() => ({ sagittal: 0, coronal: 1, axial: 2 })[axis.value])
const axisKey = computed(() => ['x', 'y', 'z'][axisIndex.value])
const slice = computed({ get: () => cursor[axisKey.value], set: (value) => { cursor[axisKey.value] = Number(value) } })
const maximum = computed(() => info.value ? info.value.shape[axisIndex.value] - 1 : 0)
const groups = computed(() => {
  const result = {}
  const search = query.value.trim().toLowerCase()
  for (const entry of cases.value) {
    if (search && !entry.case_id.toLowerCase().includes(search)) continue
    ;(result[entry.category] ??= []).push(entry)
  }
  return result
})
const visibleCount = computed(() => Object.values(groups.value).reduce((sum, list) => sum + list.length, 0))
let selectionVersion = 0

async function api(path) {
  const response = await fetch(path)
  if (!response.ok) throw new Error((await response.json()).detail || '读取失败')
  return response.json()
}
function resetView() {
  zoom.value = 1
  pan.x = 0
  pan.y = 0
}
function step(amount) {
  slice.value = Math.max(0, Math.min(maximum.value, slice.value + amount))
}
function setCursor(value) {
  Object.assign(cursor, value)
}
function setPan(value) {
  pan.x = value.x
  pan.y = value.y
}
async function loadDataset() {
  const previousCase = info.value?.case_id
  const version = ++selectionVersion
  busy.value = true
  error.value = ''
  info.value = null
  selected.value = ''
  cases.value = []
  query.value = ''
  try {
    const entries = await api(`/api/datasets/${dataset.value}/cases`)
    if (version !== selectionVersion) return
    cases.value = entries
    if (entries.length) selected.value = (entries.find(entry => entry.case_id === previousCase) || entries[0]).key
    else busy.value = false
  } catch (failure) {
    if (version !== selectionVersion) return
    error.value = failure.message
    busy.value = false
  }
}
async function loadCase() {
  if (!selected.value) return
  const version = ++selectionVersion
  busy.value = true
  error.value = ''
  info.value = null
  resetView()
  try {
    const result = await api(`/api/datasets/${dataset.value}/cases/${selected.value}`)
    if (version !== selectionVersion) return
    info.value = result
    Object.assign(cursor, { x: Math.floor(result.shape[0] / 2), y: Math.floor(result.shape[1] / 2), z: Math.floor(result.shape[2] / 2) })
    for (const pane of panes) {
      if (!result.modalities.some(item => item.name === pane.modality)) pane.modality = result.modalities[0].name
      pane.channel = 0
    }
  } catch (failure) {
    if (version !== selectionVersion) return
    error.value = failure.message
  } finally {
    if (version === selectionVersion) busy.value = false
  }
}
function onKey(event) {
  if (['INPUT', 'SELECT', 'TEXTAREA'].includes(event.target.tagName)) return
  if (['+', '=', '-', '0'].includes(event.key)) {
    event.preventDefault()
    if (event.key === '0') resetView()
    else zoom.value = Math.max(0.25, Math.min(8, zoom.value * (event.key === '-' ? 1 / 1.1 : 1.1)))
    return
  }
  if (['ArrowUp', 'ArrowRight', 'ArrowDown', 'ArrowLeft'].includes(event.key)) {
    event.preventDefault()
    step(['ArrowUp', 'ArrowRight'].includes(event.key) ? 1 : -1)
  }
}
watch(dataset, loadDataset)
watch(selected, loadCase)
watch(axis, resetView)
onMounted(async () => {
  window.addEventListener('keydown', onKey)
  try {
    datasets.value = await api('/api/datasets')
    await loadDataset()
  } catch (failure) { error.value = failure.message }
})
onUnmounted(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand"><Scan :size="23" :stroke-width="1.6" /><strong>MRI Viewer</strong></div>
      <select v-model="dataset" aria-label="数据集" class="dataset-select">
        <option v-for="entry in datasets" :key="entry.id" :value="entry.id">{{ entry.name }}</option>
      </select>
      <div class="topbar-space"></div>
      <select v-model="axis" aria-label="观察方向" class="axis-select"><option value="axial">轴位</option><option value="coronal">冠状位</option><option value="sagittal">矢状位</option></select>
      <button class="icon-button" :class="{ active: crosshair }" @click="crosshair = !crosshair" aria-label="切换十字定位线" title="十字定位线"><Crosshair :size="18" /></button>
      <button class="reset-button" @click="resetView" aria-label="重置视图" title="重置视图"><RotateCcw :size="16" /><span>重置视图</span></button>
    </header>
    <aside class="sidebar">
      <div class="sidebar-heading"><h1>病例</h1><span>{{ cases.length }}</span></div>
      <label class="search-box"><Search :size="17" /><input v-model="query" type="search" placeholder="搜索病例" aria-label="搜索病例" /></label>
      <div class="case-list">
        <section v-for="(entries, category) in groups" :key="category" class="case-group">
          <div class="group-title"><span>{{ category }}</span><span>{{ entries.length }}</span></div>
          <button v-for="entry in entries" :key="entry.key" class="case-button" :class="{ selected: selected === entry.key }" :title="entry.case_id" @click="selected = entry.key">{{ entry.case_id }}</button>
        </section>
        <div v-if="!busy && visibleCount === 0" class="empty-list">没有匹配的病例</div>
      </div>
      <div class="sidebar-bottom"><span class="readonly-dot"></span>只读浏览<span>NIfTI</span></div>
    </aside>
    <main class="workspace">
      <div v-if="error" role="alert" class="workspace-state error-state"><AlertCircle :size="26" /><strong>无法读取病例</strong><span>{{ error }}</span><button @click="selected ? loadCase() : loadDataset()">重新加载</button></div>
      <div v-else-if="!info" class="workspace-state"><LoaderCircle v-if="busy" :size="26" class="spin" /><span>{{ busy ? '正在读取病例…' : '选择一个病例开始浏览' }}</span></div>
      <div v-else class="image-grid">
        <ImagePane v-for="pane in panes" :key="`${dataset}-${selected}-${pane.id}`" :dataset="dataset" :case-key="selected" :info="info" :axis="axis" :index="slice" :cursor="cursor" :crosshair="crosshair" :zoom="zoom" :pan="pan" v-model:modality="pane.modality" v-model:channel="pane.channel" @step="step" @zoom="zoom = $event" @pan="setPan" @cursor="setCursor" />
      </div>
      <footer class="slice-bar">
        <div class="slice-label">切片 <strong>{{ info ? slice + 1 : '—' }}</strong><span>/ {{ info ? maximum + 1 : '—' }}</span></div>
        <button class="icon-button" aria-label="上一张切片" :disabled="!info || slice === 0" @click="step(-1)"><ChevronLeft :size="18" /></button>
        <input v-model.number="slice" aria-label="切片位置" class="slice-slider" type="range" min="0" :max="maximum" :disabled="!info" />
        <button class="icon-button" aria-label="下一张切片" :disabled="!info || slice === maximum" @click="step(1)"><ChevronRight :size="18" /></button>
        <span class="zoom-value">{{ Math.round(zoom * 100) }}%</span>
        <span class="interaction-hint">滚轮切片 · Ctrl + 滚轮缩放 · 拖动平移</span>
      </footer>
    </main>
  </div>
</template>
