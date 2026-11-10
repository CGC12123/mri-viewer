<script setup>
import { onMounted, ref } from 'vue'
import FreePane from './FreePane.vue'

defineEmits(['back'])
const roots = ref([])
const path = ref('')
const entries = ref([])
const images = ref([])
const error = ref('')
async function api(path) {
  const response = await fetch(path)
  const body = await response.json()
  if (!response.ok) throw new Error(body.detail || '读取失败')
  return body
}
async function browse(value) {
  try {
    error.value = ''
    entries.value = await api(`/api/files/browse?${new URLSearchParams({ path: value })}`)
    path.value = value
  } catch (failure) { error.value = failure.message }
}
function add(value) { if (!images.value.includes(value)) images.value.push(value) }
onMounted(async () => {
  try {
    roots.value = await api('/api/files/roots')
    if (roots.value.length) await browse(roots.value[0])
  } catch (failure) { error.value = failure.message }
})
</script>

<template>
  <div class="free-shell">
    <header class="comparison-header"><button @click="$emit('back')">返回首页</button><strong>自由影像浏览</strong><select @change="browse($event.target.value)"><option v-for="root in roots" :key="root" :value="root">{{ root }}</option></select></header>
    <div class="free-content"><aside class="free-sidebar"><p :title="path">{{ path }}</p><button v-if="!roots.includes(path)" @click="browse(path.slice(0, path.lastIndexOf('/'))) ">上级目录</button><div v-if="error" class="notice">{{ error }}</div><button v-for="entry in entries" :key="entry.path" class="free-entry" @click="entry.directory ? browse(entry.path) : add(entry.path)">{{ entry.directory ? '文件夹 · ' : '影像 · ' }}{{ entry.name }}</button></aside>
      <main class="free-grid"><FreePane v-for="image in images" :key="image" :path="image" @remove="images = images.filter(item => item !== image)" /><div v-if="!images.length" class="comparison-missing">选择 NIfTI 文件开始浏览</div></main>
    </div>
  </div>
</template>
