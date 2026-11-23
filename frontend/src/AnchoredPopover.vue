<script setup>
import { nextTick, onMounted, onUnmounted, ref, useId } from 'vue'

const props = defineProps({ label: { type: String, required: true }, panelClass: String })
const emit = defineEmits(['toggle'])
const id = useId()
const trigger = ref(null)
const panel = ref(null)
const open = ref(false)

function position() {
  const element = panel.value
  if (!element) return
  const anchor = trigger.value.getBoundingClientRect()
  const { width, height } = element.getBoundingClientRect()
  const padding = 8
  const left = Math.max(padding, Math.min(anchor.right - width, document.documentElement.clientWidth - width - padding))
  const below = anchor.bottom + padding
  const above = anchor.top - height - padding
  const top = below + height <= window.innerHeight - padding ? below : Math.max(padding, above)
  Object.assign(element.style, { left: `${left}px`, top: `${top}px` })
}

async function toggle() {
  if (trigger.value.querySelector('button')?.disabled) return
  if (open.value) { close(true); return }
  document.dispatchEvent(new Event('close-viewer-popovers'))
  open.value = true
  emit('toggle', true)
  await nextTick()
  position()
  panel.value?.focus()
}

function close(restoreFocus = false) {
  if (!open.value) return
  open.value = false
  emit('toggle', false)
  if (restoreFocus) trigger.value.querySelector('button').focus()
}

function closeOnOutside(event) {
  if (open.value && !panel.value?.contains(event.target) && !trigger.value.contains(event.target)) close()
}

onMounted(() => {
  window.addEventListener('resize', position)
  window.addEventListener('scroll', position, true)
  document.addEventListener('pointerdown', closeOnOutside)
  document.addEventListener('close-viewer-popovers', closeAll)
})
onUnmounted(() => {
  window.removeEventListener('resize', position)
  window.removeEventListener('scroll', position, true)
  document.removeEventListener('pointerdown', closeOnOutside)
  document.removeEventListener('close-viewer-popovers', closeAll)
})

function closeAll() { close() }
</script>

<template>
  <span ref="trigger" class="popover-anchor" @click="toggle"><slot name="trigger" :id="id" :open="open" /></span>
  <Teleport to="body">
    <div v-if="open" :id="id" ref="panel" role="dialog" :aria-label="props.label" class="anchored-popover" :class="panelClass" tabindex="-1" @keydown.esc.stop="close(true)">
      <slot />
    </div>
  </Teleport>
</template>
