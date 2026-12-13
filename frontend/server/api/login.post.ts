// Checks the operator token with the agent (/ops/me) and keeps it in an httpOnly, SameSite=Strict cookie.
export default defineEventHandler(async (event) => {
  const body = await readBody<{ token?: string }>(event)
  const token = (body?.token || '').trim()
  if (token.length < 16 || token.length > 256) throw createError({ statusCode: 400, statusMessage: 'Enter your operator token' })
  const { agentUrl, cookieSecure } = useRuntimeConfig(event)
  let me: any
  try {
    me = await $fetch(`${agentUrl}/ops/me`, { headers: { 'X-Ops-Token': token } })
  } catch (e: any) {
    throw createError({ statusCode: e?.response?.status === 401 ? 401 : 502, statusMessage: e?.response?.status === 401 ? 'Token not recognised' : 'Agent not reachable' })
  }
  setCookie(event, COOKIE, token, { httpOnly: true, sameSite: 'strict', secure: !!cookieSecure, path: '/', maxAge: 8 * 3600 })
  return me
})
