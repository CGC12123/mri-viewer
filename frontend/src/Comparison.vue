<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import ImagePane from './ImagePane.vue'
import FolderPicker from './FolderPicker.vue'
const props = defineProps({ settings: Boolean })
const emit = defineEmits(['update:settings'])
const datasets = ref([]), sources = ref([]), cases = ref([]), task = ref(null), info = ref(null)
const dataset = ref(''), selected = ref(''), query = ref(''), error = ref(''), busy = ref(false)
const scans = ref({}), matches = ref({}), enabled = ref([]), inputs = ref(['T1W', 'T1c', 'T2W', 'T2FLAIR'])
const referenceRoot = ref(''), referenceName = ref('')
const axis = ref('axial'), zoom = ref(1), picker = ref(''), newName = ref(''), newRoot = ref('')
const cursor = reactive({ x: 0, y: 0, z: 0 }), pan = reactive({ x: 0, y: 0 })
const axisIndex = computed(() => ({ sagittal: 0, coronal: 1, axial: 2 })[axis.value])
const axisKey = computed(() => ['x', 'y', 'z'][axisIndex.value])
const slice = computed({ get: () => cursor[axisKey.value], set: value => { cursor[axisKey.value] = Number(value) } })
const maximum = computed(() => info.value ? info.value.shape[axisIndex.value] - 1 : 0)
const availableCases = computed(() => cases.value.filter(entry => task.value?.sources.some(id => {
  const match = task.value.matches[entry.key]?.[id]
  return match && (scans.value[id] || []).some(result => result.key === match)
})))
const filteredCases = computed(() => availableCases.value.filter(item => item.case_id.toLowerCase().includes(query.value.toLowerCase())))
const displayedInputs = computed(() => inputs.value.filter(name => info.value?.modalities.some(item => item.name === name)))
const displayedSources = computed(() => sources.value.filter(item => task.value?.sources.includes(item.id)))
let version = 0
async function api(path, body, method = body === undefined ? 'GET' : 'POST') {
  const response = await fetch(path, body === undefined ? { method } : { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  if (!response.ok) { const result = await response.json(); throw new Error(typeof result.detail === 'string' ? result.detail : '请求失败') }
  return response.json()
}
async function run(action) { error.value = ''; busy.value = true; try { await action() } catch (failure) { error.value = failure.message } finally { busy.value = false } }
function reset() { zoom.value = 1; Object.assign(pan, { x: 0, y: 0 }) }
function step(amount) { slice.value = Math.max(0, Math.min(maximum.value, slice.value + amount)) }
async function loadCase() {
  const current = ++version
  info.value = null
  if (!selected.value) return
  await run(async () => {
    const result = await api(`/api/datasets/${dataset.value}/cases/${selected.value}`)
    if (current !== version) return
    info.value = result
    Object.assign(cursor, { x: Math.floor(result.shape[0] / 2), y: Math.floor(result.shape[1] / 2), z: Math.floor(result.shape[2] / 2) })
    reset()
  })
}
async function refreshSources() {
  const results = await Promise.all(sources.value.map(async source => [source.id, await api(`/api/inference-sources/${source.id}/cases`)]))
  scans.value = Object.fromEntries(results)
  if (task.value && !availableCases.value.some(entry => entry.key === selected.value)) {
    selected.value = availableCases.value[0]?.key || ''
    await loadCase()
  }
}
function suggestMatches() {
  for (const entry of cases.value) {
    matches.value[entry.key] ||= {}
    for (const source of sources.value) {
      if (matches.value[entry.key][source.id]) continue
      const candidates = (scans.value[source.id] || []).filter(item => item.case_id === entry.case_id)
      if (candidates.length === 1) matches.value[entry.key][source.id] = candidates[0].key
    }
  }
}
async function loadDataset() {
  cases.value = await api(`/api/datasets/${dataset.value}/cases`)
  const tasks = await api('/api/tasks')
  task.value = tasks.find(item => item.dataset === dataset.value && item.name === '推理数据对比') || null
  matches.value = task.value ? JSON.parse(JSON.stringify(task.value.matches)) : {}
  if (task.value?.inputs) inputs.value = [...task.value.inputs]
  enabled.value = task.value ? [...task.value.sources] : sources.value.slice(0, 3).map(item => item.id)
  suggestMatches()
  if (!task.value) await saveConfiguration(false)
  selected.value = availableCases.value[0]?.key || ''
  await loadCase()
}
async function saveConfiguration(close = true) {
  for (const source of sources.value) {
    if (source.changed) {
      await api(`/api/inference-sources/${source.id}`, { name: source.name, root: source.root }, 'PUT')
      source.changed = false
    }
  }
  const body = { name: '推理数据对比', dataset: dataset.value, sources: enabled.value, matches: matches.value, inputs: inputs.value }
  task.value = await api(task.value ? `/api/tasks/${task.value.id}` : '/api/tasks', body, task.value ? 'PUT' : 'POST')
  if (!availableCases.value.some(entry => entry.key === selected.value)) selected.value = availableCases.value[0]?.key || ''
  if (close) await loadCase()
  if (close) emit('update:settings', false)
}
async function addSource() {
  await api('/api/inference-sources', { name: newName.value, root: newRoot.value })
  sources.value = await api('/api/inference-sources'); newName.value = ''; newRoot.value = ''
  await refreshSources(); suggestMatches()
}
async function removeSource(source) {
  if (!window.confirm(`去除方法「${source.name}」？这会删除所有数据集中的方法配置、病例对应关系和评分，保留原始影像文件。`)) return
  await api(`/api/inference-sources/${source.id}`, undefined, 'DELETE')
  sources.value = sources.value.filter(item => item.id !== source.id)
  enabled.value = enabled.value.filter(id => id !== source.id)
  delete scans.value[source.id]
  for (const entry of Object.values(matches.value)) delete entry[source.id]
  if (task.value) {
    task.value.sources = task.value.sources.filter(id => id !== source.id)
    for (const entry of Object.values(task.value.matches)) delete entry[source.id]
  }
  if (!availableCases.value.some(entry => entry.key === selected.value)) selected.value = availableCases.value[0]?.key || ''
  await loadCase()
}
async function addReferenceDataset() {
  const result = await api('/api/datasets', { name: referenceName.value, root: referenceRoot.value })
  datasets.value = await api('/api/datasets')
  dataset.value = result.id
  await loadDataset()
  referenceRoot.value = ''; referenceName.value = ''
}

function choosePath(value) {
  if (picker.value === 'dataset') { referenceRoot.value = value; picker.value = ''; return }
  if (picker.value === 'new') newRoot.value = value
  else { const source = sources.value.find(item => item.id === picker.value); source.root = value; source.changed = true }
  picker.value = ''
}
onMounted(() => run(async () => {
  ;[datasets.value, sources.value] = await Promise.all([api('/api/datasets'), api('/api/inference-sources')])
  if (!datasets.value.length) throw new Error('没有可用的数据集')
  dataset.value = datasets.value[0].id
  await refreshSources(); await loadDataset()
}))
</script>
<template>
  <div class="inference-shell">
    <header class="inference-toolbar"><label>数据集 <select v-model="dataset" @change="run(loadDataset)"><option v-for="item in datasets" :key="item.id" :value="item.id">{{ item.name }}</option></select></label><label>方向 <select v-model="axis"><option value="axial">轴位</option><option value="coronal">冠状位</option><option value="sagittal">矢状位</option></select></label><button @click="reset">重置视图</button><span v-if="busy">正在读取…</span></header>
    <div v-if="error" class="notice" role="alert">{{ error }}</div>
    <div class="inference-body"><aside class="inference-cases"><input v-model="query" placeholder="搜索病例编号" aria-label="搜索病例编号" /><button v-for="entry in filteredCases" :key="entry.key" :class="{ selected: selected === entry.key }" @click="selected = entry.key; loadCase()">{{ entry.case_id }}</button></aside>
      <main class="inference-main"><div v-if="info && task" class="inference-rows">
        <section class="inference-row"><div class="row-heading">数据集输入</div><div class="row-images" :style="{ '--columns': Math.max(1, displayedInputs.length) }"><ImagePane v-for="name in displayedInputs" :key="`${selected}-${name}`" :dataset="dataset" :case-key="selected" :info="info" :axis="axis" :index="slice" :cursor="cursor" :crosshair="true" :zoom="zoom" :pan="pan" :modality="name" :channel="0" :label="name" @step="step" @zoom="zoom = $event" @pan="Object.assign(pan, $event)" @cursor="Object.assign(cursor, $event)" /><div v-if="!displayedInputs.length" class="comparison-missing">请在设置中选择输入影像</div></div></section>
        <section v-for="parameter in ['CBV', 'CBF']" :key="parameter" class="inference-row"><div class="row-heading">{{ parameter }}</div><div class="row-images" :style="{ '--columns': displayedSources.length + 1 }"><ImagePane v-if="info.modalities.some(item => item.name === parameter)" :key="`${selected}-${parameter}-gt`" :dataset="dataset" :case-key="selected" :info="info" :axis="axis" :index="slice" :cursor="cursor" :crosshair="true" :zoom="zoom" :pan="pan" :modality="parameter" :channel="0" :label="`${parameter} GT`" @step="step" @zoom="zoom = $event" @pan="Object.assign(pan, $event)" @cursor="Object.assign(cursor, $event)" /><div v-else class="comparison-missing">{{ parameter }} GT 缺失</div><template v-for="source in displayedSources" :key="source.id"><ImagePane v-if="task.matches[selected]?.[source.id]" :key="`${task.id}-${selected}-${parameter}-${source.id}`" :dataset="dataset" :case-key="selected" :info="info" :axis="axis" :index="slice" :cursor="cursor" :crosshair="true" :zoom="zoom" :pan="pan" :modality="parameter" :channel="0" :task="task.id" :source="source.id" :label="source.name" @step="step" @zoom="zoom = $event" @pan="Object.assign(pan, $event)" @cursor="Object.assign(cursor, $event)" /><div v-else class="comparison-missing">{{ source.name }}：病例尚未对应</div></template></div></section>
      </div><div v-else class="workspace-state">{{ busy ? '正在读取影像…' : '没有可匹配的测试推理病例' }}</div><footer class="slice-bar"><span>切片 {{ info ? slice + 1 : '—' }} / {{ info ? maximum + 1 : '—' }}</span><input v-model.number="slice" type="range" min="0" :max="maximum" class="slice-slider" :disabled="!info" /><span>{{ Math.round(zoom * 100) }}%</span></footer></main>
    </div>
    <Transition name="config-slide"><div v-if="settings" class="inference-settings"><header><strong>推理数据配置</strong><button @click="emit('update:settings', false)">关闭</button></header><div class="settings-content"><h3>参考数据集</h3><select v-model="dataset" @change="run(loadDataset)"><option v-for="item in datasets" :key="item.id" :value="item.id">{{ item.name }}</option></select><label>添加参考数据集<input v-model="referenceName" placeholder="数据集名称" /><input v-model="referenceRoot" placeholder="包含 cases.json 的数据集目录" /></label><button @click="picker = 'dataset'">选择数据集目录</button><button @click="run(addReferenceDataset)">添加并使用</button><h3>输入影像</h3><label v-for="item in info?.modalities || []" :key="item.name" class="settings-check"><input v-model="inputs" type="checkbox" :value="item.name" />{{ item.name }}</label><h3>对比方法</h3><section v-for="source in sources" :key="source.id" class="source-config"><label class="settings-check"><input v-model="enabled" type="checkbox" :value="source.id" /><input v-model="source.name" aria-label="方法名称" @input="source.changed = true" /></label><input v-model="source.root" aria-label="推理结果路径" @input="source.changed = true" /><button @click="picker = source.id">选择目录</button><button :disabled="busy" @click="run(() => removeSource(source))">去除方法</button><span>{{ scans[source.id]?.length || 0 }} 个病例</span><label>当前病例对应<select v-if="selected && matches[selected]" v-model="matches[selected][source.id]"><option value="">未对应</option><option v-for="entry in scans[source.id] || []" :key="entry.key" :value="entry.key">{{ entry.key }}</option></select></label></section><h3>添加方法</h3><input v-model="newName" placeholder="方法名称" /><input v-model="newRoot" placeholder="inference 目录路径" /><button @click="picker = 'new'">选择目录</button><button @click="run(addSource)">添加方法</button></div><footer><button @click="run(async () => { await saveConfiguration(false); await refreshSources(); suggestMatches() })">刷新读取</button><button @click="run(() => saveConfiguration())">保存配置</button></footer></div></Transition>
    <FolderPicker v-if="picker" @close="picker = ''" @choose="choosePath" />
  </div>
</template>
