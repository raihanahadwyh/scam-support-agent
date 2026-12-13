<script setup lang="ts">
const role = useRole()
const route = useRoute()
const links = [
  { to: '/', label: 'Overview' }, { to: '/cases', label: 'Cases & replay' }, { to: '/audit', label: 'Audit' },
  { to: '/stages', label: 'Stages' }, { to: '/policy', label: 'Policy' }, { to: '/evaluation', label: 'Evaluation' },
]
async function logout() {
  await $fetch('/api/logout', { method: 'POST' })
  role.value = null
  await navigateTo('/login')
}
</script>

<template>
  <div class="shell">
    <header class="top">
      <div class="brand"><span class="dot" />SelamatPay agent <span class="muted">operations</span></div>
      <nav v-if="role">
        <NuxtLink v-for="l in links" :key="l.to" :to="l.to" :class="{ active: route.path === l.to || (l.to !== '/' && route.path.startsWith(l.to)) }">{{ l.label }}</NuxtLink>
      </nav>
      <div v-if="role" class="who"><span class="pill">{{ role.role.replaceAll('_', ' ') }}</span><button class="link" @click="logout">Sign out</button></div>
    </header>
    <main class="page"><slot /></main>
    <footer class="foot muted">Fictional company and data. The simulator's own screens remain the reference views; this dashboard is a read-mostly companion.</footer>
  </div>
</template>
