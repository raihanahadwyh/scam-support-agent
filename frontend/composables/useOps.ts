// Client helpers. Every call goes to this dashboard's own server (/api/ops/...), which adds the operator token.
export const useRole = () => useState<{ role: string; can: Record<string, boolean> } | null>('role', () => null)

export async function ops<T = any>(path: string, opts: { method?: 'GET' | 'POST'; body?: any; query?: Record<string, any> } = {}): Promise<T> {
  // useRequestFetch forwards the session cookie when the page is rendered on the server
  const request = import.meta.server ? useRequestFetch() : $fetch
  const raw = await request<string>(`/api/ops/${path}`, { method: opts.method || 'GET', body: opts.body, query: opts.query, responseType: 'text' as any })
  try { return JSON.parse(raw as any) as T } catch { return raw as any as T }
}

export function fmtPct(v: number | null | undefined) {
  return v === null || v === undefined ? '-' : `${(v * 100).toFixed(1)}%`
}
