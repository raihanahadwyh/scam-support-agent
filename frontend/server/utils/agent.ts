import type { H3Event } from 'h3'

export const COOKIE = 'ops_session'

export async function agentFetch(event: H3Event, path: string, init: { method?: string; body?: unknown; query?: Record<string, any> } = {}) {
  const token = getCookie(event, COOKIE)
  if (!token) throw createError({ statusCode: 401, statusMessage: 'Not signed in' })
  const { agentUrl } = useRuntimeConfig(event)
  try {
    return await $fetch.raw(`${agentUrl}/ops/${path}`, {
      method: (init.method || 'GET') as any, body: init.body as any, query: init.query,
      headers: { 'X-Ops-Token': token }, responseType: 'text',
    })
  } catch (e: any) {
    const status = e?.response?.status || 502
    let message = 'The agent is not reachable'
    try { message = JSON.parse(e?.response?._data || '{}').error || message } catch { /* keep default */ }
    throw createError({ statusCode: status, statusMessage: message })
  }
}
