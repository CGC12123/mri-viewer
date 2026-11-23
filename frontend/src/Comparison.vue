<script setup>
import { computed, nextTick, onUnmounted, reactive, ref, watch } from 'vue'
import { AlertCircle, AlertTriangle, Check, FileSearch, LoaderCircle, Plus, RefreshCw, Save, SlidersHorizontal, X } from '@lucide/vue'
import CaseSidebar from './CaseSidebar.vue'
import ComparisonPlaceholder from './ComparisonPlaceholder.vue'
import DirectoryField from './DirectoryField.vue'
import FolderPicker from './FolderPicker.vue'
import ImagePane from './ImagePane.vue'
import MethodCard from './MethodCard.vue'
import ModalDialog from './ModalDialog.vue'
import SliceBar from './SliceBar.vue'
import WorkspaceTools from './WorkspaceTools.vue'
import { handleWorkspaceKey } from './workspaceKeys.js'

const props = defineProps({ active: Boolean, sidebar: Boolean, settings: Boolean })
const emit = defineEmits(['update:settings', 'close-sidebar'])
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
const displayedSources = computed(() => sources.value.filter(source => savedSources.value.includes(source.id) || enabled.value.includes(source.id)))
const parameterRows = computed(() => ['CBV', 'CBF'].map(parameter => ({
  parameter,
  columns: displayedSources.value.map(source => ({ source, state: columnState(source, parameter) })),
})))
const referencePath = computed(() => {
  const entry = datasets.value.find(item => item.id === dataset.value)
  return entry?.root || entry?.path
})
const matchesChanged = computed(() => JSON.stringify(matches.value) !== JSON.stringify(task.value?.matches ?? {}))
const enabledChanged = computed(() => enabled.value.length !== savedSources.value.length || enabled.value.some(id => !savedSources.value.includes(id)))
const dirty = computed(() => Boolean(task.value) && (matchesChanged.value || enabledChanged.value ||
  JSON.stringify(inputs.value) !== JSON.stringify(task.value.inputs ?? defaultInputs) || Object.keys(sourceEdits.value).length > 0))
const pendingComparison = computed(() => enabledChanged.value || sources.value.some(source => matchFor(selected.value, source.id) !== savedMatch(selected.value, source.id)))
const enabledCount = computed(() => enabled.value.length)
const paneProps = computed(() => ({
  dataset: dataset.value, caseKey: selected.value, info: info.value, axis: axis.value, index: slice.value,
  cursor, crosshair: crosshair.value, zoom: zoom.value, pan, channel: 0,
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
  if (!response.ok) {
    const result = await response.json()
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

function reset() { zoom.value = 1; Object.assign(pan, { x: 0, y: 0 }) }
function step(amount) { slice.value = Math.max(0, Math.min(maximum.value, slice.value + amount)) }
function onKey(event) {
  if (props.active && info.value) handleWorkspaceKey(event, step, factor => { zoom.value = Math.max(0.25, Math.min(8, zoom.value * factor)) }, reset)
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
  if (!key) { loadingCase.value = false; return }
  error.value = ''
  loadingCase.value = true
  try {
    const result = await api(`/api/datasets/${dataset.value}/cases/${key}`)
    if (version !== loadVersion) return
    info.value = result
    fallbackModalities.value = result.modalities
    Object.assign(cursor, { x: Math.floor(result.shape[0] / 2), y: Math.floor(result.shape[1] / 2), z: Math.floor(result.shape[2] / 2) })
    reset()
  } catch (failure) {
    if (version !== loadVersion) return
    error.value = failure.message
    retry = () => loadCase(key)
  } finally {
    if (version === loadVersion) loadingCase.value = false
  }
}

async function refreshSources() {
  scans.value = Object.fromEntries(await Promise.all(sources.value.map(async source =>
    [source.id, await api(`/api/inference-sources/${source.id}/cases`)])))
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
  const [entries, tasks] = await Promise.all([api(`/api/datasets/${value}/cases`), api('/api/tasks')])
  cases.value = entries
  task.value = tasks.find(item => item.dataset === value && item.name === taskName) ?? null
  restoreDraft()
  if (!task.value) {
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
    await refreshSources()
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
  if (datasets.value.length) await loadDataset(datasets.value[0].id)
  initialized = true
  openSetup = !dataset.value || !sources.value.length
  if (props.active && openSetup) {
    openSetup = false
    emit('update:settings', true)
  }
}

watch(() => props.active, active => {
  if (!active) { window.removeEventListener('keydown', onKey); return }
  window.addEventListener('keydown', onKey)
  if (!initialized) run(initialize, 'initialize')
  else if (openSetup) { openSetup = false; emit('update:settings', true) }
}, { immediate: true })
onUnmounted(() => {
  window.removeEventListener('keydown', onKey)
  clearTimeout(toastTimer)
  clearTimeout(highlightTimer)
})
</script>

<template>
  <div class="viewer-layout inference-shell">
    <Teleport v-if="active" defer to="#workspace-tools">
      <WorkspaceTools :dataset="dataset" @update:dataset="requestDataset" v-model:axis="axis" v-model:crosshair="crosshair" :datasets="datasets" dataset-label="参考数据集" @reset="reset" />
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
        <AlertTriangle :size="14" /><span class="pending-full">有未保存的方法启用或病例对应更改，保存后将校验空间网格并加载切片</span><span class="pending-short">启用或病例对应未保存</span>
        <button type="button" :disabled="busy" @click="restoreDraft">还原</button><button type="button" class="primary-button" :disabled="busy" @click="save()">保存配置</button>
      </div>
      <div v-if="info && task" class="inference-rows">
        <section v-if="displayedInputs.length" class="inference-row input-row" :class="{ 'many-inputs': displayedInputs.length > 5 }">
          <h2 class="row-heading">输入影像</h2>
          <div class="row-images" :style="{ '--columns': displayedInputs.length }">
            <ImagePane v-for="name in displayedInputs" :key="name" v-bind="paneProps" v-on="paneEvents" :modality="name" :label="name" />
          </div>
        </section>
        <section v-for="{ parameter, columns } in parameterRows" :key="parameter" class="inference-row parameter-row" :class="[parameter.toLowerCase(), { 'many-methods': columns.length >= 4 }]">
          <h2 class="row-heading">{{ parameter }}</h2>
          <div :ref="element => tracks.set(parameter, element)" class="row-images parameter-track" :style="{ '--columns': displayedSources.length + 1 }" @scroll.passive="syncScroll(parameter, $event)">
            <ImagePane v-if="info.modalities.some(item => item.name === parameter)" :key="`${dataset}-${selected}-${parameter}-gt`" class="gt-column" v-bind="paneProps" v-on="paneEvents" :modality="parameter" :label="parameter" ground-truth />
            <ComparisonPlaceholder v-else class="gt-column" :label="parameter" ground-truth message="参考影像缺失" :detail="selectedCase?.case_id" />
            <template v-for="{ source, state } in columns" :key="source.id">
              <ImagePane v-if="state.showImage" :key="`${task.id}-${selected}-${source.id}-${savedMatch(selected, source.id)}-${sliceRevision}`" class="method-column" v-bind="paneProps" v-on="paneEvents"
                :modality="parameter" :task="task.id" :source="source.id" :label="source.name" :status="state.status" :disabled-display="state.disabled" />
              <ComparisonPlaceholder v-else class="method-column" v-bind="state" :label="source.name" :busy="busy" @save="save()" />
            </template>
          </div>
        </section>
      </div>
      <div v-else class="workspace-state">
        <span v-if="busy || loadingCase" class="loading-indicator" role="status"><LoaderCircle :size="15" class="spin" />正在加载影像…</span>
        <template v-else-if="!error">
          <FileSearch :size="24" /><span>{{ savedSources.length ? '暂无可对比病例' : '暂无已启用的对比方法' }}</span>
          <button type="button" @click="emit('update:settings', true)">打开对比配置</button>
        </template>
      </div>
      <SliceBar v-model="slice" :ready="Boolean(info)" :maximum="maximum" :zoom="zoom" @step="step" @reset="reset" />
    </main>
    <button v-if="settings" class="settings-backdrop" type="button" aria-label="收起配置栏" tabindex="-1" @click="emit('update:settings', false)"></button>
    <Transition name="config-slide">
      <aside v-if="settings" id="inference-settings" class="inference-settings" aria-label="对比配置">
        <header class="settings-heading">
          <h2>对比配置</h2>
          <span v-if="dirty" class="status-tag status-partial">未保存</span>
          <button v-if="dirty" type="button" class="text-button" :disabled="busy" @click="restoreDraft">还原</button>
          <button type="button" class="icon-button settings-close" aria-label="收起配置栏" title="收起配置栏" @click="emit('update:settings', false)"><X :size="17" /></button>
        </header>
        <div class="settings-content">
          <div v-if="error" class="notice" role="alert"><AlertCircle :size="16" /><span>{{ error }}</span><button type="button" :disabled="busy" @click="retry()">重试</button></div>
          <section class="settings-card">
            <div class="settings-section-heading"><h3>参考数据集</h3><button type="button" class="text-button" :disabled="busy" @click="toggleDatasetForm"><Plus v-if="!newDataset" :size="14" />{{ newDataset ? '取消新建' : '新建数据集' }}</button></div>
            <select :value="dataset" aria-label="配置参考数据集" :disabled="busy || !datasets.length" @change="changeDataset">
              <option v-if="!datasets.length" value="">暂无数据集</option>
              <option v-for="entry in datasets" :key="entry.id" :value="entry.id">{{ entry.name }}</option>
            </select>
            <p v-if="referencePath" class="reference-path mono" :title="referencePath">{{ referencePath }}</p>
            <form v-if="newDataset" class="method-editor" @submit.prevent="run(addReferenceDataset, 'add-dataset', 'dataset')">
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
                <input v-model="inputs" type="checkbox" :value="item.name" :disabled="busy" /><Check v-if="inputs.includes(item.name)" :size="13" aria-hidden="true" /><span>{{ item.name }}</span>
              </label>
            </div>
          </section>
          <section class="methods-section">
            <div class="settings-section-heading"><h3>对比方法</h3><span class="mono">已启用 {{ enabledCount }}/{{ sources.length }}</span><button type="button" class="text-button" :disabled="busy || newMethod" @click="toggleMethodForm"><Plus :size="14" />添加方法</button></div>
            <form v-if="newMethod" class="source-config new-method" @submit.prevent="run(addSource, 'add-method', 'method')">
              <h3>新建对比方法</h3>
              <fieldset class="form-stack" :disabled="busy">
                <label class="field">方法名称<input ref="methodInput" v-model="newName" placeholder="输入方法显示名称" required /></label>
                <DirectoryField v-model="newRoot" placeholder="inference 目录路径" @browse="picker = 'new'" />
              </fieldset>
              <p v-if="formScope === 'method' && formError" class="form-error" role="alert">{{ formError }}</p>
              <div class="form-actions"><button type="button" :disabled="busy" @click="toggleMethodForm">取消</button><button class="primary-button" :disabled="busy || !newName.trim() || !newRoot.trim()"><LoaderCircle v-if="action === 'add-method'" :size="15" class="spin" />{{ action === 'add-method' ? '添加中…' : formScope === 'method' && formError ? '重试添加' : '确认添加' }}</button></div>
            </form>
            <MethodCard v-for="source in sources" :key="source.id" :source="{ ...source, ...sourceEdits[source.id] }" :entries="scans[source.id]" :enabled="enabled.includes(source.id)"
              :case-id="selectedCase?.case_id" :match="matchFor(selected, source.id)" :busy="busy" :removing="action === `remove-${source.id}`" :highlighted="highlightedSource === source.id"
              @enable="enable(source.id, $event)" @match="changeMatch(selected, source.id, $event)" @edit="(field, value) => editSource(source, field, value)" @browse="picker = source.id" @remove="run(() => removeSource(source), `remove-${source.id}`)" />
          </section>
        </div>
        <footer class="settings-actions">
          <button type="button" :disabled="busy || !task" title="先保存当前配置，再重新扫描目录与病例列表" @click="save(true)"><RefreshCw :size="16" :class="{ spin: action === 'refresh' }" />{{ action === 'refresh' ? '刷新中…' : '保存并刷新' }}</button>
          <button type="button" class="primary-button" :disabled="busy || !task" title="保存已选方法、病例对应与输入影像" @click="save()"><Save :size="16" /><i v-if="dirty" class="match-dot partial"></i>{{ action === 'save' ? '保存中…' : '保存配置' }}</button>
        </footer>
      </aside>
    </Transition>
    <FolderPicker v-if="picker && active" @close="picker = ''" @choose="choosePath" />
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
