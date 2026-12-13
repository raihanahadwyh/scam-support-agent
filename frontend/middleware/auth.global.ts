export default defineNuxtRouteMiddleware(async (to) => {
  if (to.path === '/login') return
  const role = useRole()
  if (!role.value) {
    try {
      const headers = import.meta.server ? useRequestHeaders(['cookie']) : undefined
      role.value = JSON.parse(await $fetch<string>('/api/ops/me', { headers, responseType: 'text' as any }))
    } catch {
      return navigateTo('/login')
    }
  }
})
