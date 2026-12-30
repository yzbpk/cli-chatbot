import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { api } from '@/api/client'
import { streamAgent, streamChat } from '@/api/stream'

const TITLES_KEY = 'chatbot.session-titles'

function readTitles() {
  try {
    return JSON.parse(localStorage.getItem(TITLES_KEY) || '{}')
  } catch {
    return {}
  }
}

function writeTitles(titles) {
  try {
    localStorage.setItem(TITLES_KEY, JSON.stringify(titles))
  } catch {
    /* 隐私模式下 localStorage 可能不可用，忽略即可 */
  }
}

function shortId(id) {
  return id.length > 10 ? `${id.slice(0, 6)}…${id.slice(-4)}` : id
}

export const useChatStore = defineStore('chat', () => {
  const sessions = ref([])
  const activeId = ref('')
  const messages = ref([])
  const loading = ref(false)
  const sending = ref(false)
  const error = ref('')
  const notice = ref('')
  const steps = ref([])
  const sources = ref([])
  const traceId = ref('')
  const traceDuration = ref(0)
  const agentMode = ref(false)

  let controller = null

  const activeSession = computed(
    () => sessions.value.find((item) => item.id === activeId.value) || null,
  )

  function describe(id) {
    const titles = readTitles()
    return titles[id] || `会话 ${shortId(id)}`
  }

  function rememberTitle(id, text) {
    const titles = readTitles()
    if (titles[id]) return
    titles[id] = text.slice(0, 24) + (text.length > 24 ? '…' : '')
    writeTitles(titles)
    const session = sessions.value.find((item) => item.id === id)
    if (session) session.title = titles[id]
  }

  function clearAgentTrace() {
    steps.value = []
    sources.value = []
    traceId.value = ''
    traceDuration.value = 0
  }

  async function loadSessions() {
    try {
      const data = await api.listSessions()
      sessions.value = (data.sessions || []).map((id) => ({ id, title: describe(id) }))
    } catch (e) {
      error.value = e.message
    }
  }

  async function loadMessages(id) {
    activeId.value = id
    loading.value = true
    error.value = ''
    notice.value = ''
    clearAgentTrace()
    try {
      const data = await api.listMessages(id)
      messages.value = (data.messages || []).map((item) => ({
        role: item.role,
        content: item.content,
      }))
    } catch (e) {
      messages.value = []
      // 新会话在首次发消息前不存在，404 不算错误
      if (e.status !== 404) error.value = e.message
    } finally {
      loading.value = false
    }
  }

  function createSession() {
    const id = `web-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`
    sessions.value.unshift({ id, title: `会话 ${shortId(id)}` })
    activeId.value = id
    messages.value = []
    error.value = ''
    notice.value = ''
    clearAgentTrace()
    return id
  }

  async function removeSession(id) {
    try {
      await api.deleteSession(id)
    } catch (e) {
      if (e.status !== 404) {
        error.value = e.message
        return
      }
    }
    sessions.value = sessions.value.filter((item) => item.id !== id)
    if (activeId.value === id) {
      // 只清掉当前会话状态，让路由跳转到下一个会话时重新拉取消息。
      // 这里不能直接把 activeId 设成剩下的会话：那样路由 watcher 会认为
      // 「已经是这个会话了」而跳过加载，页面就会一直空白（消息其实还在库里）。
      activeId.value = ''
      messages.value = []
      notice.value = ''
      clearAgentTrace()
    }
  }

  function stop() {
    controller?.abort()
  }

  async function send(text) {
    const content = (text || '').trim()
    if (!content || sending.value) return

    if (!activeId.value) createSession()
    const id = activeId.value
    if (!sessions.value.some((item) => item.id === id)) {
      sessions.value.unshift({ id, title: `会话 ${shortId(id)}` })
    }

    rememberTitle(id, content)
    error.value = ''
    notice.value = ''
    clearAgentTrace()
    messages.value.push({ role: 'user', content })
    messages.value.push({ role: 'assistant', content: '' })
    const assistantIndex = messages.value.length - 1

    sending.value = true
    controller = new AbortController()

    try {
      if (agentMode.value) {
        let streamError = ''
        await streamAgent({
          sessionId: id,
          message: content,
          signal: controller.signal,
          onEvent: (event) => {
            if (event.event === 'step_start') {
              steps.value.push({ ...event.step, status: 'running', duration_ms: 0 })
            } else if (event.event === 'step_end') {
              const index = steps.value.findIndex(
                (item) => item.status === 'running' && item.tool === event.step.tool,
              )
              if (index >= 0) steps.value.splice(index, 1, event.step)
              else steps.value.push(event.step)
            } else if (event.event === 'answer_delta') {
              // 最终回答逐字到达：先追加，done 时再用完整文本校正
              messages.value[assistantIndex].content += event.delta || ''
            } else if (event.event === 'done') {
              messages.value[assistantIndex].content = (event.reply || '').trim()
              steps.value = event.steps || []
              sources.value = event.sources || []
              traceId.value = event.trace_id || ''
              traceDuration.value = event.duration_ms || 0
            } else if (event.event === 'error') {
              streamError = event.detail || '模型调用失败'
              const running = steps.value.find((item) => item.status === 'running')
              if (running) {
                running.status = 'error'
                running.detail = streamError
              }
            }
          },
        })
        if (streamError) throw new Error(streamError)
      } else {
        await streamChat({
          sessionId: id,
          message: content,
          signal: controller.signal,
          onDelta: (piece) => {
            messages.value[assistantIndex].content += piece
          },
        })
      }

      if (!messages.value[assistantIndex].content) {
        messages.value.splice(assistantIndex, 1)
        error.value = '模型没有返回内容，请重试'
      }
    } catch (e) {
      if (e.name === 'AbortError') {
        if (!messages.value[assistantIndex]?.content) messages.value.splice(assistantIndex, 1)
        steps.value.forEach((item) => {
          if (item.status === 'running') {
            item.status = 'error'
            item.detail = '已停止'
          }
        })
        notice.value = '已停止生成'
      } else {
        if (!messages.value[assistantIndex]?.content) messages.value.splice(assistantIndex, 1)
        notice.value = ''
        error.value = e.message
      }
    } finally {
      sending.value = false
      controller = null
    }
  }

  return {
    sessions,
    activeId,
    messages,
    loading,
    sending,
    error,
    notice,
    steps,
    sources,
    traceId,
    traceDuration,
    agentMode,
    activeSession,
    loadSessions,
    loadMessages,
    createSession,
    removeSession,
    send,
    stop,
  }
})
