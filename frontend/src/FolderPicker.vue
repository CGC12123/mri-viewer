<script setup>
import { onMounted, ref } from 'vue'
const emit = defineEmits(['choose', 'close'])
const roots = ref([])
const path = ref('')
const entries = ref([])
const error = ref('')
async function api(url) {
  const response = await fetch(url)
  const body = await response.json()
  if (!response.ok) throw new Error(body.detail || '读取失败')
  return body
}
async function browse(value) {
  try {
    error.value = ''
    entries.value = (await api(`/api/files/browse?${new URLSearchParams({ path: value })}`)).filter(item => item.directory)
    path.value = value
  } catch (failure) { error.value = failure.message }
}
onMounted(async () => {
  try {
    roots.value = await api('/api/files/roots')
    if (roots.value.length) await browse(roots.value[0])
  } catch (failure) { error.value = failure.message }
})
</script>
<template>
  <div class="picker-backdrop"><section class="folder-picker" role="dialog" aria-modal="true" aria-label="选择服务器目录">
    <div class="section-title"><h2>选择服务器目录</h2><button type="button" @click="emit('close')">关闭</button></div>
    <select @change="browse($event.target.value)"><option v-for="root in roots" :key="root" :value="root">{{ root }}</option></select>
    <p>{{ path }}</p><div v-if="error" class="notice">{{ error }}</div>
    <div class="folder-list"><button v-if="!roots.includes(path)" type="button" @click="browse(path.slice(0, path.lastIndexOf('/'))) ">上级目录</button><button v-for="item in entries" :key="item.path" type="button" @click="browse(item.path)">{{ item.name }}</button></div>
    <button type="button" :disabled="!path" @click="emit('choose', path)">选择当前目录</button>
  </section></div>
</template>
