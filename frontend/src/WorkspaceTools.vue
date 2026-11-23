<script setup>
import { computed } from 'vue'
import { Crosshair, Database, RotateCcw } from '@lucide/vue'

const props = defineProps({ datasets: Array, datasetLabel: String })
const dataset = defineModel('dataset', { type: String })
const axis = defineModel('axis', { type: String })
const crosshair = defineModel('crosshair', { type: Boolean })
defineEmits(['reset'])
const directions = [
  { value: 'axial', label: '轴位' },
  { value: 'coronal', label: '冠状位' },
  { value: 'sagittal', label: '矢状位' },
]
const datasetName = computed(() => props.datasets.find(item => item.id === dataset.value)?.name)

function selectDataset(event) {
  const next = event.target.value
  event.target.value = dataset.value
  dataset.value = next
}
</script>

<template>
  <label class="toolbar-dataset" :title="datasetName">
    <Database :size="15" aria-hidden="true" />
    <select :value="dataset" :aria-label="datasetLabel" :disabled="!datasets.length" @change="selectDataset">
      <option v-if="!datasets.length" value="">暂无数据集</option>
      <option v-for="entry in datasets" :key="entry.id" :value="entry.id">{{ entry.name }}</option>
    </select>
  </label>
  <div class="segments direction-control" role="group" aria-label="观察方向">
    <button v-for="direction in directions" :key="direction.value" type="button" :aria-pressed="axis === direction.value" @click="axis = direction.value">{{ direction.label }}</button>
  </div>
  <select v-model="axis" class="direction-select" aria-label="观察方向">
    <option v-for="direction in directions" :key="direction.value" :value="direction.value">{{ direction.label }}</option>
  </select>
  <button type="button" class="tool-button toolbar-crosshair" :aria-pressed="crosshair" aria-label="十字定位" title="十字定位" @click="crosshair = !crosshair">
    <Crosshair :size="16" /><span>十字定位</span>
  </button>
  <button type="button" class="tool-button toolbar-reset" aria-label="重置视图" title="重置缩放与平移 (0)" @click="$emit('reset')">
    <RotateCcw :size="15" /><span>重置视图</span>
  </button>
</template>
