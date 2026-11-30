<script setup>
import { computed } from 'vue'
import { Crosshair, Database, Layers, RotateCcw } from '@lucide/vue'
import AnchoredPopover from './AnchoredPopover.vue'
import { MASK_COLORS } from './colormaps.js'

const props = defineProps({
  datasets: Array,
  datasetLabel: String,
  caseId: String,
  caseCategory: String,
  modalities: { type: Array, default: () => [] },
})
const dataset = defineModel('dataset', { type: String })
const axis = defineModel('axis', { type: String })
const crosshair = defineModel('crosshair', { type: Boolean })
const maskOverlay = defineModel('maskOverlay', { type: Object })
defineEmits(['reset'])

const directions = [
  { value: 'axial', label: '轴位' },
  { value: 'coronal', label: '冠状位' },
  { value: 'sagittal', label: '矢状位' },
]
const maskModes = [
  { value: 'both', label: '填充+轮廓' },
  { value: 'contour', label: '仅轮廓' },
  { value: 'fill', label: '仅填充' },
]

const datasetName = computed(() => props.datasets.find(item => item.id === dataset.value)?.name)

const sortedModalities = computed(() => {
  const rank = (name) => {
    const low = name.toLowerCase()
    if (low === 'mask' || low === 'wm_roi') return 0
    if (low.includes('mask') || low.includes('roi') || low.includes('seg') || low.includes('tumor')) return 1
    return 2
  }
  return [...props.modalities]
    .filter(item => item.channels === 1)
    .sort((a, b) => rank(a.name) - rank(b.name) || a.name.localeCompare(b.name))
})

function selectDataset(event) {
  const next = event.target.value
  event.target.value = dataset.value
  dataset.value = next
}

function updateMask(patch) {
  if (!maskOverlay.value) return
  maskOverlay.value = { ...maskOverlay.value, ...patch }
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
  <div v-if="caseId" class="toolbar-case-pill" :title="caseCategory ? `${caseId} · ${caseCategory}` : caseId">
    <span class="mono">{{ caseId }}</span>
    <small v-if="caseCategory">{{ caseCategory }}</small>
  </div>
  <div class="segments direction-control" role="group" aria-label="观察方向">
    <button v-for="direction in directions" :key="direction.value" type="button" :aria-pressed="axis === direction.value" @click="axis = direction.value">{{ direction.label }}</button>
  </div>
  <select v-model="axis" class="direction-select" aria-label="观察方向">
    <option v-for="direction in directions" :key="direction.value" :value="direction.value">{{ direction.label }}</option>
  </select>
  <button type="button" class="tool-button toolbar-crosshair" :aria-pressed="crosshair" aria-label="十字定位" title="十字定位" @click="crosshair = !crosshair">
    <Crosshair :size="16" /><span>十字定位</span>
  </button>
  <AnchoredPopover v-if="maskOverlay" label="Mask / ROI 叠加" panel-class="mask-popover">
    <template #trigger="{ id, open }">
      <button type="button" class="tool-button toolbar-mask" :aria-pressed="Boolean(maskOverlay.modality)" :aria-controls="open ? id : undefined" :aria-expanded="open" :disabled="!sortedModalities.length" aria-label="Mask 叠加" title="Mask / ROI 叠加">
        <Layers :size="15" /><span>Mask</span><small v-if="maskOverlay.modality">{{ maskOverlay.modality }}</small>
      </button>
    </template>
    <div class="display-heading">
      <h2>Mask / ROI 叠加</h2>
      <button v-if="maskOverlay.modality" type="button" class="text-button" @click="updateMask({ modality: '' })">关闭</button>
    </div>
    <div class="mask-popover-body">
      <label class="field">
        叠加层来源
        <select :value="maskOverlay.modality" @change="updateMask({ modality: $event.target.value })">
          <option value="">不叠加</option>
          <option v-for="item in sortedModalities" :key="item.name" :value="item.name">{{ item.name }}</option>
        </select>
      </label>
      <div class="field">
        <span>显示方式</span>
        <div class="segments mask-mode-seg">
          <button v-for="m in maskModes" :key="m.value" type="button" :aria-pressed="maskOverlay.mode === m.value" @click="updateMask({ mode: m.value })">{{ m.label }}</button>
        </div>
      </div>
      <div class="field">
        <span>叠加颜色</span>
        <div class="mask-color-row">
          <button v-for="c in MASK_COLORS" :key="c.key" type="button" class="color-swatch" :aria-pressed="maskOverlay.color === c.key" :title="c.label" :style="{ background: c.hex }" @click="updateMask({ color: c.key })"></button>
        </div>
      </div>
      <label class="field">
        <span class="field-heading">填充透明度 <small class="mono">{{ Math.round(maskOverlay.opacity * 100) }}%</small></span>
        <input type="range" min="0.1" max="0.9" step="0.05" :value="maskOverlay.opacity" @input="updateMask({ opacity: Number($event.target.value) })" />
      </label>
    </div>
  </AnchoredPopover>
  <button type="button" class="tool-button toolbar-reset" aria-label="重置视图" title="重置缩放与平移 (0)" @click="$emit('reset')">
    <RotateCcw :size="15" /><span>重置视图</span>
  </button>
</template>
