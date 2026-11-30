<script setup>
import { nextTick, onMounted, ref } from 'vue'
import { AlertCircle, LoaderCircle, Lock, Scan } from '@lucide/vue'

const props = defineProps({ mode: { type: String, required: true } })
const emit = defineEmits(['authenticated'])

const username = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)
const userInput = ref(null)
const passwordInput = ref(null)

async function submit() {
  if (busy.value) return
  if (props.mode === 'users' && !username.value.trim()) {
    error.value = '请输入用户名'
    return
  }
  if (!password.value) {
    error.value = '请输入密码'
    return
  }
  busy.value = true
  error.value = ''
  try {
    const response = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: username.value.trim(), password: password.value }),
    })
    const body = await response.json().catch(() => ({}))
    if (!response.ok) throw new Error(body.detail || '登录失败')
    password.value = ''
    emit('authenticated', body)
  } catch (failure) {
    error.value = failure.message
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  await nextTick()
  if (props.mode === 'users') userInput.value?.focus()
  else passwordInput.value?.focus()
})
</script>

<template>
  <main class="login-shell">
    <form class="login-card" @submit.prevent="submit">
      <div class="login-brand">
        <span class="login-icon"><Scan :size="22" /></span>
        <div>
          <h1>MRI Viewer</h1>
          <p>NIfTI 多模态阅片与推理对比工作台</p>
        </div>
      </div>

      <div v-if="error" class="login-error" role="alert">
        <AlertCircle :size="15" /><span>{{ error }}</span>
      </div>

      <div class="form-stack">
        <label v-if="mode === 'users'" class="field">
          用户名
          <input ref="userInput" v-model="username" type="text" autocomplete="username" placeholder="输入用户名" :disabled="busy" required />
        </label>
        <label class="field">
          {{ mode === 'users' ? '密码' : '访问密码' }}
          <input ref="passwordInput" v-model="password" type="password" autocomplete="current-password" placeholder="输入密码" :disabled="busy" required />
        </label>
      </div>

      <button type="submit" class="primary-button login-submit" :disabled="busy">
        <LoaderCircle v-if="busy" :size="15" class="spin" />
        <Lock v-else :size="15" />
        <span>{{ busy ? '正在验证…' : '登录工作台' }}</span>
      </button>
    </form>
  </main>
</template>
