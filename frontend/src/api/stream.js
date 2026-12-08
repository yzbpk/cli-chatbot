import { BASE } from './client'

/**
 * 普通聊天的流式请求。
 *
 * 后端返回 text/plain 的增量文本，这里边读边回调，
 * 支持通过 AbortController 中途停止。
 */
export async function streamChat({ sessionId, message, signal, onDelta }) {
  let response
  try {
    response = await fetch(`${BASE}/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionId, message }),
      signal,
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new Error('网络连接失败，请确认后端服务已启动')
  }

  if (!response.ok || !response.body) {
    let detail = ''
    try {
      detail = (await response.json()).detail
    } catch {
      detail = ''
    }
    throw new Error(detail || `请求失败（HTTP ${response.status}）`)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    const piece = decoder.decode(value, { stream: true })
    if (piece) onDelta(piece)
  }
}
