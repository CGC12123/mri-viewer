<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import ImagePane from './ImagePane.vue'

const props = defineProps({ path: String })
const emit = defineEmits(['remove'])
const info = ref(null)
const error = ref('')
const axis = ref('axial')
const cursor = reactive({ x: 0, y: 0, z: 0 })
const pan = reactive({ x: 0, y: 0 })
const zoom = ref(1)
const channel = ref(0)
const axisIndex = computed(() => ({ sagittal: 0, coronal: 1, axial: 2 })[axis.value])
const axisKey = computed(() => ['x', 'y', 'z'][axisIndex.value])
const slice = computed({ get: () => cursor[axisKey.value], set: value => { cursor[axisKey.value] = Number(value) } })
const maximum = computed(() => info.value ? info.value.shape[axisIndex.value] - 1 : 0)
function step(value) { slice.value = Math.max(0, Math.min(maximum.value, slice.value + value)) }
onMounted(async () => {
  try {
    const response = await fetch(`/api/files/info?${new URLSearchParams({ path: props.path })}`)
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail || '读取失败')
    info.value = body
    Object.assign(cursor, { x: Math.floor(body.shape[0] / 2), y: Math.floor(body.shape[1] / 2), z: Math.floor(body.shape[2] / 2) })
  } catch (failure) { error.value = failure.message }
})
</script>

<template>
  <section class="free-pane">
    <header class="free-pane-header"><span :title="path">{{ path.split('/').pop() }}</span><select v-model="axis"><option value="axial">轴位</option><option value="coronal">冠状位</option><option value="sagittal">矢状位</option></select><button @click="emit('remove')">移除</button></header>
    <div v-if="error" class="notice">{{ error }}</div>
    <ImagePane v-else-if="info" :file-path="path" :info="info" :axis="axis" :index="slice" :cursor="cursor" :crosshair="true" :zoom="zoom" :pan="pan" :modality="info.modalities[0].name" v-model:channel="channel" @step="step" @zoom="zoom = $event" @pan="Object.assign(pan, $event)" @cursor="Object.assign(cursor, $event)" />
    <footer v-if="info" class="free-pane-footer"><span>{{ slice + 1 }} / {{ maximum + 1 }}</span><input v-model.number="slice" type="range" min="0" :max="maximum" /></footer>
  </section>
</template>
