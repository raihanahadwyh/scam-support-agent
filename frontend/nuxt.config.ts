// The browser never sees an operator token: it is kept in an httpOnly cookie and added by the server-side proxy
// (server/api/ops/[...path].ts). AGENT_URL_FOR_DASHBOARD is where the agent runs, e.g. http://127.0.0.1:9000.
export default defineNuxtConfig({
  compatibilityDate: '2025-01-01',
  devtools: { enabled: false },
  css: ['~/assets/main.css'],
  runtimeConfig: {
    agentUrl: process.env.AGENT_URL_FOR_DASHBOARD || 'http://127.0.0.1:9000',
    cookieSecure: process.env.NODE_ENV === 'production' && process.env.DASHBOARD_INSECURE_COOKIE !== 'true',
  },
  app: { head: { title: 'SelamatPay agent - operations', meta: [{ name: 'robots', content: 'noindex' }] } },
  routeRules: { '/**': { headers: { 'X-Frame-Options': 'DENY', 'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff' } } },
})
