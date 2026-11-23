<script setup>
import { nextTick, ref } from 'vue'
import { FileSearch, Search, X } from '@lucide/vue'

const props = defineProps({ entries: Array, selected: String, busy: Boolean })
const query = defineModel('query', { type: String })
const emit = defineEmits(['select'])
const list = ref(null)
const search = ref(null)

function clearSearch() {
  query.value = ''
  search.value.focus()
}

async function moveSelection(event) {
  if (!['ArrowUp', 'ArrowDown'].includes(event.key) || !props.entries.length) return
  event.preventDefault()
  event.stopPropagation()
  const current = props.entries.findIndex(entry => entry.key === props.selected)
  const next = Math.min(props.entries.length - 1, Math.max(0, current + (event.key === 'ArrowUp' ? -1 : 1)))
  emit('select', props.entries[next].key)
  await nextTick()
  const row = list.value.querySelectorAll('.case-button')[next]
  row?.focus({ preventScroll: true })
  row?.scrollIntoView({ block: 'nearest' })
}
</script>

<template>
  <aside class="sidebar" aria-label="病例栏">
    <div class="case-filters">
      <div class="search-box">
        <Search :size="14" aria-hidden="true" />
        <input ref="search" v-model="query" type="text" placeholder="搜索病例编号" aria-label="搜索病例编号" />
        <button v-if="query" type="button" class="icon-button" aria-label="清空搜索" title="清空搜索" @click="clearSearch"><X :size="14" /></button>
      </div>
      <slot name="filter" />
      <div class="case-stats"><slot name="stats" /></div>
    </div>
    <div ref="list" class="case-list" @keydown="moveSelection">
      <template v-if="busy && !entries.length"><div v-for="number in 5" :key="number" class="skeleton-row"></div></template>
      <button v-for="entry in entries" :key="entry.key" type="button" class="case-button" :aria-current="entry.key === selected ? 'true' : undefined" @click="emit('select', entry.key)">
        <span class="case-name" :title="entry.case_id">{{ entry.case_id }}</span>
        <slot name="entry" :entry="entry" />
      </button>
      <div v-if="!busy && !entries.length" class="case-empty">
        <FileSearch :size="24" />
        <template v-if="query.trim()"><span>未找到编号匹配的病例</span><button type="button" @click="clearSearch">清空搜索</button></template>
        <slot v-else name="empty" />
      </div>
    </div>
  </aside>
</template>
