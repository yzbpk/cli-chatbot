<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AgentSteps from '@/components/AgentSteps.vue'
import MessageInput from '@/components/MessageInput.vue'
import MessageList from '@/components/MessageList.vue'
import SessionList from '@/components/SessionList.vue'
import { useChatStore } from '@/stores/chat'

const route = useRoute()
const router = useRouter()
const chat = useChatStore()
const ready = ref(false)

// Agent 模式要等完整循环结束才返回，明确告知用户模型正在思考/搜索
const pendingText = computed(() => {
  if (!chat.sending) return '正在输入…'
  return chat.agentMode ? '正在思考 / 调用工具…' : '正在生成回复…'
})

async function ensureRoute() {
  const id = route.params.sessionId
  if (id) {
    if (id !== chat.activeId) await chat.loadMessages(id)
    return
  }
  if (chat.sessions.length) {
    await router.replace({ name: 'chat', params: { sessionId: chat.sessions[0].id } })
    return
  }
  const created = chat.createSession()
  await router.replace({ name: 'chat', params: { sessionId: created } })
}

onMounted(async () => {
  await chat.loadSessions()
  ready.value = true
  await ensureRoute()
})

watch(
  () => route.params.sessionId,
  async (id) => {
    if (!ready.value) return
    if (!id) {
      await ensureRoute()
      return
    }
    // 消息为空时也重新拉一次：删除会话后会出现「路由已指向某会话但内容为空」的情况
    if (id !== chat.activeId || !chat.messages.length) await chat.loadMessages(id)
  },
)

function selectSession(id) {
  router.push({ name: 'chat', params: { sessionId: id } })
}

async function createSession() {
  const id = chat.createSession()
  await router.push({ name: 'chat', params: { sessionId: id } })
}

async function deleteSession(id) {
  // 删的不是当前会话：列表少一项即可，不要跳转，也不影响正在看的消息
  const wasActive = id === chat.activeId
  await chat.removeSession(id)
  if (!wasActive) return

  const next = chat.sessions[0]?.id
  if (next) {
    await router.replace({ name: 'chat', params: { sessionId: next } })
  } else {
    const created = chat.createSession()
    await router.replace({ name: 'chat', params: { sessionId: created } })
  }
}

async function onSend(text) {
  await chat.send(text)
}
</script>

<template>
  <div class="chat">
    <SessionList
      :sessions="chat.sessions"
      :active-id="chat.activeId"
      @select="selectSession"
      @create="createSession"
      @delete="deleteSession"
    />

    <main class="chat__main">
      <header class="chat__head">
        <div>
          <h1 class="chat__title">智能式 AI 对话机器人</h1>
          <p class="chat__sub">
            {{ chat.activeSession?.title || '新会话' }}
            <span v-if="chat.activeId">· {{ chat.activeId }}</span>
          </p>
        </div>
        <div class="chat__head-actions">
          <span class="badge" :class="{ 'badge--agent': chat.agentMode }">
            {{ chat.agentMode ? 'Agent 模式' : '普通模式' }}
          </span>
          <a class="chat__docs" href="/docs" target="_blank" rel="noopener">接口文档</a>
        </div>
      </header>

      <MessageList
        :messages="chat.messages"
        :loading="chat.loading"
        :pending-text="pendingText"
      />

      <p v-if="chat.notice" class="notice">{{ chat.notice }}</p>
      <p v-if="chat.error" class="alert">{{ chat.error }}</p>

      <AgentSteps
        :steps="chat.steps"
        :sources="chat.sources"
        :trace-id="chat.traceId"
        :duration-ms="chat.traceDuration"
      />

      <MessageInput
        :disabled="chat.sending"
        :sending="chat.sending"
        :agent="chat.agentMode"
        @update:agent="chat.agentMode = $event"
        @send="onSend"
        @stop="chat.stop"
      />
    </main>
  </div>
</template>
