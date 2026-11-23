<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

defineProps({ label: String, panelClass: String, busy: Boolean })
const emit = defineEmits(['close'])
const dialog = ref(null)
let trigger = null

onMounted(() => {
  trigger = document.activeElement
  document.dispatchEvent(new Event('close-viewer-popovers'))
  dialog.value.showModal()
  dialog.value.focus()
})

onBeforeUnmount(() => {
  dialog.value.close()
  if (trigger?.isConnected) trigger.focus()
})
</script>

<template>
  <dialog ref="dialog" :aria-label="label" class="viewer-dialog" :class="panelClass" @cancel.prevent="!busy && emit('close')">
    <slot />
  </dialog>
</template>
