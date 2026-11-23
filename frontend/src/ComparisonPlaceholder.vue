<script setup>
import { FileX2, Save, SlidersHorizontal } from '@lucide/vue'

defineProps({ label: String, status: String, message: String, detail: String, pending: Boolean, groundTruth: Boolean, busy: Boolean })
defineEmits(['save'])
</script>

<template>
  <section class="image-pane placeholder-pane">
    <div class="pane-toolbar">
      <span class="pane-title" :title="label">{{ label }}</span>
      <span v-if="groundTruth" class="gt-badge">GT</span>
      <span v-if="status" class="pending-tag">{{ status }}</span>
      <span class="pane-value">—</span>
      <button type="button" class="icon-button pane-settings-button" aria-label="显示设置" disabled><SlidersHorizontal :size="15" /></button>
    </div>
    <div class="comparison-missing">
      <Save v-if="pending" :size="20" class="warning-text" /><FileX2 v-else :size="20" />
      <span>{{ message }}</span>
      <small v-if="detail" :title="detail">{{ detail }}</small>
      <button v-if="pending" type="button" :disabled="busy" @click="$emit('save')">保存配置</button>
    </div>
  </section>
</template>
