<script setup>
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'

import { useChatStore } from '@/stores/chat'

const router = useRouter()
const chat = useChatStore()

onMounted(() => {
  chat.loadSessions()
})

function openSession(id) {
  router.push({ name: 'chat', params: { sessionId: id } })
}

async function createSession() {
  const id = chat.createSession()
  await router.push({ name: 'chat', params: { sessionId: id } })
}

async function removeSession(id) {
  if (window.confirm('删除后该会话的所有消息都会消失，确定删除？')) {
    await chat.removeSession(id)
  }
}
</script>

<template>
  <section class="page">
    <header class="page__head">
      <div>
        <h1>会话管理</h1>
        <p>查看全部历史会话，也可以新建或删除。删除操作不可撤销。</p>
      </div>
      <button type="button" class="btn btn--primary" @click="createSession">新建会话</button>
    </header>

    <p v-if="chat.error" class="alert">{{ chat.error }}</p>

    <p v-if="!chat.sessions.length" class="page__empty">
      还没有任何会话，点右上角「新建会话」开始第一次对话。
    </p>

    <ul v-else class="session-cards">
      <li v-for="item in chat.sessions" :key="item.id" class="session-card">
        <div>
          <h2>{{ item.title }}</h2>
          <p class="session-card__id">{{ item.id }}</p>
        </div>
        <div class="session-card__actions">
          <button type="button" class="btn btn--ghost" @click="openSession(item.id)">
            打开
          </button>
          <button type="button" class="btn btn--danger" @click="removeSession(item.id)">
            删除
          </button>
        </div>
      </li>
    </ul>
  </section>
</template>
