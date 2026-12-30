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

  // 最后一个分片可能停在多字节字符中间，结束时再 flush 一次
  const tail = decoder.decode()
  if (tail) onDelta(tail)
}

/**
 * Agent 轨迹的 SSE 请求。
 *
 * 后端按事件推送 step_start / step_end / answer_delta / done / error，
 * 前端可以实时渲染「正在搜索」「正在计算」以及逐字出现的最终回答。
 */
export async function streamAgent({ sessionId, message, signal, onEvent }) {
  let response
  try {
    response = await fetch(`${BASE}/agent/stream`, {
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
  let buffer = ''

  function consume(block) {
    for (const line of block.split('\n')) {
      if (!line.startsWith('data: ')) continue
      try {
        onEvent(JSON.parse(line.slice(6)))
      } catch {
        /* 忽略格式不完整的心跳或空行 */
      }
    }
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
    let index = buffer.indexOf('\n\n')
    while (index >= 0) {
      consume(buffer.slice(0, index))
      buffer = buffer.slice(index + 2)
      index = buffer.indexOf('\n\n')
    }
  }

  buffer += decoder.decode()
  if (buffer.trim()) consume(buffer)
}
