<script setup>
import { computed, nextTick, ref, useId } from 'vue'
import { ArrowDown, ArrowUp, ChevronDown, Pencil, Trash2 } from '@lucide/vue'
import DirectoryField from './DirectoryField.vue'

const props = defineProps({
  source: Object,
  entries: Array,
  caseId: String,
  enabled: Boolean,
  match: String,
  busy: Boolean,
  removing: Boolean,
  highlighted: Boolean,
  canMoveUp: Boolean,
  canMoveDown: Boolean,
  readOnly: Boolean,
})
const emit = defineEmits(['enable', 'match', 'edit', 'browse', 'remove', 'move'])
const expanded = ref(false)
const confirmRemove = ref(false)
const matchSelect = ref(null)
const editButton = ref(null)
const deleteButton = ref(null)
const statusButton = ref(null)
const name = ref(null)
const id = useId()
const matched = computed(() => props.entries?.find(entry => entry.key === props.match))
const status = computed(() => {
  if (!props.entries) return '未读取'
  if (!props.caseId) return '未选择病例'
  if (!matched.value) return '缺失当前病例'
  return matched.value.case_id === props.caseId ? '当前病例已匹配' : '已手动对应'
})

async function openMatch() {
  if (props.readOnly) return
  expanded.value = true
  await nextTick()
  if (!matchSelect.value?.disabled) matchSelect.value?.focus()
}

async function toggleEditor() {
  expanded.value = !expanded.value
  await nextTick()
  if (expanded.value) name.value?.focus()
  else editButton.value?.focus()
}

async function toggleRemoval() {
  confirmRemove.value = !confirmRemove.value
  await nextTick()
  ;(confirmRemove.value ? statusButton.value : deleteButton.value)?.focus()
}
</script>

<template>
  <section class="source-config" :class="{ 'newly-added': highlighted }">
    <div class="method-heading">
      <button type="button" class="method-switch" role="switch" :aria-checked="enabled" :aria-label="`启用方法 ${source.name}`" :title="enabled ? '停用该方法' : '启用该方法'" :disabled="busy || readOnly" @click="emit('enable', !enabled)"></button>
      <strong class="method-name" :class="{ muted: !enabled }" :title="source.name">{{ source.name }}</strong>
      <template v-if="readOnly">
        <span class="status-tag">只读</span>
      </template>
      <template v-else-if="confirmRemove">
        <span class="remove-question">确认删除？</span>
        <button ref="statusButton" type="button" :disabled="busy" @click="toggleRemoval">取消</button>
        <button type="button" class="danger-button" :disabled="busy" @click="emit('remove')">{{ removing ? '删除中…' : '确认删除' }}</button>
      </template>
      <template v-else>
        <button v-if="enabled" type="button" class="icon-button" aria-label="上移方法" title="上移（靠前显示）" :disabled="busy || !canMoveUp" @click="emit('move', -1)"><ArrowUp :size="14" /></button>
        <button v-if="enabled" type="button" class="icon-button" aria-label="下移方法" title="下移（靠后显示）" :disabled="busy || !canMoveDown" @click="emit('move', 1)"><ArrowDown :size="14" /></button>
        <button ref="editButton" type="button" class="icon-button" :aria-expanded="expanded" :aria-controls="expanded ? id : undefined" aria-label="编辑方法" title="编辑方法" :disabled="busy" @click="toggleEditor"><Pencil :size="15" /></button>
        <button ref="deleteButton" type="button" class="icon-button danger-text" aria-label="删除方法" title="删除方法" :disabled="busy" @click="toggleRemoval"><Trash2 :size="15" /></button>
      </template>
    </div>
    <div class="method-status">
      <span class="mono">已扫描 {{ entries?.length ?? 0 }} 例</span>
      <button type="button" class="status-tag" :class="{ 'status-complete': matched, 'status-partial': caseId && entries && !matched }" :disabled="busy || readOnly" @click="openMatch">{{ status }}<ChevronDown v-if="!readOnly" :size="10" /></button>
    </div>
    <div v-if="expanded && !readOnly" :id="id" class="form-stack method-editor">
      <label class="field">
        <span class="field-heading">当前病例对应 <small v-if="caseId" :title="caseId">参考：{{ caseId }}</small></span>
        <select ref="matchSelect" class="mono" aria-label="当前病例对应" :value="match ?? ''" :disabled="busy || !caseId || !entries?.length" @change="emit('match', $event.target.value)">
          <option value="">{{ !caseId ? '请先选择病例' : entries?.length ? '无对应（不显示）' : '该方法暂无可对应病例' }}</option>
          <option v-for="entry in entries ?? []" :key="entry.key" :value="entry.key">{{ entry.key }}</option>
        </select>
      </label>
      <fieldset class="form-stack" :disabled="busy">
        <label class="field">方法名称<input ref="name" :value="source.name" placeholder="输入方法显示名称" @input="emit('edit', 'name', $event.target.value)" /></label>
        <DirectoryField :model-value="source.root" @update:model-value="emit('edit', 'root', $event)" @browse="emit('browse')" />
      </fieldset>
      <div class="form-actions"><button type="button" @click="toggleEditor">收起</button></div>
    </div>
  </section>
</template>
