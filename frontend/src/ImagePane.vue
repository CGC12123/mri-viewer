<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, shallowRef, watch } from 'vue'
import { AlertCircle, LoaderCircle, Maximize2, Minimize2, SlidersHorizontal } from '@lucide/vue'
import AnchoredPopover from './AnchoredPopover.vue'
import { COLORMAPS, MASK_COLORS, MULTI_LABEL_PALETTE, buildColorbarGradient, defaultMapForModality, getLut } from './colormaps.js'
import { fetchSharedSlice, fetchSlice, prefetchSlice } from './sliceCache.js'

const props = defineProps({
  dataset: String,
  caseKey: String,
  info: Object,
  modality: String,
  channel: Number,
  axis: String,
  index: Number,
  cursor: Object,
  crosshair: Boolean,
  zoom: Number,
  pan: Object,
  task: String,
  source: String,
  label: String,
  filePath: String,
  groundTruth: Boolean,
  status: String,
  disabledDisplay: Boolean,
  syncedDisplay: { type: Object, default: null },
  showColorbar: { type: Boolean, default: true },
  maskOverlay: { type: Object, default: null },
  referenceSlice: { type: Object, default: null },
  compareMode: { type: String, default: 'raw' },
  blinkGt: { type: Boolean, default: false },
  pixelated: { type: Boolean, default: false },
  maximized: { type: Boolean, default: false },
  sliceRevision: { type: Number, default: 0 },
})
const emit = defineEmits(['update:modality', 'update:channel', 'step', 'zoom', 'pan', 'cursor', 'slice-data', 'update:synced-display', 'toggle-maximize'])

const viewport = ref(null)
const canvas = ref(null)
const maskCanvas = ref(null)
const histogramCanvas = ref(null)
const loading = ref(false)
const error = ref('')
const settings = ref(false)

const map = ref('gray')
const zeroBlack = ref(false)
const bounds = reactive({ lower: 0, upper: 1 })
const defaults = reactive({ lower: 0, upper: 1 })
const dataExtent = reactive({ min: 0, max: 1 })
const displayBounds = reactive({ lower: 0, upper: 1 })

const dimensions = reactive({ width: 1, height: 1 })
const container = reactive({ width: 1, height: 1 })
const values = shallowRef(null)
const maskValues = shallowRef(null)
const maskDimensions = reactive({ width: 0, height: 0 })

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
let maskVersion = 0
let drag = null
let wlDrag = null
const hovered = ref(null)
const dragging = ref(false)
const wlHud = ref(null)

const precision = (value) => Number.isFinite(Number(value)) ? Number(value).toLocaleString('en-US', { maximumFractionDigits: 3 }) : '—'

const available = computed(() => props.info?.modalities?.find(item => item.name === props.modality))
const defaultMap = computed(() => defaultMapForModality(props.modality))
const defaultZeroBlack = computed(() => defaultMap.value !== 'gray')

const effectiveMap = computed(() => props.syncedDisplay ? props.syncedDisplay.map : map.value)
const effectiveLower = computed(() => props.syncedDisplay ? props.syncedDisplay.lower : bounds.lower)
const effectiveUpper = computed(() => props.syncedDisplay ? props.syncedDisplay.upper : bounds.upper)
const effectiveZeroBlack = computed(() => props.syncedDisplay ? props.syncedDisplay.zeroBlack : zeroBlack.value)

const invalidBounds = computed(() => !Number.isFinite(displayBounds.lower) || !Number.isFinite(displayBounds.upper) || displayBounds.lower >= displayBounds.upper)
const customized = computed(() => {
  if (props.syncedDisplay) return false
  return bounds.lower !== defaults.lower || bounds.upper !== defaults.upper || map.value !== defaultMap.value || zeroBlack.value !== defaultZeroBlack.value
})

const activeData = computed(() => {
  const base = values.value
  if (!base) return { values: null, zeroBg: null, isBlink: false }
  const refSlice = props.referenceSlice
  if (props.blinkGt && refSlice && refSlice.values?.length === base.length) {
    return { values: refSlice.values, zeroBg: null, isBlink: true }
  }
  if ((props.compareMode === 'diff' || props.compareMode === 'absdiff') && refSlice && refSlice.values?.length === base.length) {
    const out = new Float32Array(base.length)
    const zeroBg = new Uint8Array(base.length)
    const refVals = refSlice.values
    const isAbs = props.compareMode === 'absdiff'
    for (let i = 0; i < base.length; i++) {
      const p = base[i]
      const g = refVals[i]
      if (p === 0 && g === 0) zeroBg[i] = 1
      const d = p - g
      out[i] = isAbs ? Math.abs(d) : d
    }
    return { values: out, zeroBg, isBlink: false }
  }
  return { values: base, zeroBg: null, isBlink: false }
})

const displaySize = computed(() => {
  const axes = props.axis === 'axial' ? [0, 1] : props.axis === 'coronal' ? [0, 2] : [1, 2]
  const width = dimensions.width * props.info.spacing[axes[0]]
  const height = dimensions.height * props.info.spacing[axes[1]]
  const scale = Math.min(Math.max(1, container.width - 44) / width, Math.max(1, container.height - 52) / height)
  return {
    width: `${width * scale}px`,
    height: `${height * scale}px`,
    transform: `translate(${props.pan.x}px, ${props.pan.y}px) scale(${props.zoom})`,
  }
})

const cross = computed(() => {
  const point = props.axis === 'axial'
    ? [props.cursor.x, dimensions.height - 1 - props.cursor.y]
    : props.axis === 'coronal'
      ? [props.cursor.x, dimensions.height - 1 - props.cursor.z]
      : [props.cursor.y, dimensions.height - 1 - props.cursor.z]
  return { x: (point[0] + 0.5) / dimensions.width * 100, y: (point[1] + 0.5) / dimensions.height * 100 }
})

const orientation = computed(() => props.axis === 'axial'
  ? { left: 'L', right: 'R', top: 'A', bottom: 'P' }
  : props.axis === 'coronal'
    ? { left: 'L', right: 'R', top: 'S', bottom: 'I' }
    : { left: 'P', right: 'A', top: 'S', bottom: 'I' })

const currentValue = computed(() => {
  if (hovered.value !== null) return hovered.value
  const activeVals = activeData.value.values
  if (!activeVals) return null
  const column = Math.max(0, Math.min(dimensions.width - 1, Math.floor(cross.value.x / 100 * dimensions.width)))
  const row = Math.max(0, Math.min(dimensions.height - 1, Math.floor(cross.value.y / 100 * dimensions.height)))
  return activeVals[row * dimensions.width + column]
})

const colorbar = computed(() => buildColorbarGradient(effectiveMap.value, effectiveZeroBlack.value))

const sliderRange = computed(() => {
  const vals = activeData.value.values
  let minVal = dataExtent.min
  let maxVal = dataExtent.max
  if (vals && (props.compareMode === 'diff' || props.compareMode === 'absdiff')) {
    minVal = Infinity
    maxVal = -Infinity
    for (let i = 0; i < vals.length; i++) {
      const v = vals[i]
      if (!Number.isFinite(v)) continue
      if (v < minVal) minVal = v
      if (v > maxVal) maxVal = v
    }
    if (!Number.isFinite(minVal) || !Number.isFinite(maxVal) || maxVal <= minVal) {
      minVal = -1
      maxVal = 1
    }
  }
  minVal = Math.min(minVal, effectiveLower.value)
  maxVal = Math.max(maxVal, effectiveUpper.value)
  if (!Number.isFinite(minVal) || !Number.isFinite(maxVal) || maxVal <= minVal) {
    return { min: 0, max: 1, step: 0.01 }
  }
  return { min: minVal, max: maxVal, step: (maxVal - minVal) / 200 }
})

function applyDisplayPatch(patch) {
  if (props.syncedDisplay) {
    emit('update:synced-display', {
      map: patch.map ?? props.syncedDisplay.map,
      lower: patch.lower ?? props.syncedDisplay.lower,
      upper: patch.upper ?? props.syncedDisplay.upper,
      zeroBlack: patch.zeroBlack ?? props.syncedDisplay.zeroBlack,
    })
    return
  }
  if (patch.map !== undefined) {
    map.value = patch.map
    if (patch.zeroBlack === undefined) {
      zeroBlack.value = patch.map !== 'gray'
    }
  }
  if (patch.zeroBlack !== undefined) zeroBlack.value = patch.zeroBlack
  if (patch.lower !== undefined) {
    bounds.lower = patch.lower
    displayBounds.lower = patch.lower
  }
  if (patch.upper !== undefined) {
    bounds.upper = patch.upper
    displayBounds.upper = patch.upper
  }
}

function syncLocalDefaults() {
  if ((props.compareMode === 'diff' || props.compareMode === 'absdiff') && props.referenceSlice && activeData.value.values) {
    const vals = activeData.value.values
    const zeroBg = activeData.value.zeroBg
    const samples = []
    for (let i = 0; i < vals.length; i++) {
      const v = vals[i]
      if (!Number.isFinite(v) || (zeroBg ? zeroBg[i] === 1 : v === 0)) continue
      samples.push(Math.abs(v))
    }
    samples.sort((a, b) => a - b)
    let bound = samples.length ? samples[Math.min(samples.length - 1, Math.floor(samples.length * 0.99))] : 1
    if (!Number.isFinite(bound) || bound <= 0) bound = 1
    const low = props.compareMode === 'diff' ? -bound : 0
    bounds.lower = low
    bounds.upper = bound
    displayBounds.lower = low
    displayBounds.upper = bound
    map.value = props.compareMode === 'diff' ? 'diverging' : 'inferno'
    zeroBlack.value = true
    return
  }
  bounds.lower = defaults.lower
  bounds.upper = defaults.upper
  displayBounds.lower = defaults.lower
  displayBounds.upper = defaults.upper
  map.value = defaultMap.value
  zeroBlack.value = defaultZeroBlack.value
}

function resetDisplay() {
  if (props.syncedDisplay) {
    emit('update:synced-display', {
      map: defaultMap.value,
      lower: defaults.lower,
      upper: defaults.upper,
      zeroBlack: defaultZeroBlack.value,
    })
    return
  }
  syncLocalDefaults()
}

function applyPreset(kind) {
  const vals = activeData.value.values
  if (!vals) return
  if (kind === 'default') {
    applyDisplayPatch({ lower: defaults.lower, upper: defaults.upper })
    return
  }
  const finite = []
  let minVal = Infinity
  let maxVal = -Infinity
  for (let i = 0; i < vals.length; i++) {
    const v = vals[i]
    if (!Number.isFinite(v)) continue
    if (v < minVal) minVal = v
    if (v > maxVal) maxVal = v
    if (v !== 0) finite.push(v)
  }
  if (!Number.isFinite(minVal) || !Number.isFinite(maxVal)) return
  if (kind === 'minmax') {
    const up = maxVal > minVal ? maxVal : minVal + 1
    applyDisplayPatch({ lower: minVal, upper: up })
    return
  }
  finite.sort((a, b) => a - b)
  const p99 = finite.length ? finite[Math.min(finite.length - 1, Math.floor(finite.length * 0.99))] : maxVal
  if (kind === 'zero-p99') {
    applyDisplayPatch({ lower: 0, upper: p99 > 0 ? p99 : 1 })
    return
  }
  if (kind === 'sym') {
    const absMax = Math.max(Math.abs(minVal), Math.abs(maxVal), 1e-4)
    applyDisplayPatch({ lower: -absMax, upper: absMax })
  }
}

function toggleSettings(open) {
  settings.value = open
  if (open) {
    displayBounds.lower = effectiveLower.value
    displayBounds.upper = effectiveUpper.value
    nextTick().then(drawHistogram)
  }
}

function onSliderInput(which, rawValue) {
  const num = Number(rawValue)
  if (!Number.isFinite(num)) return
  const step = sliderRange.value.step
  if (which === 'lower') {
    const clamped = Math.min(num, effectiveUpper.value - step)
    applyDisplayPatch({ lower: Number(clamped.toPrecision(5)) })
  } else {
    const clamped = Math.max(num, effectiveLower.value + step)
    applyDisplayPatch({ upper: Number(clamped.toPrecision(5)) })
  }
}

function cancelDrag() {
  drag = null
  wlDrag = null
  dragging.value = false
  wlHud.value = null
}

function drawHistogram() {
  const el = histogramCanvas.value
  const vals = activeData.value.values
  if (!el || !vals) return
  const ctx = el.getContext('2d')
  const w = el.width
  const h = el.height
  ctx.clearRect(0, 0, w, h)

  const binsCount = 48
  const minVal = sliderRange.value.min
  const maxVal = sliderRange.value.max
  const span = Math.max(1e-6, maxVal - minVal)
  const bins = new Uint32Array(binsCount)
  let maxCount = 1
  for (let i = 0; i < vals.length; i++) {
    const v = vals[i]
    if (!Number.isFinite(v) || v === 0) continue
    const idx = Math.max(0, Math.min(binsCount - 1, Math.floor((v - minVal) / span * (binsCount - 1))))
    bins[idx]++
    if (bins[idx] > maxCount) maxCount = bins[idx]
  }

  const xLow = Math.max(0, Math.min(w, ((effectiveLower.value - minVal) / span) * w))
  const xHigh = Math.max(0, Math.min(w, ((effectiveUpper.value - minVal) / span) * w))
  ctx.fillStyle = 'rgba(59, 130, 246, 0.14)'
  ctx.fillRect(xLow, 0, Math.max(1, xHigh - xLow), h)

  const barW = w / binsCount
  for (let i = 0; i < binsCount; i++) {
    const frac = Math.log1p(bins[i]) / Math.log1p(maxCount)
    const barH = Math.max(1, frac * (h - 4))
    const binCenter = minVal + ((i + 0.5) / binsCount) * span
    const inWin = binCenter >= effectiveLower.value && binCenter <= effectiveUpper.value
    ctx.fillStyle = inWin ? 'rgba(96, 165, 250, 0.85)' : 'rgba(148, 163, 184, 0.35)'
    ctx.fillRect(i * barW + 0.5, h - barH, Math.max(1, barW - 1), barH)
  }

  ctx.fillStyle = '#60a5fa'
  ctx.fillRect(Math.max(0, Math.min(w - 1, xLow)), 0, 1.5, h)
  ctx.fillRect(Math.max(0, Math.min(w - 1, xHigh)), 0, 1.5, h)
}

function draw() {
  const { values: vals, zeroBg } = activeData.value
  if (!vals || !canvas.value) return
  const lower = Number(effectiveLower.value)
  const upper = Number(effectiveUpper.value)
  if (!Number.isFinite(lower) || !Number.isFinite(upper) || upper <= lower) return

  const context = canvas.value.getContext('2d')
  const image = context.createImageData(dimensions.width, dimensions.height)
  const mapName = effectiveMap.value
  const lut = getLut(mapName)
  const maskBlack = effectiveZeroBlack.value && mapName !== 'gray'
  const invSpan = 255 / (upper - lower)

  for (let index = 0; index < vals.length; index++) {
    const offset = index * 4
    const v = vals[index]
    if (!Number.isFinite(v)) continue
    if (maskBlack && (zeroBg ? zeroBg[index] === 1 : v === 0)) {
      image.data[offset] = 0
      image.data[offset + 1] = 0
      image.data[offset + 2] = 0
      image.data[offset + 3] = 255
      continue
    }
    const scaled = (v - lower) * invSpan
    const t = scaled <= 0 ? 0 : scaled >= 255 ? 255 : (scaled + 0.5) | 0
    const lOffset = t * 3
    image.data[offset] = lut[lOffset]
    image.data[offset + 1] = lut[lOffset + 1]
    image.data[offset + 2] = lut[lOffset + 2]
    image.data[offset + 3] = 255
  }
  context.putImageData(image, 0, 0)
  if (settings.value) drawHistogram()
}

function drawMask() {
  const el = maskCanvas.value
  if (!el) return
  const ctx = el.getContext('2d')
  ctx.clearRect(0, 0, el.width, el.height)
  const overlay = props.maskOverlay
  const mVals = maskValues.value
  if (!overlay?.modality || overlay.modality === props.modality || !mVals) return
  const w = maskDimensions.width
  const h = maskDimensions.height
  if (w !== dimensions.width || h !== dimensions.height || mVals.length !== w * h) return

  const image = ctx.createImageData(w, h)
  const baseColor = MASK_COLORS.find(c => c.key === overlay.color)?.rgb ?? MASK_COLORS[0].rgb
  const opacity = Math.max(0.05, Math.min(0.95, Number(overlay.opacity ?? 0.38)))
  const fillAlpha = overlay.mode === 'contour' ? 0 : Math.round(opacity * 255)
  const contourAlpha = overlay.mode === 'fill' ? 0 : Math.min(255, Math.round((opacity + 0.42) * 255))

  let multiLabel = false
  let firstVal = 0
  for (let i = 0; i < mVals.length; i++) {
    const v = mVals[i]
    if (v > 0 && Number.isFinite(v)) {
      if (firstVal === 0) firstVal = v
      else if (Math.abs(v - firstVal) > 0.01) { multiLabel = true; break }
    }
  }

  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const idx = y * w + x
      const val = mVals[idx]
      if (!(val > 0) || !Number.isFinite(val)) continue
      const isEdge = x === 0 || y === 0 || x === w - 1 || y === h - 1 ||
        mVals[idx - 1] !== val || mVals[idx + 1] !== val || mVals[idx - w] !== val || mVals[idx + w] !== val
      const alpha = isEdge && contourAlpha > 0 ? contourAlpha : fillAlpha
      if (alpha === 0) continue
      const rgb = multiLabel
        ? MULTI_LABEL_PALETTE[Math.max(0, (Math.round(val) - 1)) % MULTI_LABEL_PALETTE.length]
        : baseColor
      const offset = idx * 4
      image.data[offset] = rgb[0]
      image.data[offset + 1] = rgb[1]
      image.data[offset + 2] = rgb[2]
      image.data[offset + 3] = alpha
    }
  }
  ctx.putImageData(image, 0, 0)
}

function buildUrl(targetIndex = props.index) {
  const params = new URLSearchParams({
    modality: props.modality,
    channel: String(props.channel),
    axis: props.axis,
    index: String(targetIndex),
  })
  const basePath = props.filePath
    ? '/api/files/slice'
    : props.task
      ? `/api/tasks/${props.task}/cases/${props.caseKey}/slice`
      : `/api/datasets/${props.dataset}/cases/${props.caseKey}/slice`
  if (props.filePath) params.set('path', props.filePath)
  if (props.task) params.set('source', props.source)
  if (props.sliceRevision > 0) params.set('v', String(props.sliceRevision))
  return `${basePath}?${params}`
}

async function loadMask() {
  const overlay = props.maskOverlay
  if (!overlay?.modality || overlay.modality === props.modality || !props.dataset || !props.caseKey ||
      !props.info?.modalities?.some(m => m.name === overlay.modality)) {
    maskValues.value = null
    await nextTick()
    drawMask()
    return
  }
  const version = ++maskVersion
  const params = new URLSearchParams({
    modality: overlay.modality,
    channel: '0',
    axis: props.axis,
    index: String(props.index),
  })
  const url = `/api/datasets/${props.dataset}/cases/${props.caseKey}/slice?${params}`
  try {
    const result = await fetchSharedSlice(url)
    if (version !== maskVersion) return
    maskDimensions.width = result.width
    maskDimensions.height = result.height
    maskValues.value = result.values
    await nextTick()
    drawMask()
  } catch {
    if (version !== maskVersion) return
    maskValues.value = null
    await nextTick()
    drawMask()
  }
}

async function load() {
  const version = ++requestVersion
  controller?.abort()
  controller = new AbortController()
  loading.value = true
  error.value = ''
  hovered.value = null
  const volumeKey = `${props.dataset}/${props.caseKey}/${props.task || ''}/${props.source || ''}/${props.filePath || ''}/${props.modality}/${props.channel}`
  try {
    const result = await fetchSlice(buildUrl(props.index), { signal: controller.signal })
    if (version !== requestVersion) return
    dimensions.width = result.width
    dimensions.height = result.height
    values.value = result.values
    dataExtent.min = result.dataMin
    dataExtent.max = result.dataMax
    if (lastVolume !== volumeKey) {
      defaults.lower = result.windowMin
      defaults.upper = result.windowMax
      lastVolume = volumeKey
      syncLocalDefaults()
    }
    emit('slice-data', {
      values: result.values,
      width: result.width,
      height: result.height,
      windowMin: result.windowMin,
      windowMax: result.windowMax,
      dataMin: result.dataMin,
      dataMax: result.dataMax,
    })
    await nextTick()
    draw()
    drawMask()
    const axisDim = { sagittal: 0, coronal: 1, axial: 2 }[props.axis]
    const maxSlice = (props.info?.shape?.[axisDim] ?? 1) - 1
    if (props.index + 1 <= maxSlice) prefetchSlice(buildUrl(props.index + 1))
    if (props.index - 1 >= 0) prefetchSlice(buildUrl(props.index - 1))
  } catch (failure) {
    if (failure.name !== 'AbortError' && version === requestVersion) {
      values.value = null
      error.value = failure.message
      emit('slice-data', null)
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
  if (!canvas.value) return null
  const rect = canvas.value.getBoundingClientRect()
  const x = Math.floor((event.clientX - rect.left) / rect.width * dimensions.width)
  const y = Math.floor((event.clientY - rect.top) / rect.height * dimensions.height)
  if (x < 0 || y < 0 || x >= dimensions.width || y >= dimensions.height) return null
  return { x, y }
}

function pointerDown(event) {
  if (event.target.closest('button')) return
  const activeVals = activeData.value.values
  if (!activeVals) return
  viewport.value.focus({ preventScroll: true })

  if ((event.button === 2 || (event.button === 0 && event.altKey)) && !props.disabledDisplay) {
    viewport.value.setPointerCapture(event.pointerId)
    wlDrag = { x: event.clientX, y: event.clientY, lower: effectiveLower.value, upper: effectiveUpper.value }
    wlHud.value = { width: wlDrag.upper - wlDrag.lower, level: (wlDrag.upper + wlDrag.lower) / 2 }
    dragging.value = true
    return
  }

  if (event.button !== 0) return
  viewport.value.setPointerCapture(event.pointerId)
  drag = { x: event.clientX, y: event.clientY, panX: props.pan.x, panY: props.pan.y, moved: false }
}

function pointerMove(event) {
  const position = canvas.value && pixel(event)
  const activeVals = activeData.value.values
  hovered.value = position && activeVals ? activeVals[position.y * dimensions.width + position.x] : null

  if (wlDrag) {
    const dx = event.clientX - wlDrag.x
    const dy = event.clientY - wlDrag.y
    const origWidth = Math.max(1e-6, wlDrag.upper - wlDrag.lower)
    const origLevel = (wlDrag.upper + wlDrag.lower) / 2
    const newWidth = Math.max(1e-6, origWidth * Math.exp(dx * 0.008))
    const newLevel = origLevel - dy * origWidth * 0.004
    applyDisplayPatch({ lower: newLevel - newWidth / 2, upper: newLevel + newWidth / 2 })
    wlHud.value = { width: newWidth, level: newLevel }
    return
  }

  if (!drag) return
  const dx = event.clientX - drag.x
  const dy = event.clientY - drag.y
  if (Math.hypot(dx, dy) > 3) { drag.moved = true; dragging.value = true }
  if (drag.moved) emit('pan', { x: drag.panX + dx, y: drag.panY + dy })
}

function pointerUp(event) {
  if (wlDrag) {
    cancelDrag()
    return
  }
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

watch(
  () => [props.dataset, props.caseKey, props.task, props.source, props.filePath, props.modality, props.channel, props.axis, props.index, props.sliceRevision],
  load,
  { immediate: true },
)
watch(
  () => [props.dataset, props.caseKey, props.modality, props.axis, props.index, props.maskOverlay?.modality],
  loadMask,
  { immediate: true },
)
watch(() => [props.maskOverlay?.mode, props.maskOverlay?.color, props.maskOverlay?.opacity], drawMask)
watch(
  [() => props.compareMode, () => props.syncedDisplay],
  ([nextMode, nextSynced], [prevMode, prevSynced]) => {
    if (!nextSynced && (nextMode !== prevMode || (prevSynced && nextMode !== 'raw'))) {
      syncLocalDefaults()
    }
  },
)
watch(() => [effectiveLower.value, effectiveUpper.value, effectiveMap.value, effectiveZeroBlack.value, activeData.value], draw)
function onBoundInput(which, rawValue) {
  const num = rawValue === '' ? NaN : Number(rawValue)
  displayBounds[which] = num
  if (Number.isFinite(displayBounds.lower) && Number.isFinite(displayBounds.upper) && displayBounds.lower < displayBounds.upper) {
    applyDisplayPatch({ lower: displayBounds.lower, upper: displayBounds.upper })
  }
}

watch([effectiveLower, effectiveUpper], ([low, up]) => {
  if (settings.value) {
    if (displayBounds.lower !== low) displayBounds.lower = low
    if (displayBounds.upper !== up) displayBounds.upper = up
  }
})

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
  <section class="image-pane" :class="{ 'pane-active': settings, 'disabled-view': disabledDisplay, 'is-maximized': maximized }" :data-modality="modality">
    <div class="pane-toolbar">
      <span v-if="label" class="pane-title" :title="label">{{ label }}</span>
      <select v-else :value="modality" @change="changeModality" :aria-label="`模态 ${modality}`" :title="modality" class="modality-select">
        <option v-for="item in info.modalities" :key="item.name" :value="item.name">{{ item.name }}</option>
      </select>
      <span v-if="groundTruth" class="gt-badge">GT</span>
      <span v-if="activeData.isBlink" class="blink-badge">GT 预览</span>
      <span v-if="status" class="pending-tag">{{ status }}</span>
      <select v-if="available?.channels > 1" :value="channel" @change="emit('update:channel', Number($event.target.value))" aria-label="IVIM b 值" class="channel-select">
        <option v-for="(_, i) in available.channels" :key="i" :value="i">{{ available.bvalues.length ? `b=${available.bvalues[i]}` : `通道 ${i + 1}` }}</option>
      </select>
      <span class="pane-value" :title="currentValue == null ? undefined : precision(currentValue)">{{ currentValue == null ? '—' : precision(currentValue) }}</span>
      <button type="button" class="icon-button pane-max-button" :aria-label="maximized ? '退出放大' : '放大此视窗'" :title="maximized ? '还原视窗 (Esc / 双击)' : '放大视窗 (双击)'" @click="emit('toggle-maximize')">
        <Minimize2 v-if="maximized" :size="14" /><Maximize2 v-else :size="14" />
      </button>
      <AnchoredPopover :label="`显示设置 · ${label || modality}`" panel-class="display-settings" @toggle="toggleSettings">
        <template #trigger="{ id, open }">
          <button type="button" class="icon-button pane-settings-button" :class="{ customized }" :aria-expanded="open" :aria-controls="open ? id : undefined" :aria-label="`${label || modality} 显示设置`" title="显示设置（右键拖拽可调窗宽窗位）" :disabled="!values || disabledDisplay">
            <SlidersHorizontal :size="15" />
          </button>
        </template>
        <div class="display-heading">
          <h2 :title="label || modality">显示设置 · {{ label || modality }}</h2>
          <button type="button" class="text-button" @click="resetDisplay">恢复默认</button>
        </div>
        <fieldset class="colormap-options">
          <legend>色图</legend>
          <button v-for="option in COLORMAPS" :key="option.value" type="button" :aria-pressed="effectiveMap === option.value" @click="applyDisplayPatch({ map: option.value })">
            <span :style="{ background: option.preview }"></span>{{ option.label }}
          </button>
        </fieldset>
        <label v-if="effectiveMap !== 'gray'" class="zero-black-toggle">
          <input type="checkbox" :checked="effectiveZeroBlack" @change="applyDisplayPatch({ zeroBlack: $event.target.checked })" />
          <span>零值背景置黑（去除伪彩底色）</span>
        </label>
        <div class="histogram-box">
          <canvas ref="histogramCanvas" width="228" height="44" class="histogram-canvas"></canvas>
          <div class="range-dual">
            <input type="range" :min="sliderRange.min" :max="sliderRange.max" :step="sliderRange.step" :value="effectiveLower" aria-label="下限滑块" @input="onSliderInput('lower', $event.target.value)" />
            <input type="range" :min="sliderRange.min" :max="sliderRange.max" :step="sliderRange.step" :value="effectiveUpper" aria-label="上限滑块" @input="onSliderInput('upper', $event.target.value)" />
          </div>
        </div>
        <div class="preset-row">
          <button type="button" @click="applyPreset('default')">P1–P99</button>
          <button type="button" @click="applyPreset('zero-p99')">0–P99</button>
          <button type="button" @click="applyPreset('minmax')">Min–Max</button>
          <button v-if="compareMode === 'diff' || effectiveMap === 'diverging'" type="button" @click="applyPreset('sym')">±对称</button>
        </div>
        <fieldset class="bounds-fields">
          <legend>显示范围（体素值）</legend>
          <label>下限<input :value="displayBounds.lower" type="number" step="any" :aria-invalid="invalidBounds" aria-label="显示下限" @input="onBoundInput('lower', $event.target.value)" /></label>
          <label>上限<input :value="displayBounds.upper" type="number" step="any" :aria-invalid="invalidBounds" aria-label="显示上限" @input="onBoundInput('upper', $event.target.value)" /></label>
          <p v-if="invalidBounds" role="status">下限须小于上限</p>
        </fieldset>
      </AnchoredPopover>
    </div>
    <div ref="viewport" class="viewport" tabindex="-1" :class="{ 'crosshair-on': crosshair, 'viewport-short': container.height < 160, dragging, 'wl-dragging': Boolean(wlHud) }" @wheel="wheel" @pointerdown="pointerDown" @pointermove="pointerMove" @pointerup="pointerUp" @pointercancel="cancelDrag" @pointerleave="hovered = null" @contextmenu.prevent @dblclick="emit('toggle-maximize')">
      <div v-if="error" role="alert" class="pane-state"><AlertCircle :size="22" /><strong v-if="error.includes('空间网格')">空间网格与参考影像不匹配</strong><span>{{ error }}</span><button @click.stop="load">重试</button></div>
      <div v-if="loading" class="loading-indicator" role="status"><LoaderCircle :size="15" class="spin" /><span>正在加载影像…</span></div>
      <div v-if="wlHud" class="wl-hud mono" role="status">W {{ precision(wlHud.width) }} · L {{ precision(wlHud.level) }}</div>
      <div v-show="!error" class="image-transform" :style="displaySize">
        <canvas ref="canvas" :width="dimensions.width" :height="dimensions.height" :class="{ pixelated }" :aria-label="`${modality} 切片`"></canvas>
        <canvas ref="maskCanvas" :width="dimensions.width" :height="dimensions.height" class="mask-canvas" :class="{ pixelated }"></canvas>
        <template v-if="crosshair && values">
          <div class="crossline-seg v-top" :style="{ left: `${cross.x}%`, height: `max(0px, calc(${cross.y}% - 5px))` }"></div>
          <div class="crossline-seg v-bottom" :style="{ left: `${cross.x}%`, top: `calc(${cross.y}% + 5px)` }"></div>
          <div class="crossline-seg h-left" :style="{ top: `${cross.y}%`, width: `max(0px, calc(${cross.x}% - 5px))` }"></div>
          <div class="crossline-seg h-right" :style="{ top: `${cross.y}%`, left: `calc(${cross.x}% + 5px)` }"></div>
        </template>
      </div>
      <span class="orientation left">{{ orientation.left }}</span><span class="orientation right">{{ orientation.right }}</span><span class="orientation top">{{ orientation.top }}</span><span class="orientation bottom">{{ orientation.bottom }}</span>
      <div v-if="showColorbar && activeData.values" class="colorbar-wrap"><span>{{ precision(effectiveUpper) }}</span><div class="colorbar" :style="colorbar"></div><span>{{ precision(effectiveLower) }}</span></div>
    </div>
  </section>
</template>
