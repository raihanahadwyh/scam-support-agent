<script setup lang="ts">
const token = ref('')
const error = ref('')
const busy = ref(false)
const role = useRole()
async function submit() {
  busy.value = true; error.value = ''
  try {
    role.value = await $fetch('/api/login', { method: 'POST', body: { token: token.value } }) as any
    token.value = ''
    await navigateTo('/')
  } catch (e: any) {
    error.value = e?.statusMessage || e?.data?.statusMessage || 'Sign-in failed'
  } finally { busy.value = false }
}
</script>

<template>
  <div class="card" style="max-width:460px;margin:60px auto">
    <h1>Sign in</h1>
    <p class="sub">Use your personal operator token. Your role (fraud analyst, compliance, operations manager, Chief Compliance Officer) decides what you can see and change.</p>
    <div v-if="error" class="notice bad">{{ error }}</div>
    <form class="row" @submit.prevent="submit">
      <input v-model="token" type="password" autocomplete="off" placeholder="Operator token" style="flex:1" />
      <button class="primary" :disabled="busy || token.length < 16">Sign in</button>
    </form>
  </div>
</template>
