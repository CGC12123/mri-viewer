<script setup>
import { computed } from 'vue'
import { ChevronLeft, ChevronRight, Grid3x3, Keyboard } from '@lucide/vue'
import AnchoredPopover from './AnchoredPopover.vue'

const props = defineProps({
  ready: Boolean,
  maximum: Number,
  zoom: Number,
  cursor: Object,
  spacing: Array,
  showInterpolation: { type: Boolean, default: true },
})
const slice = defineModel({ type: Number })
const pixelated = defineModel('pixelated', { type: Boolean, default: false })
defineEmits(['step', 'reset'])

const spacingText = computed(() => {
  if (!props.spacing?.length) return ''
  return `${props.spacing.slice(0, 3).map(v => Number(v).toFixed(1)).join('×')} mm`
})
</script>

<template>
  <footer class="slice-bar">
    <div class="slice-steps">
      <button type="button" class="icon-button" aria-label="上一层" title="上一层 (← / ↓ / 滚轮)" :disabled="!ready || slice === 0" @click="$emit('step', -1)"><ChevronLeft :size="18" /></button>
      <div class="slice-label">切片 <strong>{{ ready ? slice + 1 : '—' }}</strong><span>/ {{ ready ? maximum + 1 : '—' }}</span></div>
      <button type="button" class="icon-button" aria-label="下一层" title="下一层 (→ / ↑ / 滚轮)" :disabled="!ready || slice === maximum" @click="$emit('step', 1)"><ChevronRight :size="18" /></button>
    </div>
    <input aria-label="切片位置" class="slice-slider" type="range" min="0" :max="maximum" :value="slice" :disabled="!ready" :style="{ '--slice-progress': `${maximum ? slice / maximum * 100 : 0}%` }" @input="slice = Number($event.target.value)" />
    <div v-if="ready && cursor" class="coord-readout mono" :title="spacingText ? `体素坐标 · 间距 ${spacingText}` : '体素坐标'">
      <span>({{ cursor.x }}, {{ cursor.y }}, {{ cursor.z }})</span>
      <small v-if="spacingText">{{ spacingText }}</small>
    </div>
    <button v-if="showInterpolation" type="button" class="tool-button interp-button" :aria-pressed="pixelated" :disabled="!ready" title="切换像素渲染（锐利最近邻 / 平滑插值）" @click="pixelated = !pixelated">
      <Grid3x3 :size="14" /><span>{{ pixelated ? '锐利' : '平滑' }}</span>
    </button>
    <button type="button" class="zoom-value" :class="{ 'zoom-changed': zoom !== 1 }" title="点击重置缩放与平移 (0)" :disabled="!ready" @click="$emit('reset')">{{ `缩放 ${Math.round(zoom * 100)}%` }}</button>
    <AnchoredPopover label="操作说明" panel-class="shortcut-popover">
      <template #trigger="{ id, open }"><button type="button" class="icon-button" :aria-controls="open ? id : undefined" :aria-expanded="open" aria-label="操作说明" title="操作说明"><Keyboard :size="17" /></button></template>
      <h2>操作说明</h2>
      <ul>
        <li><kbd>← / ↓</kbd><span>上一层切片</span></li>
        <li><kbd>→ / ↑</kbd><span>下一层切片</span></li>
        <li><kbd>鼠标滚轮</kbd><span>切换切片</span></li>
        <li><kbd>右键 / Alt+拖拽</kbd><span>实时调节窗宽窗位</span></li>
        <li><kbd>双击视窗</kbd><span>放大 / 还原单个视窗</span></li>
        <li><kbd>Space (按住)</kbd><span>对比页闪切显示 GT</span></li>
        <li><kbd>[ / ]</kbd><span>上一例 / 下一例</span></li>
        <li><kbd>+ / −</kbd><span>放大 / 缩小视图</span></li>
        <li><kbd>Ctrl / ⌘ + 滚轮</kbd><span>缩放视图</span></li>
        <li><kbd>0</kbd><span>重置缩放与平移</span></li>
        <li><kbd>左键点击 / 拖拽</kbd><span>十字定位 / 平移视图</span></li>
      </ul>
    </AnchoredPopover>
  </footer>
</template>
