<script setup>
import { ref } from 'vue'
import DatasetViewer from './DatasetViewer.vue'
import Comparison from './Comparison.vue'
const page = ref('review')
const settings = ref(false)
</script>
<template>
  <header class="mode-header"><strong>MRI Viewer</strong><nav aria-label="页面切换"><button :class="{ selected: page === 'review' }" @click="page = 'review'">数据集 review</button><button :class="{ selected: page === 'compare' }" @click="page = 'compare'">推理数据对比</button></nav><button v-if="page === 'compare'" class="mode-settings" @click="settings = true">⚙ 设置</button></header>
  <div v-show="page === 'review'" class="dataset-host"><DatasetViewer /></div>
  <Comparison v-show="page === 'compare'" v-model:settings="settings" />
</template>
