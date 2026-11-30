<script setup>
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { AlertCircle, LoaderCircle, Palette, Scan } from '@lucide/vue'
import AnchoredPopover from './AnchoredPopover.vue'
import CaseSidebar from './CaseSidebar.vue'
import ImagePane from './ImagePane.vue'
import SliceBar from './SliceBar.vue'
import WorkspaceTools from './WorkspaceTools.vue'
import { isQuantitativeModality } from './colormaps.js'
import { handleWorkspaceKey } from './workspaceKeys.js'

const props = defineProps({ active: Boolean, sidebar: Boolean })
defineEmits(['close-sidebar'])

const datasets = ref([])
const dataset = ref('')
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
const pixelated = ref(false)
const maximizedPaneId = ref(null)
const colorbarPolicy = ref('all') // 'all' | 'quant' | 'none'
const maskOverlay = ref({ modality: '', mode: 'both', color: 'emerald', opacity: 0.38 })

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
  if (response.status === 401) {
    window.dispatchEvent(new Event('viewer-auth-expired'))
    throw new Error('登录状态已失效，请重新登录')
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new Error(body.detail || '读取失败')
  }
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

function shouldShowColorbar(modality) {
  if (colorbarPolicy.value === 'none') return false
  if (colorbarPolicy.value === 'quant') return isQuantitativeModality(modality)
  return true
}

function toggleMaximize(paneId) {
  maximizedPaneId.value = maximizedPaneId.value === paneId ? null : paneId
}

async function loadDataset() {
  if (!dataset.value) return
  const previousCase = info.value?.case_id
  const version = ++selectionVersion
  busy.value = true
  error.value = ''
  info.value = null
  selected.value = ''
  cases.value = []
  query.value = ''
  categoryFilter.value = ''
  maximizedPaneId.value = null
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

    const availableNames = result.modalities.map(m => m.name)
    const used = new Set(panes.map(p => p.modality).filter(m => availableNames.includes(m)))
    for (const pane of panes) {
      if (!availableNames.includes(pane.modality)) {
        const nextMod = availableNames.find(m => !used.has(m)) ?? availableNames[0]
        if (nextMod) {
          pane.modality = nextMod
          used.add(nextMod)
        }
      }
      pane.channel = 0
    }
    if (maskOverlay.value.modality && !availableNames.includes(maskOverlay.value.modality)) {
      maskOverlay.value = { ...maskOverlay.value, modality: '' }
    }
  } catch (failure) {
    if (version !== selectionVersion) return
    error.value = failure.message
  } finally {
    if (version === selectionVersion) busy.value = false
  }
}

function stepCase(delta) {
  if (!filteredCases.value.length) return
  const idx = filteredCases.value.findIndex(item => item.key === selected.value)
  const nextIdx = idx < 0 ? 0 : Math.max(0, Math.min(filteredCases.value.length - 1, idx + delta))
  selected.value = filteredCases.value[nextIdx].key
}

function onKey(event) {
  if (!props.active) return
  if (event.key === 'Escape' && maximizedPaneId.value !== null) {
    event.preventDefault()
    maximizedPaneId.value = null
    return
  }
  if (!event.target.closest?.('input, select, textarea, [contenteditable], [role="dialog"]')) {
    if (event.key === '[') { event.preventDefault(); stepCase(-1); return }
    if (event.key === ']') { event.preventDefault(); stepCase(1); return }
  }
  if (info.value) {
    handleWorkspaceKey(event, step, factor => { zoom.value = Math.max(0.25, Math.min(8, zoom.value * factor)) }, resetView)
  }
}

watch(dataset, loadDataset)
watch(selected, loadCase)
watch(axis, resetView)
onMounted(async () => {
  window.addEventListener('keydown', onKey)
  try {
    datasets.value = await api('/api/datasets')
    const available = datasets.value.filter(d => d.available !== false)
    const preferred = available.find(d => d.id === 'curated') ?? available[0] ?? datasets.value[0]
    if (preferred) dataset.value = preferred.id
  } catch (failure) { error.value = failure.message }
})
onUnmounted(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <div class="viewer-layout">
    <Teleport v-if="active" defer to="#workspace-tools">
      <WorkspaceTools
        v-model:dataset="dataset"
        v-model:axis="axis"
        v-model:crosshair="crosshair"
        v-model:maskOverlay="maskOverlay"
        :datasets="datasets"
        dataset-label="数据集"
        :case-id="info?.case_id"
        :case-category="info?.category"
        :modalities="info?.modalities ?? []"
        @reset="resetView"
      />
      <AnchoredPopover label="色条显示" panel-class="colorbar-policy-popover">
        <template #trigger="{ id, open }">
          <button type="button" class="tool-button" :aria-controls="open ? id : undefined" :aria-expanded="open" aria-label="色条显示策略" title="色条显示策略">
            <Palette :size="15" /><span>色条</span>
          </button>
        </template>
        <h2>视窗色条显示</h2>
        <div class="policy-options">
          <label class="font-option"><input v-model="colorbarPolicy" type="radio" value="all" /><span>全部视窗显示</span></label>
          <label class="font-option"><input v-model="colorbarPolicy" type="radio" value="quant" /><span>仅参数图 (CBV/CBF)</span></label>
          <label class="font-option"><input v-model="colorbarPolicy" type="radio" value="none" /><span>全部隐藏</span></label>
        </div>
      </AnchoredPopover>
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
      <div v-if="info" class="image-grid" :class="{ 'has-maximized': maximizedPaneId !== null }">
        <ImagePane
          v-for="pane in panes"
          v-show="maximizedPaneId === null || maximizedPaneId === pane.id"
          :key="`${dataset}-${selected}-${pane.id}`"
          :dataset="dataset"
          :case-key="selected"
          :info="info"
          :axis="axis"
          :index="slice"
          :cursor="cursor"
          :crosshair="crosshair"
          :zoom="zoom"
          :pan="pan"
          :mask-overlay="maskOverlay"
          :show-colorbar="shouldShowColorbar(pane.modality)"
          :pixelated="pixelated"
          :maximized="maximizedPaneId === pane.id"
          v-model:modality="pane.modality"
          v-model:channel="pane.channel"
          @step="step"
          @zoom="zoom = $event"
          @pan="setPan"
          @cursor="setCursor"
          @toggle-maximize="toggleMaximize(pane.id)"
        />
      </div>
      <div v-else class="workspace-state">
        <span v-if="busy" class="loading-indicator" role="status"><LoaderCircle :size="15" class="spin" />正在加载影像…</span>
        <template v-else-if="!error"><Scan :size="24" /><span>选择一个病例开始浏览</span></template>
      </div>
      <SliceBar v-model="slice" v-model:pixelated="pixelated" :ready="Boolean(info)" :maximum="maximum" :zoom="zoom" :cursor="cursor" :spacing="info?.spacing" @step="step" @reset="resetView" />
    </main>
  </div>
</template>
