// Server-side proxy to the agent's role-checked operator API. Only /ops/* paths are reachable; the agent enforces roles.
const ALLOWED = /^(me|metrics|stages|policy|cases|evaluation|audit\/verify|audit\/export|replay\/[A-Za-z0-9_-]+|stages\/A-0[3-8]\/override|kill_switch|kill_switch\/release)$/

export default defineEventHandler(async (event) => {
  const path = (getRouterParam(event, 'path') || '').replace(/^\/+/, '')
  if (!ALLOWED.test(path)) throw createError({ statusCode: 404, statusMessage: 'Unknown operator path' })
  const method = event.method
  const body = ['POST', 'PUT'].includes(method) ? await readBody(event) : undefined
  const res = await agentFetch(event, path, { method, body, query: getQuery(event) })
  const type = res.headers.get('content-type') || 'application/json'
  setHeader(event, 'Content-Type', type)
  setHeader(event, 'Cache-Control', 'no-store')
  return res._data
})
