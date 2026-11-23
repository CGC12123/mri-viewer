<script setup>
const value = defineModel({ type: String })
defineProps({ placeholder: String })
defineEmits(['browse'])
</script>

<template>
  <div class="directory-input-field">
    <label>服务器目录<input v-model="value" class="mono" :title="value" :placeholder="placeholder" /></label>
    <button type="button" @click="$emit('browse')">选择目录</button>
  </div>
</template>
