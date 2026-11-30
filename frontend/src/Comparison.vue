<script setup>
import { computed, inject, nextTick, onUnmounted, reactive, ref, watch } from 'vue'
import { AlertCircle, AlertTriangle, Check, Eye, FileSearch, LoaderCircle, Palette, Plus, RefreshCw, Save, SlidersHorizontal, X } from '@lucide/vue'
import AnchoredPopover from './AnchoredPopover.vue'
import CaseSidebar from './CaseSidebar.vue'
import ComparisonPlaceholder from './ComparisonPlaceholder.vue'
import DirectoryField from './DirectoryField.vue'
import FolderPicker from './FolderPicker.vue'
import ImagePane from './ImagePane.vue'
import MethodCard from './MethodCard.vue'
import ModalDialog from './ModalDialog.vue'
import SliceBar from './SliceBar.vue'
import WorkspaceTools from './WorkspaceTools.vue'
import { COLORMAPS, buildColorbarGradient, defaultMapForModality } from './colormaps.js'
import { clearSliceCache } from './sliceCache.js'
import { handleWorkspaceKey } from './workspaceKeys.js'

const props = defineProps({ active: Boolean, sidebar: Boolean, settings: Boolean })
const emit = defineEmits(['update:settings', 'close-sidebar'])
const auth = inject('auth', reactive({ isAdmin: true }))

const taskName = '推理数据对比'
const defaultInputs = ['T1W', 'T1c', 'T2W', 'T2FLAIR']
const datasets = ref([]), sources = ref([]), cases = ref([]), task = ref(null), info = ref(null)
const dataset = ref(''), selected = ref(''), query = ref(''), error = ref(''), action = ref('')
const scans = ref({}), matches = ref({}), enabled = ref([]), inputs = ref([...defaultInputs]), sourceEdits = ref({})
const fallbackModalities = ref([])
const referenceRoot = ref(''), referenceName = ref(''), newRoot = ref(''), newName = ref('')
const newDataset = ref(false), newMethod = ref(false), referenceInput = ref(null), methodInput = ref(null)
const formError = ref(''), formScope = ref(''), nextDataset = ref(''), toast = ref(''), highlightedSource = ref('')
const axis = ref('axial'), crosshair = ref(true), zoom = ref(1), picker = ref(''), loadingCase = ref(false)
const cursor = reactive({ x: 0, y: 0, z: 0 }), pan = reactive({ x: 0, y: 0 })

// New comparison display & scientific tools state
const compareMode = ref('raw') // 'raw' | 'diff' | 'absdiff'
const scaleMode = ref('unified') // 'unified' | 'independent'
const colorbarMode = ref('unified') // 'unified' | 'per-pane'
const showInputColorbar = ref(false)
const maskOverlay = ref({ modality: '', mode: 'both', color: 'emerald', opacity: 0.38 })
const pixelated = ref(false)
const blinkGt = ref(false)
const maximizedTarget = ref(null) // null | { kind: 'input' | 'gt' | 'method', parameter: string, source?: object }

const gtSlices = reactive({ CBV: null, CBF: null })
const methodSlices = reactive({ CBV: {}, CBF: {} })
const rowCustom = reactive({ CBV: false, CBF: false })
const rowDisplay = reactive({
  CBV: { map: 'jet', lower: 0, upper: 1, zeroBlack: true },
  CBF: { map: 'jet', lower: 0, upper: 1, zeroBlack: true },
})

const precision = (value) => Number.isFinite(Number(value)) ? Number(value).toLocaleString('en-US', { maximumFractionDigits: 3 }) : '—'

const axisIndex = computed(() => ({ sagittal: 0, coronal: 1, axial: 2 })[axis.value])
const axisKey = computed(() => ['x', 'y', 'z'][axisIndex.value])
const slice = computed({ get: () => cursor[axisKey.value], set: value => { cursor[axisKey.value] = Number(value) } })
const maximum = computed(() => info.value ? info.value.shape[axisIndex.value] - 1 : 0)
const busy = computed(() => Boolean(action.value))
const savedSources = computed(() => task.value?.sources ?? [])
const availableCases = computed(() => cases.value.filter(entry => savedSources.value.some(id => hasMatch(entry.key, id, task.value.matches))))
const filteredCases = computed(() => availableCases.value.filter(entry => entry.case_id.toLowerCase().includes(query.value.trim().toLowerCase())))
const selectedCase = computed(() => cases.value.find(entry => entry.key === selected.value))
const displayedInputs = computed(() => inputs.value.filter(name => info.value?.modalities.some(item => item.name === name)))
const inputOptions = computed(() => info.value?.modalities ?? fallbackModalities.value)

const orderedSettingsSources = computed(() => {
  const byId = new Map(sources.value.map(s => [s.id, s]))
  const list = []
  const seen = new Set()
  for (const id of enabled.value) {
    const item = byId.get(id)
    if (item) { list.push(item); seen.add(id) }
  }
  for (const item of sources.value) {
    if (!seen.has(item.id)) list.push(item)
  }
  return list
})

const displayedSources = computed(() => {
  const byId = new Map(sources.value.map(s => [s.id, s]))
  const list = []
  const seen = new Set()
  for (const id of enabled.value) {
    const item = byId.get(id)
    if (item) { list.push(item); seen.add(id) }
  }
  for (const id of savedSources.value) {
    if (seen.has(id)) continue
    const item = byId.get(id)
    if (item) { list.push(item); seen.add(id) }
  }
  return list
})

const parameterRows = computed(() => ['CBV', 'CBF'].map(parameter => ({
  parameter,
  columns: displayedSources.value.map(source => ({ source, state: columnState(source, parameter) })),
})))

const referencePath = computed(() => {
  const entry = datasets.value.find(item => item.id === dataset.value)
  return entry?.root || entry?.path
})

const matchesChanged = computed(() => JSON.stringify(matches.value) !== JSON.stringify(task.value?.matches ?? {}))
const enabledChanged = computed(() => enabled.value.length !== savedSources.value.length || enabled.value.some((id, idx) => savedSources.value[idx] !== id))
const dirty = computed(() => Boolean(task.value) && (matchesChanged.value || enabledChanged.value ||
  JSON.stringify(inputs.value) !== JSON.stringify(task.value.inputs ?? defaultInputs) || Object.keys(sourceEdits.value).length > 0))
const pendingComparison = computed(() => enabledChanged.value || sources.value.some(source => matchFor(selected.value, source.id) !== savedMatch(selected.value, source.id)))
const enabledCount = computed(() => enabled.value.length)

const useRowUnifiedColorbar = computed(() => scaleMode.value === 'unified' && colorbarMode.value === 'unified')

const paneProps = computed(() => ({
  dataset: dataset.value,
  caseKey: selected.value,
  info: info.value,
  axis: axis.value,
  index: slice.value,
  cursor,
  crosshair: crosshair.value,
  zoom: zoom.value,
  pan,
  channel: 0,
  maskOverlay: maskOverlay.value,
  pixelated: pixelated.value,
  sliceRevision: sliceRevision.value,
}))
const paneEvents = {
  step,
  zoom: value => { zoom.value = value },
  pan: value => Object.assign(pan, value),
  cursor: value => Object.assign(cursor, value),
}

let loadVersion = 0
let retry = initialize
let toastTimer
let highlightTimer
let initialized = false
let openSetup = false
let scansStale = false
const tracks = new Map()
const sliceRevision = ref(0)

async function api(path, body, method = body === undefined ? 'GET' : 'POST') {
  const response = await fetch(path, body === undefined ? { method } : { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  if (response.status === 401) {
    window.dispatchEvent(new Event('viewer-auth-expired'))
    throw new Error('登录状态已失效，请重新登录')
  }
  if (!response.ok) {
    const result = await response.json().catch(() => ({}))
    throw new Error(typeof result.detail === 'string' ? result.detail : `请求失败（${response.status}）`)
  }
  return response.json()
}

async function run(operation, name, scope = '') {
  if (busy.value) return
  retry = () => run(operation, name, scope)
  error.value = ''
  formError.value = ''
  formScope.value = scope
  action.value = name
  try {
    await operation()
  } catch (failure) {
    if ((scope === 'method' && newMethod.value) || (scope === 'dataset' && newDataset.value) ||
        (scope === 'switch' && nextDataset.value)) formError.value = failure.message
    else error.value = failure.message
  } finally {
    action.value = ''
  }
}

function notify(message) {
  toast.value = message
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { toast.value = '' }, 2500)
}

function recomputeRowDefault(parameter) {
  const gt = gtSlices[parameter]
  if (compareMode.value === 'raw') {
    if (gt) {
      rowDisplay[parameter] = {
        map: defaultMapForModality(parameter),
        lower: gt.windowMin,
        upper: gt.windowMax,
        zeroBlack: true,
      }
    }
    return
  }

  const samples = []
  const predMap = methodSlices[parameter]
  if (gt?.values) {
    for (const pred of Object.values(predMap)) {
      if (!pred?.values || pred.values.length !== gt.values.length) continue
      for (let i = 0; i < pred.values.length; i += 2) {
        const p = pred.values[i]
        const g = gt.values[i]
        if (!Number.isFinite(p) || !Number.isFinite(g) || (p === 0 && g === 0)) continue
        samples.push(Math.abs(p - g))
      }
    }
  }
  let bound = 1
  if (samples.length) {
    samples.sort((a, b) => a - b)
    bound = samples[Math.min(samples.length - 1, Math.floor(samples.length * 0.99))]
  } else if (gt) {
    bound = Math.max(0.1, (gt.windowMax - gt.windowMin) * 0.35)
  }
  if (!Number.isFinite(bound) || bound <= 0) bound = 1

  if (compareMode.value === 'diff') {
    rowDisplay[parameter] = { map: 'diverging', lower: -bound, upper: bound, zeroBlack: true }
  } else {
    rowDisplay[parameter] = { map: 'inferno', lower: 0, upper: bound, zeroBlack: true }
  }
}

function onGtSlice(parameter, data) {
  gtSlices[parameter] = data
  if (!rowCustom[parameter]) recomputeRowDefault(parameter)
}

function onMethodSlice(parameter, sourceId, data) {
  if (data) methodSlices[parameter][sourceId] = data
  else delete methodSlices[parameter][sourceId]
  if (!rowCustom[parameter] && compareMode.value !== 'raw') recomputeRowDefault(parameter)
}

function updateRowDisplay(parameter, next) {
  rowCustom[parameter] = true
  rowDisplay[parameter] = { ...rowDisplay[parameter], ...next }
}

function resetRowDisplay(parameter) {
  rowCustom[parameter] = false
  recomputeRowDefault(parameter)
}

function reset() { zoom.value = 1; Object.assign(pan, { x: 0, y: 0 }) }
function step(amount) { slice.value = Math.max(0, Math.min(maximum.value, slice.value + amount)) }

function stepCase(delta) {
  if (!filteredCases.value.length) return
  const idx = filteredCases.value.findIndex(entry => entry.key === selected.value)
  const nextIdx = idx < 0 ? 0 : Math.max(0, Math.min(filteredCases.value.length - 1, idx + delta))
  loadCase(filteredCases.value[nextIdx].key)
}

function onKey(event) {
  if (!props.active) return
  if (event.key === 'Escape' && maximizedTarget.value) {
    event.preventDefault()
    maximizedTarget.value = null
    return
  }
  const inControl = event.target.closest?.('input, select, textarea, [contenteditable], [role="dialog"], .inference-settings')
  const onButton = Boolean(event.target.closest?.('button'))
  if (!inControl && !onButton && event.code === 'Space' && info.value) {
    event.preventDefault()
    if (!event.repeat) blinkGt.value = true
    return
  }
  if (!inControl) {
    if (event.key === '[') { event.preventDefault(); stepCase(-1); return }
    if (event.key === ']') { event.preventDefault(); stepCase(1); return }
  }
  if (info.value) handleWorkspaceKey(event, step, factor => { zoom.value = Math.max(0.25, Math.min(8, zoom.value * factor)) }, reset)
}

function onKeyUp(event) {
  if (event.code === 'Space') blinkGt.value = false
}

function onWindowBlur() {
  blinkGt.value = false
}

function savedMatch(caseKey, id) { return task.value?.matches[caseKey]?.[id] || '' }
function matchFor(caseKey, id) { return matches.value[caseKey]?.[id] || '' }
function hasMatch(caseKey, id, mapping) {
  const match = mapping[caseKey]?.[id]
  return Boolean(match && scans.value[id]?.some(entry => entry.key === match))
}
function matchCount(caseKey) {
  return savedSources.value.filter(id => hasMatch(caseKey, id, task.value.matches)).length
}
function missingMethods(caseKey) {
  return sources.value.filter(source => savedSources.value.includes(source.id) && !hasMatch(caseKey, source.id, task.value.matches)).map(source => source.name).join('、')
}
function changeMatch(caseKey, id, value) {
  if (!caseKey) return
  const mapping = matches.value[caseKey] ??= {}
  if (value || savedMatch(caseKey, id)) mapping[id] = value
  else delete mapping[id]
  if (!Object.keys(mapping).length) delete matches.value[caseKey]
}
function suggestMatches(id) {
  for (const entry of cases.value) {
    if (id in (matches.value[entry.key] ?? {})) continue
    const candidates = (scans.value[id] ?? []).filter(result => result.case_id === entry.case_id)
    if (candidates.length === 1) changeMatch(entry.key, id, candidates[0].key)
  }
}
function editSource(source, field, value) {
  const edit = sourceEdits.value[source.id] ??= {}
  if (value === source[field]) delete edit[field]
  else edit[field] = value
  if (!Object.keys(edit).length) delete sourceEdits.value[source.id]
}
function enable(id, value) {
  if (value) {
    enabled.value = [...enabled.value, id]
    suggestMatches(id)
  } else enabled.value = enabled.value.filter(source => source !== id)
}
function moveSource(id, delta) {
  const idx = enabled.value.indexOf(id)
  const target = idx + delta
  if (idx < 0 || target < 0 || target >= enabled.value.length) return
  const copy = [...enabled.value]
  ;[copy[idx], copy[target]] = [copy[target], copy[idx]]
  enabled.value = copy
}
function restoreDraft() {
  inputs.value = [...(task.value?.inputs ?? defaultInputs)]
  enabled.value = [...savedSources.value]
  matches.value = JSON.parse(JSON.stringify(task.value?.matches ?? {}))
  sourceEdits.value = {}
}
function columnState(source, parameter) {
  const id = source.id
  const saved = savedSources.value.includes(id)
  const draft = enabled.value.includes(id)
  const previous = savedMatch(selected.value, id)
  const current = matchFor(selected.value, id)
  if (saved && draft && current !== previous) {
    const target = scans.value[id]?.find(entry => entry.key === current)
    return {
      status: '待保存', pending: true,
      message: current ? '病例对应未保存' : '已设为无对应（未保存）',
      detail: target ? `目标：${target.case_id}` : '',
    }
  }
  if (!saved) return { status: '待保存', pending: true, message: '启用状态未保存', detail: '保存配置后校验空间网格并加载' }
  const volume = scans.value[id]?.find(entry => entry.key === previous)
  return {
    status: draft ? '' : '待停用', disabled: !draft,
    showImage: Boolean(volume?.files.includes(`syn_${parameter}.nii.gz`)),
    message: '无对应病例数据', detail: selectedCase.value?.case_id,
  }
}

async function loadCase(key = selected.value) {
  if (key === selected.value && info.value) return
  const version = ++loadVersion
  selected.value = key
  info.value = null
  maximizedTarget.value = null
  gtSlices.CBV = null
  gtSlices.CBF = null
  methodSlices.CBV = {}
  methodSlices.CBF = {}
  rowCustom.CBV = false
  rowCustom.CBF = false
  if (!key) { loadingCase.value = false; return }
  error.value = ''
  loadingCase.value = true
  try {
    const result = await api(`/api/datasets/${dataset.value}/cases/${key}`)
    if (version !== loadVersion) return
    info.value = result
    fallbackModalities.value = result.modalities
    Object.assign(cursor, { x: Math.floor(result.shape[0] / 2), y: Math.floor(result.shape[1] / 2), z: Math.floor(result.shape[2] / 2) })
    const availableNames = result.modalities.map(m => m.name)
    if (maskOverlay.value.modality && !availableNames.includes(maskOverlay.value.modality)) {
      maskOverlay.value = { ...maskOverlay.value, modality: '' }
    }
    reset()
  } catch (failure) {
    if (version !== loadVersion) return
    error.value = failure.message
    retry = () => loadCase(key)
  } finally {
    if (version === loadVersion) loadingCase.value = false
  }
}

async function refreshSources(force = false) {
  const qs = force ? '?refresh=1' : ''
  scans.value = Object.fromEntries(await Promise.all(sources.value.map(async source =>
    [source.id, await api(`/api/inference-sources/${source.id}/cases${qs}`)])))
  scansStale = false
}

async function syncSelection() {
  if (!availableCases.value.some(entry => entry.key === selected.value)) {
    await loadCase(availableCases.value[0]?.key ?? '')
  }
}

async function loadDataset(value) {
  ++loadVersion
  loadingCase.value = false
  dataset.value = value
  selected.value = ''
  info.value = null
  query.value = ''
  fallbackModalities.value = []
  task.value = null
  maximizedTarget.value = null
  const [entries, tasks] = await Promise.all([api(`/api/datasets/${value}/cases`), api('/api/tasks')])
  cases.value = entries
  task.value = tasks.find(item => item.dataset === value && item.name === taskName) ?? null
  restoreDraft()
  if (!task.value && auth.isAdmin) {
    enabled.value = sources.value.slice(0, 3).map(item => item.id)
    for (const id of enabled.value) suggestMatches(id)
    await persistTask()
  }
  await syncSelection()
  if (!selected.value && cases.value.length) {
    fallbackModalities.value = (await api(`/api/datasets/${value}/cases/${cases.value[0].key}`)).modalities
  }
}

async function persistTask() {
  const body = { name: taskName, dataset: dataset.value, sources: enabled.value, matches: matches.value, inputs: inputs.value }
  task.value = await api(task.value ? `/api/tasks/${task.value.id}` : '/api/tasks', body, task.value ? 'PUT' : 'POST')
}

async function saveConfiguration(refresh = false, close = true) {
  for (const source of sources.value) {
    const edit = sourceEdits.value[source.id]
    if (!edit) continue
    const { name, root } = { ...source, ...edit }
    const saved = await api(`/api/inference-sources/${source.id}`, { name, root }, 'PUT')
    scansStale ||= saved.root !== source.root
    Object.assign(source, saved)
    delete sourceEdits.value[source.id]
  }
  await persistTask()
  restoreDraft()
  if (refresh || scansStale) {
    await refreshSources(true)
    clearSliceCache()
    sliceRevision.value++
  }
  await syncSelection()
  if (close) emit('update:settings', false)
  notify(refresh ? '已保存配置并刷新数据' : '配置已保存')
}

function save(refresh = false) { return run(() => saveConfiguration(refresh, !refresh), refresh ? 'refresh' : 'save') }

function requestDataset(value) {
  if (busy.value || value === dataset.value) return
  if (dirty.value) nextDataset.value = value
  else run(() => loadDataset(value), 'dataset')
}

function changeDataset(event) {
  const value = event.target.value
  event.target.value = dataset.value
  requestDataset(value)
}

function confirmDataset(saveFirst) {
  const value = nextDataset.value
  return run(async () => {
    if (saveFirst) await saveConfiguration(false, false)
    nextDataset.value = ''
    retry = () => run(() => loadDataset(value), 'dataset')
    await loadDataset(value)
  }, 'dataset', 'switch')
}

async function toggleForm(form, field) {
  const opening = !form.value
  form.value = opening
  formError.value = ''
  if (opening) {
    await nextTick()
    field.value?.focus()
    field.value?.scrollIntoView({ block: 'nearest' })
  }
}
function toggleDatasetForm() { return toggleForm(newDataset, referenceInput) }
function toggleMethodForm() { return toggleForm(newMethod, methodInput) }

async function addReferenceDataset() {
  const result = await api('/api/datasets', { name: referenceName.value.trim(), root: referenceRoot.value.trim() })
  datasets.value = [...datasets.value, result]
  referenceName.value = ''
  referenceRoot.value = ''
  newDataset.value = false
  notify(`已添加数据集「${result.name}」`)
  if (dirty.value) nextDataset.value = result.id
  else {
    retry = () => run(() => loadDataset(result.id), 'dataset')
    await loadDataset(result.id)
  }
}

async function loadSourceCases(id) {
  scans.value[id] = await api(`/api/inference-sources/${id}/cases`)
}

async function addSource() {
  const source = await api('/api/inference-sources', { name: newName.value.trim(), root: newRoot.value.trim() })
  sources.value = [...sources.value, source]
  newName.value = ''
  newRoot.value = ''
  newMethod.value = false
  notify(`已添加方法「${source.name}」`)
  highlightedSource.value = source.id
  clearTimeout(highlightTimer)
  highlightTimer = setTimeout(() => { highlightedSource.value = '' }, 1500)
  retry = () => run(() => loadSourceCases(source.id), 'scan-method')
  await loadSourceCases(source.id)
}

async function removeSource(source) {
  await api(`/api/inference-sources/${source.id}`, undefined, 'DELETE')
  sources.value = sources.value.filter(item => item.id !== source.id)
  enabled.value = enabled.value.filter(id => id !== source.id)
  delete scans.value[source.id]
  delete sourceEdits.value[source.id]
  for (const mapping of Object.values(matches.value)) delete mapping[source.id]
  if (task.value) {
    task.value.sources = task.value.sources.filter(id => id !== source.id)
    for (const mapping of Object.values(task.value.matches)) delete mapping[source.id]
  }
  await syncSelection()
  notify(`已删除方法「${source.name}」`)
}

function choosePath(value) {
  if (picker.value === 'dataset') referenceRoot.value = value
  else if (picker.value === 'new') newRoot.value = value
  else editSource(sources.value.find(item => item.id === picker.value), 'root', value)
  picker.value = ''
}

function syncScroll(modality, event) {
  const other = tracks.get(modality === 'CBV' ? 'CBF' : 'CBV')
  if (other && other.scrollLeft !== event.target.scrollLeft) other.scrollLeft = event.target.scrollLeft
}

async function initialize() {
  ;[datasets.value, sources.value] = await Promise.all([api('/api/datasets'), api('/api/inference-sources')])
  await refreshSources()
  const avail = datasets.value.filter(d => d.available !== false)
  const initial = avail.find(d => d.id === 'curated') ?? avail[0] ?? datasets.value[0]
  if (initial) await loadDataset(initial.id)
  initialized = true
  openSetup = !dataset.value || !sources.value.length
  if (props.active && openSetup) {
    openSetup = false
    emit('update:settings', true)
  }
}

watch(compareMode, () => {
  rowCustom.CBV = false
  rowCustom.CBF = false
  recomputeRowDefault('CBV')
  recomputeRowDefault('CBF')
})

watch(() => props.active, active => {
  if (!active) {
    blinkGt.value = false
    window.removeEventListener('keydown', onKey)
    window.removeEventListener('keyup', onKeyUp)
    window.removeEventListener('blur', onWindowBlur)
    return
  }
  window.addEventListener('keydown', onKey)
  window.addEventListener('keyup', onKeyUp)
  window.addEventListener('blur', onWindowBlur)
  if (!initialized) run(initialize, 'initialize')
  else if (openSetup) { openSetup = false; emit('update:settings', true) }
}, { immediate: true })

onUnmounted(() => {
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('keyup', onKeyUp)
  window.removeEventListener('blur', onWindowBlur)
  clearTimeout(toastTimer)
  clearTimeout(highlightTimer)
})
</script>

<template>
  <div class="viewer-layout inference-shell">
    <Teleport v-if="active" defer to="#workspace-tools">
      <WorkspaceTools
        :dataset="dataset"
        @update:dataset="requestDataset"
        v-model:axis="axis"
        v-model:crosshair="crosshair"
        v-model:maskOverlay="maskOverlay"
        :datasets="datasets"
        dataset-label="参考数据集"
        :case-id="selectedCase?.case_id"
        :case-category="selectedCase?.category"
        :modalities="info?.modalities ?? []"
        @reset="reset"
      />
      <div class="segments compare-mode-control" role="group" aria-label="对比模式">
        <button type="button" :aria-pressed="compareMode === 'raw'" title="显示原始参数图" @click="compareMode = 'raw'">原始</button>
        <button type="button" :aria-pressed="compareMode === 'diff'" title="残差图：Pred − GT（红正蓝负）" @click="compareMode = 'diff'">残差</button>
        <button type="button" :aria-pressed="compareMode === 'absdiff'" title="绝对误差图：|Pred − GT|" @click="compareMode = 'absdiff'">误差</button>
      </div>
      <AnchoredPopover label="色阶与色条设置" panel-class="colorbar-policy-popover">
        <template #trigger="{ id, open }">
          <button type="button" class="tool-button" :aria-controls="open ? id : undefined" :aria-expanded="open" aria-label="色阶与色条" title="色阶同步与 Colorbar 模式">
            <Palette :size="15" /><span>{{ scaleMode === 'unified' ? (colorbarMode === 'unified' ? '统一色条' : '独立色条') : '各自色阶' }}</span>
          </button>
        </template>
        <h2>色阶与 Colorbar</h2>
        <div class="policy-options">
          <div class="policy-group-title">色阶范围</div>
          <label class="font-option"><input v-model="scaleMode" type="radio" value="unified" /><span>统一色阶（同行同步 GT）</span></label>
          <label class="font-option"><input v-model="scaleMode" type="radio" value="independent" /><span>各自独立色阶 (P1–P99)</span></label>
          <template v-if="scaleMode === 'unified'">
            <div class="policy-group-title">Colorbar 样式</div>
            <label class="font-option"><input v-model="colorbarMode" type="radio" value="unified" /><span>同行统一 Colorbar（右侧共用）</span></label>
            <label class="font-option"><input v-model="colorbarMode" type="radio" value="per-pane" /><span>保留各图独立 Colorbar</span></label>
          </template>
          <div class="policy-group-title">输入结构像</div>
          <label class="zero-black-toggle" style="margin: 2px 4px;">
            <input v-model="showInputColorbar" type="checkbox" /><span>显示输入影像 Colorbar</span>
          </label>
        </div>
      </AnchoredPopover>
      <button
        type="button"
        class="tool-button blink-gt-btn"
        :aria-pressed="blinkGt"
        :disabled="!info"
        title="按住（或按住键盘 Space）临时在模型列预览 GT"
        @pointerdown="blinkGt = true"
        @pointerup="blinkGt = false"
        @pointercancel="blinkGt = false"
        @pointerleave="blinkGt = false"
      >
        <Eye :size="15" /><span>对比 GT</span>
      </button>
    </Teleport>
    <Teleport v-if="active" defer to="#comparison-tools">
      <button type="button" class="tool-button configuration-button" :aria-expanded="settings" aria-controls="inference-settings" aria-label="对比配置" :title="dirty ? '对比配置（有未保存更改）' : '对比配置'" @click="emit('update:settings', !settings)">
        <SlidersHorizontal :size="16" /><span>对比配置</span><small class="mono">{{ enabledCount }}</small><i v-if="dirty" class="dirty-dot"></i>
      </button>
    </Teleport>
    <button v-if="sidebar" class="sidebar-backdrop" type="button" aria-label="收起病例栏" tabindex="-1" @click="emit('close-sidebar')"></button>
    <Transition name="sidebar-slide">
      <CaseSidebar v-if="sidebar" v-model:query="query" :entries="filteredCases" :selected="selected" :busy="busy" @select="loadCase">
        <template #stats>
          <span>{{ query.trim() ? `可对比 ${filteredCases.length} / ${availableCases.length} 例` : `共 ${availableCases.length} 例` }}</span>
          <span class="case-key"><i class="match-dot complete"></i>完整 <i class="match-dot partial"></i>部分缺失</span>
        </template>
        <template #entry="{ entry }">
          <span class="status-tag mono" :class="matchCount(entry.key) === savedSources.length ? 'status-complete' : 'status-partial'" :title="missingMethods(entry.key) || '所有已保存方法均已匹配'">{{ matchCount(entry.key) }}/{{ savedSources.length }}</span>
        </template>
        <template #empty><span>暂无可对比病例</span><small>请启用至少一个含匹配病例的方法</small><button type="button" @click="emit('update:settings', true)">打开对比配置</button></template>
      </CaseSidebar>
    </Transition>
    <main class="workspace inference-main">
      <div v-if="error" class="notice" role="alert"><AlertCircle :size="16" /><span>{{ error }}</span><button type="button" :disabled="busy" @click="retry()">重试</button></div>
      <div v-if="pendingComparison" class="pending-banner" role="status">
        <AlertTriangle :size="14" /><span class="pending-full">有未保存的方法启用、排序或病例对应更改，保存后将校验空间网格并加载切片</span><span class="pending-short">配置变更未保存</span>
        <button type="button" :disabled="busy" @click="restoreDraft">还原</button><button type="button" class="primary-button" :disabled="busy" @click="save()">保存配置</button>
      </div>
      <div v-if="info && task && maximizedTarget" class="maximized-stage">
        <ImagePane
          v-if="maximizedTarget.kind === 'input'"
          v-bind="paneProps"
          v-on="paneEvents"
          :modality="maximizedTarget.parameter"
          :label="maximizedTarget.parameter"
          :show-colorbar="showInputColorbar"
          maximized
          @toggle-maximize="maximizedTarget = null"
        />
        <ImagePane
          v-else-if="maximizedTarget.kind === 'gt'"
          v-bind="paneProps"
          v-on="paneEvents"
          :modality="maximizedTarget.parameter"
          :label="maximizedTarget.parameter"
          ground-truth
          :synced-display="scaleMode === 'unified' && compareMode === 'raw' ? rowDisplay[maximizedTarget.parameter] : null"
          :show-colorbar="true"
          maximized
          @update:synced-display="updateRowDisplay(maximizedTarget.parameter, $event)"
          @toggle-maximize="maximizedTarget = null"
        />
        <ImagePane
          v-else-if="maximizedTarget.kind === 'method'"
          v-bind="paneProps"
          v-on="paneEvents"
          :modality="maximizedTarget.parameter"
          :task="task.id"
          :source="maximizedTarget.source.id"
          :label="maximizedTarget.source.name"
          :synced-display="scaleMode === 'unified' ? rowDisplay[maximizedTarget.parameter] : null"
          :reference-slice="gtSlices[maximizedTarget.parameter]"
          :compare-mode="compareMode"
          :blink-gt="blinkGt"
          :show-colorbar="true"
          maximized
          @update:synced-display="updateRowDisplay(maximizedTarget.parameter, $event)"
          @toggle-maximize="maximizedTarget = null"
        />
      </div>
      <div v-else-if="info && task" class="inference-rows">
        <section v-if="displayedInputs.length" class="inference-row input-row" :class="{ 'many-inputs': displayedInputs.length > 5 }">
          <h2 class="row-heading">输入影像</h2>
          <div class="row-images" :style="{ '--columns': displayedInputs.length }">
            <ImagePane
              v-for="name in displayedInputs"
              :key="name"
              v-bind="paneProps"
              v-on="paneEvents"
              :modality="name"
              :label="name"
              :show-colorbar="showInputColorbar"
              @toggle-maximize="maximizedTarget = { kind: 'input', parameter: name }"
            />
          </div>
        </section>
        <section v-for="{ parameter, columns } in parameterRows" :key="parameter" class="inference-row parameter-row" :class="[parameter.toLowerCase(), { 'many-methods': columns.length >= 4 }]">
          <h2 class="row-heading">{{ parameter }}</h2>
          <div :ref="element => tracks.set(parameter, element)" class="row-images parameter-track" :style="{ '--columns': displayedSources.length + 1 }" @scroll.passive="syncScroll(parameter, $event)">
            <ImagePane
              v-if="info.modalities.some(item => item.name === parameter)"
              :key="`${dataset}-${selected}-${parameter}-gt`"
              class="gt-column"
              v-bind="paneProps"
              v-on="paneEvents"
              :modality="parameter"
              :label="parameter"
              ground-truth
              :synced-display="scaleMode === 'unified' && compareMode === 'raw' ? rowDisplay[parameter] : null"
              :show-colorbar="compareMode !== 'raw' || scaleMode === 'independent' || colorbarMode === 'per-pane'"
              @slice-data="onGtSlice(parameter, $event)"
              @update:synced-display="updateRowDisplay(parameter, $event)"
              @toggle-maximize="maximizedTarget = { kind: 'gt', parameter }"
            />
            <ComparisonPlaceholder v-else class="gt-column" :label="parameter" ground-truth message="参考影像缺失" :detail="selectedCase?.case_id" />
            <template v-for="{ source, state } in columns" :key="source.id">
              <ImagePane
                v-if="state.showImage"
                :key="`${task.id}-${selected}-${source.id}-${savedMatch(selected, source.id)}-${sliceRevision}`"
                class="method-column"
                v-bind="paneProps"
                v-on="paneEvents"
                :modality="parameter"
                :task="task.id"
                :source="source.id"
                :label="source.name"
                :status="state.status"
                :disabled-display="state.disabled"
                :synced-display="scaleMode === 'unified' ? rowDisplay[parameter] : null"
                :show-colorbar="scaleMode === 'independent' || colorbarMode === 'per-pane'"
                :reference-slice="gtSlices[parameter]"
                :compare-mode="compareMode"
                :blink-gt="blinkGt"
                @slice-data="onMethodSlice(parameter, source.id, $event)"
                @update:synced-display="updateRowDisplay(parameter, $event)"
                @toggle-maximize="maximizedTarget = { kind: 'method', parameter, source }"
              />
              <ComparisonPlaceholder v-else class="method-column" v-bind="state" :label="source.name" :busy="busy" @save="save()" />
            </template>
          </div>
          <AnchoredPopover v-if="useRowUnifiedColorbar" :label="`${parameter} 统一色阶设置`" panel-class="display-settings">
            <template #trigger="{ id, open }">
              <button type="button" class="row-colorbar" :aria-controls="open ? id : undefined" :aria-expanded="open" :title="`点击调整 ${parameter} 行统一色阶与 Colorbar`">
                <span class="mono">{{ precision(rowDisplay[parameter].upper) }}</span>
                <div class="row-colorbar-bar" :style="buildColorbarGradient(rowDisplay[parameter].map, rowDisplay[parameter].zeroBlack)"></div>
                <span class="mono">{{ precision(rowDisplay[parameter].lower) }}</span>
              </button>
            </template>
            <div class="display-heading">
              <h2>{{ parameter }} 统一色阶{{ compareMode === 'diff' ? ' (残差)' : compareMode === 'absdiff' ? ' (误差)' : '' }}</h2>
              <button type="button" class="text-button" @click="resetRowDisplay(parameter)">恢复默认</button>
            </div>
            <fieldset class="colormap-options">
              <legend>色图</legend>
              <button v-for="option in COLORMAPS" :key="option.value" type="button" :aria-pressed="rowDisplay[parameter].map === option.value" @click="updateRowDisplay(parameter, { map: option.value, zeroBlack: option.value !== 'gray' })">
                <span :style="{ background: option.preview }"></span>{{ option.label }}
              </button>
            </fieldset>
            <label v-if="rowDisplay[parameter].map !== 'gray'" class="zero-black-toggle">
              <input type="checkbox" :checked="rowDisplay[parameter].zeroBlack" @change="updateRowDisplay(parameter, { zeroBlack: $event.target.checked })" />
              <span>零值背景置黑</span>
            </label>
            <fieldset class="bounds-fields">
              <legend>统一显示范围（体素值）</legend>
              <label>下限<input type="number" step="any" :value="rowDisplay[parameter].lower" @input="Number.isFinite(Number($event.target.value)) && Number($event.target.value) < rowDisplay[parameter].upper && updateRowDisplay(parameter, { lower: Number($event.target.value) })" /></label>
              <label>上限<input type="number" step="any" :value="rowDisplay[parameter].upper" @input="Number.isFinite(Number($event.target.value)) && Number($event.target.value) > rowDisplay[parameter].lower && updateRowDisplay(parameter, { upper: Number($event.target.value) })" /></label>
            </fieldset>
          </AnchoredPopover>
        </section>
      </div>
      <div v-else class="workspace-state">
        <span v-if="busy || loadingCase" class="loading-indicator" role="status"><LoaderCircle :size="15" class="spin" />正在加载影像…</span>
        <template v-else-if="!error">
          <FileSearch :size="24" /><span>{{ savedSources.length ? '暂无可对比病例' : '暂无已启用的对比方法' }}</span>
          <button type="button" @click="emit('update:settings', true)">打开对比配置</button>
        </template>
      </div>
      <SliceBar v-model="slice" v-model:pixelated="pixelated" :ready="Boolean(info)" :maximum="maximum" :zoom="zoom" :cursor="cursor" :spacing="info?.spacing" @step="step" @reset="reset" />
    </main>
    <button v-if="settings" class="settings-backdrop" type="button" aria-label="收起配置栏" tabindex="-1" @click="emit('update:settings', false)"></button>
    <Transition name="config-slide">
      <aside v-if="settings" id="inference-settings" class="inference-settings" aria-label="对比配置">
        <header class="settings-heading">
          <h2>对比配置</h2>
          <span v-if="!auth.isAdmin" class="status-tag">只读浏览</span>
          <span v-else-if="dirty" class="status-tag status-partial">未保存</span>
          <button v-if="dirty && auth.isAdmin" type="button" class="text-button" :disabled="busy" @click="restoreDraft">还原</button>
          <button type="button" class="icon-button settings-close" aria-label="收起配置栏" title="收起配置栏" @click="emit('update:settings', false)"><X :size="17" /></button>
        </header>
        <div class="settings-content">
          <div v-if="error" class="notice" role="alert"><AlertCircle :size="16" /><span>{{ error }}</span><button type="button" :disabled="busy" @click="retry()">重试</button></div>
          <section class="settings-card">
            <div class="settings-section-heading">
              <h3>参考数据集</h3>
              <button v-if="auth.isAdmin" type="button" class="text-button" :disabled="busy" @click="toggleDatasetForm"><Plus v-if="!newDataset" :size="14" />{{ newDataset ? '取消新建' : '新建数据集' }}</button>
            </div>
            <select :value="dataset" aria-label="配置参考数据集" :disabled="busy || !datasets.length" @change="changeDataset">
              <option v-if="!datasets.length" value="">暂无数据集</option>
              <option v-for="entry in datasets" :key="entry.id" :value="entry.id">{{ entry.name }}{{ entry.available === false ? ' (不可用)' : '' }}</option>
            </select>
            <p v-if="referencePath" class="reference-path mono" :title="referencePath">{{ referencePath }}</p>
            <form v-if="newDataset && auth.isAdmin" class="method-editor" @submit.prevent="run(addReferenceDataset, 'add-dataset', 'dataset')">
              <fieldset class="form-stack" :disabled="busy">
                <label class="field">数据集名称<input ref="referenceInput" v-model="referenceName" placeholder="例如：BraTS-Val-2026" required /></label>
                <DirectoryField v-model="referenceRoot" placeholder="包含 cases.json 的数据集目录" @browse="picker = 'dataset'" />
              </fieldset>
              <p v-if="formScope === 'dataset' && formError" class="form-error" role="alert">{{ formError }}</p>
              <div class="form-actions"><button type="button" :disabled="busy" @click="toggleDatasetForm">取消</button><button class="primary-button" :disabled="busy || !referenceName.trim() || !referenceRoot.trim()">{{ action === 'add-dataset' ? '添加中…' : formScope === 'dataset' && formError ? '重试添加' : '确认添加' }}</button></div>
            </form>
          </section>
          <section class="settings-card">
            <div class="settings-section-heading"><h3>输入影像</h3><span class="mono">已选 {{ inputOptions.filter(item => inputs.includes(item.name)).length }}/{{ inputOptions.length }}</span></div>
            <div v-if="inputOptions.length" class="input-options">
              <label v-for="item in inputOptions" :key="item.name" class="input-option" :class="{ checked: inputs.includes(item.name) }" :title="item.name">
                <input v-model="inputs" type="checkbox" :value="item.name" :disabled="busy || !auth.isAdmin" /><Check v-if="inputs.includes(item.name)" :size="13" aria-hidden="true" /><span>{{ item.name }}</span>
              </label>
            </div>
          </section>
          <section class="methods-section">
            <div class="settings-section-heading">
              <h3>对比方法</h3>
              <span class="mono">已启用 {{ enabledCount }}/{{ sources.length }}</span>
              <button v-if="auth.isAdmin" type="button" class="text-button" :disabled="busy || newMethod" @click="toggleMethodForm"><Plus :size="14" />添加方法</button>
            </div>
            <form v-if="newMethod && auth.isAdmin" class="source-config new-method" @submit.prevent="run(addSource, 'add-method', 'method')">
              <h3>新建对比方法</h3>
              <fieldset class="form-stack" :disabled="busy">
                <label class="field">方法名称<input ref="methodInput" v-model="newName" placeholder="输入方法显示名称" required /></label>
                <DirectoryField v-model="newRoot" placeholder="inference 目录路径" @browse="picker = 'new'" />
              </fieldset>
              <p v-if="formScope === 'method' && formError" class="form-error" role="alert">{{ formError }}</p>
              <div class="form-actions"><button type="button" :disabled="busy" @click="toggleMethodForm">取消</button><button class="primary-button" :disabled="busy || !newName.trim() || !newRoot.trim()"><LoaderCircle v-if="action === 'add-method'" :size="15" class="spin" />{{ action === 'add-method' ? '添加中…' : formScope === 'method' && formError ? '重试添加' : '确认添加' }}</button></div>
            </form>
            <MethodCard
              v-for="source in orderedSettingsSources"
              :key="source.id"
              :source="{ ...source, ...sourceEdits[source.id] }"
              :entries="scans[source.id]"
              :enabled="enabled.includes(source.id)"
              :case-id="selectedCase?.case_id"
              :match="matchFor(selected, source.id)"
              :busy="busy"
              :removing="action === `remove-${source.id}`"
              :highlighted="highlightedSource === source.id"
              :can-move-up="enabled.indexOf(source.id) > 0"
              :can-move-down="enabled.indexOf(source.id) >= 0 && enabled.indexOf(source.id) < enabled.length - 1"
              :read-only="!auth.isAdmin"
              @enable="enable(source.id, $event)"
              @move="moveSource(source.id, $event)"
              @match="changeMatch(selected, source.id, $event)"
              @edit="(field, value) => editSource(source, field, value)"
              @browse="picker = source.id"
              @remove="run(() => removeSource(source), `remove-${source.id}`)"
            />
          </section>
        </div>
        <footer v-if="auth.isAdmin" class="settings-actions">
          <button type="button" :disabled="busy || !task" title="先保存当前配置，再重新扫描目录与病例列表" @click="save(true)"><RefreshCw :size="16" :class="{ spin: action === 'refresh' }" />{{ action === 'refresh' ? '刷新中…' : '保存并刷新' }}</button>
          <button type="button" class="primary-button" :disabled="busy || !task" title="保存已选方法、病例对应与输入影像" @click="save()"><Save :size="16" /><i v-if="dirty" class="match-dot partial"></i>{{ action === 'save' ? '保存中…' : '保存配置' }}</button>
        </footer>
      </aside>
    </Transition>
    <FolderPicker v-if="picker && active && auth.isAdmin" @close="picker = ''" @choose="choosePath" />
    <ModalDialog v-if="nextDataset && active" label="切换参考数据集？" panel-class="switch-dialog" :busy="busy" @close="nextDataset = ''">
      <header class="dialog-heading"><h2>切换参考数据集？</h2></header>
      <p>当前数据集有未保存的配置更改，直接切换将丢失未保存的修改。</p>
      <p v-if="formScope === 'switch' && formError" class="form-error" role="alert">{{ formError }}</p>
      <footer class="dialog-actions">
        <button type="button" :disabled="busy" @click="nextDataset = ''">取消</button>
        <button type="button" class="danger-button" :disabled="busy" @click="confirmDataset(false)">放弃并切换</button>
        <button type="button" class="primary-button" :disabled="busy" @click="confirmDataset(true)">{{ busy ? '保存中…' : '保存并切换' }}</button>
      </footer>
    </ModalDialog>
    <div v-if="toast" class="toast" role="status"><Check :size="15" />{{ toast }}</div>
  </div>
</template>
