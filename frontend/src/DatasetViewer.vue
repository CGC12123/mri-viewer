<script setup>
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { LoaderCircle, Scan, AlertCircle } from '@lucide/vue'
import CaseSidebar from './CaseSidebar.vue'
import ImagePane from './ImagePane.vue'
import SliceBar from './SliceBar.vue'
import WorkspaceTools from './WorkspaceTools.vue'
import { handleWorkspaceKey } from './workspaceKeys.js'

const props = defineProps({ active: Boolean, sidebar: Boolean })
defineEmits(['close-sidebar'])

const datasets = ref([])
const dataset = ref('curated')
const cases = ref([])
const selected = ref('')
const query = ref('')
const categoryFilter = ref('')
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
const categories = computed(() => {
  const counts = new Map()
  for (const entry of cases.value) counts.set(entry.category, (counts.get(entry.category) ?? 0) + 1)
  return counts
})
const filteredCases = computed(() => {
  const search = query.value.trim().toLowerCase()
  return cases.value.filter(entry => (!categoryFilter.value || entry.category === categoryFilter.value) && entry.case_id.toLowerCase().includes(search))
})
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
  categoryFilter.value = ''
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
  if (props.active && info.value) handleWorkspaceKey(event, step, factor => { zoom.value = Math.max(0.25, Math.min(8, zoom.value * factor)) }, resetView)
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
  <div class="viewer-layout">
    <Teleport v-if="active" defer to="#workspace-tools">
      <WorkspaceTools v-model:dataset="dataset" v-model:axis="axis" v-model:crosshair="crosshair" :datasets="datasets" dataset-label="数据集" @reset="resetView" />
    </Teleport>
    <button v-if="sidebar" class="sidebar-backdrop" type="button" aria-label="收起病例栏" tabindex="-1" @click="$emit('close-sidebar')"></button>
    <Transition name="sidebar-slide">
      <CaseSidebar v-if="sidebar" v-model:query="query" :entries="filteredCases" :selected="selected" :busy="busy" @select="selected = $event">
        <template #filter>
          <select v-if="categories.size" v-model="categoryFilter" aria-label="病例分类">
            <option value="">全部分类 ({{ cases.length }})</option>
            <option v-for="[category, count] in categories" :key="category" :value="category">{{ category }} ({{ count }})</option>
          </select>
        </template>
        <template #stats>共 {{ filteredCases.length }} / {{ cases.length }} 例</template>
        <template #entry="{ entry }"><span v-if="!categoryFilter" class="case-category" :title="entry.category">{{ entry.category }}</span></template>
        <template #empty><span>当前数据集没有病例</span></template>
      </CaseSidebar>
    </Transition>
    <main class="workspace">
      <div v-if="error" role="alert" class="notice"><AlertCircle :size="16" /><span>{{ error }}</span><button @click="selected ? loadCase() : loadDataset()">重试</button></div>
      <div v-if="info" class="image-grid">
        <ImagePane v-for="pane in panes" :key="`${dataset}-${selected}-${pane.id}`" :dataset="dataset" :case-key="selected" :info="info" :axis="axis" :index="slice" :cursor="cursor" :crosshair="crosshair" :zoom="zoom" :pan="pan" v-model:modality="pane.modality" v-model:channel="pane.channel" @step="step" @zoom="zoom = $event" @pan="setPan" @cursor="setCursor" />
      </div>
      <div v-else class="workspace-state">
        <span v-if="busy" class="loading-indicator" role="status"><LoaderCircle :size="15" class="spin" />正在加载影像…</span>
        <template v-else-if="!error"><Scan :size="24" /><span>选择一个病例开始浏览</span></template>
      </div>
      <SliceBar v-model="slice" :ready="Boolean(info)" :maximum="maximum" :zoom="zoom" @step="step" @reset="resetView" />
    </main>
  </div>
</template>
