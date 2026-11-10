<script setup>
import { ref, watch } from 'vue'
const props = defineProps({ task: Object, caseKey: String, sources: Array, info: Object, modality: String })
const reviews = ref({})
const metrics = ref(null)
const mask = ref('')
const error = ref('')
async function api(path, options = {}) {
  const response = await fetch(path, options)
  const body = await response.json()
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : '请求失败')
  return body
}
async function load() {
  error.value = ''
  metrics.value = null
  if (!props.caseKey) return
  try { reviews.value = await api(`/api/tasks/${props.task.id}/cases/${props.caseKey}/reviews`) }
  catch (failure) { error.value = failure.message }
}
async function save(source) {
  try {
    error.value = ''
    const item = reviews.value[source] || {}
    const score = item.score === '' || item.score == null ? null : Number(item.score)
    await api(`/api/tasks/${props.task.id}/cases/${props.caseKey}/reviews/${source}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ score, note: item.note || '' }) })
  } catch (failure) { error.value = failure.message }
}
async function calculate() {
  try {
    error.value = ''
    const query = new URLSearchParams({ modality: props.modality, mask: mask.value })
    metrics.value = await api(`/api/tasks/${props.task.id}/cases/${props.caseKey}/metrics?${query}`)
  } catch (failure) { error.value = failure.message }
}
function review(source) { return reviews.value[source] ||= { score: '', note: '' } }
watch(() => [props.task.id, props.caseKey], load, { immediate: true })
watch(() => props.modality, () => { metrics.value = null })
</script>

<template>
  <aside class="evaluation-panel">
    <h2>病例评估</h2>
    <div v-if="error" class="notice">{{ error }}</div>
    <label>计算区域<select v-model="mask"><option value="">全部有限体素</option><option v-for="item in info.modalities" :key="item.name" :value="item.name">{{ item.name }} 非零区域</option></select></label>
    <button @click="calculate">计算 {{ modality }} 指标</button>
    <div v-for="source in task.sources" :key="source" class="evaluation-entry">
      <strong>{{ sources.find(item => item.id === source)?.name }}</strong>
      <template v-if="task.matches[caseKey]?.[source]">
        <label>评分<select v-model="review(source).score"><option value="">未评分</option><option v-for="n in 5" :key="n" :value="n">{{ n }}</option></select></label>
        <textarea v-model="review(source).note" placeholder="病例备注"></textarea><button @click="save(source)">保存评分</button>
      </template><span v-else>病例尚未对应</span>
      <template v-if="metrics"><p v-for="result in metrics.results.filter(item => item.source === source)" :key="result.source">{{ result.status }}<span v-if="result.count"> · {{ result.count }} 体素 · MAE {{ result.mae.toPrecision(4) }} · RMSE {{ result.rmse.toPrecision(4) }}</span></p></template>
    </div>
  </aside>
</template>
