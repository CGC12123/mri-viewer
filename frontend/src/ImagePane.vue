<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, shallowRef, watch } from 'vue'
import { SlidersHorizontal, LoaderCircle, AlertCircle } from '@lucide/vue'
import AnchoredPopover from './AnchoredPopover.vue'

const props = defineProps({ dataset: String, caseKey: String, info: Object, modality: String, channel: Number, axis: String, index: Number, cursor: Object, crosshair: Boolean, zoom: Number, pan: Object, task: String, source: String, label: String, filePath: String, groundTruth: Boolean, status: String, disabledDisplay: Boolean })
const emit = defineEmits(['update:modality', 'update:channel', 'step', 'zoom', 'pan', 'cursor'])
const viewport = ref(null)
const canvas = ref(null)
const loading = ref(false)
const error = ref('')
const settings = ref(false)
const map = ref('gray')
const bounds = reactive({ lower: 0, upper: 1 })
const defaults = reactive({ lower: 0, upper: 1 })
const displayBounds = reactive({ lower: 0, upper: 1 })
const maps = [
  { value: 'gray', label: '灰度' },
  { value: 'jet', label: 'Jet' },
  { value: 'diverging', label: '蓝白红' },
]
const defaultMap = computed(() => props.modality.startsWith('CB') ? 'jet' : 'gray')
const invalidBounds = computed(() => !Number.isFinite(displayBounds.lower) || !Number.isFinite(displayBounds.upper) || displayBounds.lower >= displayBounds.upper)
const customized = computed(() => bounds.lower !== defaults.lower || bounds.upper !== defaults.upper || map.value !== defaultMap.value)
const dimensions = reactive({ width: 1, height: 1 })
const available = computed(() => props.info.modalities.find(item => item.name === props.modality))
const container = reactive({ width: 1, height: 1 })
const values = shallowRef(null)
const wheelGestureGapMs = 160
const wheelStepIntervalMs = 100
const wheelStepDistancePx = 96
let lastWheelEvent = -Infinity
let lastWheelStep = -Infinity
let wheelDirection = 0
let wheelDistance = 0
let controller = null
let observer = null
let lastVolume = ''
let requestVersion = 0
let drag = null
const hovered = ref(null)
const dragging = ref(false)
const precision = (value) => Number.isFinite(Number(value)) ? Number(value).toLocaleString('en-US', { maximumFractionDigits: 3 }) : '—'
const displaySize = computed(() => {
  const axes = props.axis === 'axial' ? [0, 1] : props.axis === 'coronal' ? [0, 2] : [1, 2]
  const width = dimensions.width * props.info.spacing[axes[0]]
  const height = dimensions.height * props.info.spacing[axes[1]]
  const scale = Math.min(Math.max(1, container.width - 44) / width, Math.max(1, container.height - 52) / height)
  return { width: `${width * scale}px`, height: `${height * scale}px`, transform: `translate(${props.pan.x}px, ${props.pan.y}px) scale(${props.zoom})` }
})
const cross = computed(() => {
  const point = props.axis === 'axial' ? [props.cursor.x, dimensions.height - 1 - props.cursor.y] : props.axis === 'coronal' ? [props.cursor.x, dimensions.height - 1 - props.cursor.z] : [props.cursor.y, dimensions.height - 1 - props.cursor.z]
  return { x: (point[0] + 0.5) / dimensions.width * 100, y: (point[1] + 0.5) / dimensions.height * 100 }
})
const orientation = computed(() => props.axis === 'axial' ? { left: 'L', right: 'R', top: 'A', bottom: 'P' } : props.axis === 'coronal' ? { left: 'L', right: 'R', top: 'S', bottom: 'I' } : { left: 'P', right: 'A', top: 'S', bottom: 'I' })
const currentValue = computed(() => {
  if (hovered.value !== null) return hovered.value
  const column = Math.floor(cross.value.x / 100 * dimensions.width)
  const row = Math.floor(cross.value.y / 100 * dimensions.height)
  return values.value ? values.value[row * dimensions.width + column] : null
})

function color(value) {
  const t = Math.max(0, Math.min(1, value))
  if (map.value === 'gray') return [t * 255, t * 255, t * 255]
  if (map.value === 'jet') return [1.5 - Math.abs(4 * t - 3), 1.5 - Math.abs(4 * t - 2), 1.5 - Math.abs(4 * t - 1)].map(c => Math.max(0, Math.min(1, c)) * 255)
  return t < 0.5 ? [t * 510, t * 510, 255] : [255, (1 - t) * 510, (1 - t) * 510]
}
const colorbar = computed(() => {
  const stops = Array.from({ length: 33 }, (_, index) => `rgb(${color(index / 32).map(Math.round).join(',')}) ${index / 32 * 100}%`)
  return { background: `linear-gradient(to top, ${stops.join(',')})` }
})

function resetDisplay() {
  Object.assign(bounds, defaults)
  Object.assign(displayBounds, defaults)
  map.value = defaultMap.value
}

function toggleSettings(open) {
  settings.value = open
  if (!open) Object.assign(displayBounds, bounds)
}

function cancelDrag() {
  drag = null
  dragging.value = false
}

function draw() {
  if (!values.value || !canvas.value) return
  const lower = Number(bounds.lower)
  const upper = Number(bounds.upper)
  if (!Number.isFinite(lower) || !Number.isFinite(upper) || upper <= lower) return
  const context = canvas.value.getContext('2d')
  const image = context.createImageData(dimensions.width, dimensions.height)
  const lookup = Array.from({ length: 256 }, (_, i) => color(i / 255))
  for (let index = 0; index < values.value.length; index++) {
    const offset = index * 4
    if (!Number.isFinite(values.value[index])) continue
    const t = Math.round(Math.max(0, Math.min(1, (values.value[index] - lower) / (upper - lower))) * 255)
    const rgb = lookup[t]
    image.data[offset] = rgb[0]
    image.data[offset + 1] = rgb[1]
    image.data[offset + 2] = rgb[2]
    image.data[offset + 3] = 255
  }
  context.putImageData(image, 0, 0)
}
async function load() {
  const version = ++requestVersion
  controller?.abort()
  controller = new AbortController()
  loading.value = true
  error.value = ''
  hovered.value = null
  const volumeKey = `${props.dataset}/${props.caseKey}/${props.modality}/${props.channel}`
  try {
    const params = new URLSearchParams({ modality: props.modality, channel: String(props.channel), axis: props.axis, index: String(props.index) })
    const path = props.filePath ? '/api/files/slice' : props.task ? `/api/tasks/${props.task}/cases/${props.caseKey}/slice` : `/api/datasets/${props.dataset}/cases/${props.caseKey}/slice`
    if (props.filePath) params.set('path', props.filePath)
    if (props.task) params.set('source', props.source)
    const response = await fetch(`${path}?${params}`, { signal: controller.signal })
    if (!response.ok) throw new Error((await response.json()).detail || '读取影像失败')
    const buffer = await response.arrayBuffer()
    if (version !== requestVersion) return
    dimensions.width = Number(response.headers.get('X-Width'))
    dimensions.height = Number(response.headers.get('X-Height'))
    values.value = new Float32Array(buffer)
    if (values.value.length !== dimensions.width * dimensions.height) throw new Error('切片数据尺寸无效')
    if (lastVolume !== volumeKey) {
      defaults.lower = Number(response.headers.get('X-Window-Min'))
      defaults.upper = Number(response.headers.get('X-Window-Max'))
      resetDisplay()
      lastVolume = volumeKey
    }
    await nextTick()
    draw()
  } catch (failure) {
    if (failure.name !== 'AbortError' && version === requestVersion) {
      values.value = null
      error.value = failure.message
    }
  } finally {
    if (version === requestVersion) loading.value = false
  }
}
function changeModality(event) {
  controller?.abort()
  emit('update:channel', 0)
  emit('update:modality', event.target.value)
}
function pixel(event) {
  const rect = canvas.value.getBoundingClientRect()
  const x = Math.floor((event.clientX - rect.left) / rect.width * dimensions.width)
  const y = Math.floor((event.clientY - rect.top) / rect.height * dimensions.height)
  if (x < 0 || y < 0 || x >= dimensions.width || y >= dimensions.height) return null
  return { x, y }
}
function pointerDown(event) {
  if (event.button !== 0 || !values.value || event.target.closest('button')) return
  viewport.value.focus({ preventScroll: true })
  viewport.value.setPointerCapture(event.pointerId)
  drag = { x: event.clientX, y: event.clientY, panX: props.pan.x, panY: props.pan.y, moved: false }
}
function pointerMove(event) {
  const position = canvas.value && pixel(event)
  hovered.value = position && values.value ? values.value[position.y * dimensions.width + position.x] : null
  if (!drag) return
  const dx = event.clientX - drag.x
  const dy = event.clientY - drag.y
  if (Math.hypot(dx, dy) > 3) { drag.moved = true; dragging.value = true }
  if (drag.moved) emit('pan', { x: drag.panX + dx, y: drag.panY + dy })
}
function pointerUp(event) {
  if (!drag) return
  if (!drag.moved) {
    const position = pixel(event)
    if (position) {
      const next = { ...props.cursor }
      if (props.axis === 'axial') { next.x = position.x; next.y = dimensions.height - 1 - position.y }
      else if (props.axis === 'coronal') { next.x = position.x; next.z = dimensions.height - 1 - position.y }
      else { next.y = position.x; next.z = dimensions.height - 1 - position.y }
      emit('cursor', next)
    }
  }
  cancelDrag()
}
function wheel(event) {
  event.preventDefault()
  if (event.ctrlKey || event.metaKey) {
    lastWheelEvent = -Infinity
    emit('zoom', Math.max(0.25, Math.min(8, props.zoom * Math.exp(-event.deltaY * 0.003))))
    return
  }

  const mode = event.deltaMode
  const delta = event.deltaY
  if (!delta) return

  const time = event.timeStamp
  const direction = Math.sign(delta)
  const newGesture = time - lastWheelEvent >= wheelGestureGapMs
  lastWheelEvent = time
  if (newGesture || direction !== wheelDirection) wheelDistance = 0
  wheelDirection = direction

  // 每次滚动开始时立即切片，后续事件按累计距离和时间间隔切片。
  if (!newGesture) {
    let pixelsPerUnit = 1
    if (mode === WheelEvent.DOM_DELTA_LINE) pixelsPerUnit = 16
    if (mode === WheelEvent.DOM_DELTA_PAGE) pixelsPerUnit = container.height
    wheelDistance += Math.abs(delta) * pixelsPerUnit
    if (wheelDistance < wheelStepDistancePx || time - lastWheelStep < wheelStepIntervalMs) return
  }

  wheelDistance = 0
  lastWheelStep = time
  emit('step', direction)
}
watch(() => [props.dataset, props.caseKey, props.task, props.source, props.filePath, props.modality, props.channel, props.axis, props.index], load, { immediate: true })
watch(() => [bounds.lower, bounds.upper, map.value], draw)
watch(displayBounds, () => { if (!invalidBounds.value) Object.assign(bounds, displayBounds) })
onMounted(() => {
  observer = new ResizeObserver(entries => {
    container.width = entries[0].contentRect.width
    container.height = entries[0].contentRect.height
  })
  observer.observe(viewport.value)
})
onUnmounted(() => { controller?.abort(); observer?.disconnect() })
</script>

<template>
  <section class="image-pane" :class="{ 'pane-active': settings, 'disabled-view': disabledDisplay }" :data-modality="modality">
    <div class="pane-toolbar">
      <span v-if="label" class="pane-title" :title="label">{{ label }}</span>
      <select v-else :value="modality" @change="changeModality" :aria-label="`模态 ${modality}`" :title="modality" class="modality-select"><option v-for="item in info.modalities" :key="item.name" :value="item.name">{{ item.name }}</option></select>
      <span v-if="groundTruth" class="gt-badge">GT</span>
      <span v-if="status" class="pending-tag">{{ status }}</span>
      <select v-if="available?.channels > 1" :value="channel" @change="emit('update:channel', Number($event.target.value))" aria-label="IVIM b 值" class="channel-select"><option v-for="(_, i) in available.channels" :key="i" :value="i">{{ available.bvalues.length ? `b=${available.bvalues[i]}` : `通道 ${i + 1}` }}</option></select>
      <span class="pane-value" :title="currentValue == null ? undefined : precision(currentValue)">{{ currentValue == null ? '—' : precision(currentValue) }}</span>
      <AnchoredPopover :label="`显示设置 · ${label || modality}`" panel-class="display-settings" @toggle="toggleSettings">
        <template #trigger="{ id, open }">
          <button type="button" class="icon-button pane-settings-button" :class="{ customized }" :aria-expanded="open" :aria-controls="open ? id : undefined" :aria-label="`${label || modality} 显示设置`" title="显示设置" :disabled="!values || disabledDisplay">
            <SlidersHorizontal :size="15" />
          </button>
        </template>
        <div class="display-heading"><h2 :title="label || modality">显示设置 · {{ label || modality }}</h2><button type="button" class="text-button" @click="resetDisplay">恢复默认</button></div>
        <fieldset class="colormap-options">
          <legend>色图</legend>
          <button v-for="option in maps" :key="option.value" type="button" :aria-pressed="map === option.value" @click="map = option.value">
            <span :style="{ background: `var(--${option.value}-preview)` }"></span>{{ option.label }}
          </button>
        </fieldset>
        <fieldset class="bounds-fields">
          <legend>显示范围（体素值）</legend>
          <label>下限<input v-model.number="displayBounds.lower" type="number" step="any" :aria-invalid="invalidBounds" aria-label="显示下限" /></label>
          <label>上限<input v-model.number="displayBounds.upper" type="number" step="any" :aria-invalid="invalidBounds" aria-label="显示上限" /></label>
          <p v-if="invalidBounds" role="status">下限须小于上限</p>
        </fieldset>
      </AnchoredPopover>
    </div>
    <div ref="viewport" class="viewport" tabindex="-1" :class="{ 'crosshair-on': crosshair, 'viewport-short': container.height < 160, dragging }" @wheel="wheel" @pointerdown="pointerDown" @pointermove="pointerMove" @pointerup="pointerUp" @pointercancel="cancelDrag" @pointerleave="hovered = null">
      <div v-if="error" role="alert" class="pane-state"><AlertCircle :size="22" /><strong v-if="error.includes('空间网格')">空间网格与参考影像不匹配</strong><span>{{ error }}</span><button @click.stop="load">重试</button></div>
      <div v-if="loading" class="loading-indicator" role="status"><LoaderCircle :size="15" class="spin" /><span>正在加载影像…</span></div>
      <div v-show="!error" class="image-transform" :style="displaySize">
        <canvas ref="canvas" :width="dimensions.width" :height="dimensions.height" :aria-label="`${modality} 切片`"></canvas>
        <template v-if="crosshair && values">
          <div class="crossline vertical" :style="{ left: `${cross.x}%` }"></div><div class="crossline horizontal" :style="{ top: `${cross.y}%` }"></div>
        </template>
      </div>
      <span class="orientation left">{{ orientation.left }}</span><span class="orientation right">{{ orientation.right }}</span><span class="orientation top">{{ orientation.top }}</span><span class="orientation bottom">{{ orientation.bottom }}</span>
      <div v-if="values" class="colorbar-wrap"><span>{{ precision(bounds.upper) }}</span><div class="colorbar" :style="colorbar"></div><span>{{ precision(bounds.lower) }}</span></div>
    </div>
  </section>
</template>
