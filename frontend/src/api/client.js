/**
 * 统一请求封装。
 *
 * 开发态走 Vite 代理（/api → http://127.0.0.1:8000），
 * 生产态由 FastAPI 直接托管静态文件，接口与页面同源，因此 base 为空。
 */
const BASE = import.meta.env.VITE_API_BASE ?? (import.meta.env.DEV ? '/api' : '')

async function request(path, options = {}) {
  let response
  try {
    response = await fetch(`${BASE}${path}`, {
      ...options,
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    })
  } catch {
    throw new Error('网络连接失败，请确认后端服务已启动')
  }

  if (!response.ok) {
    let detail = ''
    try {
      detail = (await response.json()).detail
    } catch {
      detail = await response.text().catch(() => '')
    }
    const error = new Error(detail || `请求失败（HTTP ${response.status}）`)
    error.status = response.status
    throw error
  }

  return response.status === 204 ? null : response.json()
}

export const api = {
  listSessions: () => request('/sessions'),
  listMessages: (id, keyword = '') =>
    request(
      `/sessions/${encodeURIComponent(id)}/messages${
        keyword ? `?keyword=${encodeURIComponent(keyword)}` : ''
      }`,
    ),
  deleteSession: (id) => request(`/sessions/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  chat: (sessionId, message) =>
    request('/chat', {
      method: 'POST',
      body: JSON.stringify({ session_id: sessionId, message }),
    }),
  agent: (sessionId, message) =>
    request('/agent', {
      method: 'POST',
      body: JSON.stringify({ session_id: sessionId, message }),
    }),
}

export { BASE }
