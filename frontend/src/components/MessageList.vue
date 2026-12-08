<script setup>
import { nextTick, ref, watch } from 'vue'

import MessageItem from './MessageItem.vue'

const props = defineProps({
  messages: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  pendingText: { type: String, default: '正在输入…' },
})

const box = ref(null)

watch(
  () => [props.messages.length, props.messages.at(-1)?.content],
  async () => {
    await nextTick()
    if (box.value) box.value.scrollTop = box.value.scrollHeight
  },
)
</script>

<template>
  <div ref="box" class="message-list">
    <p v-if="loading" class="message-list__hint">正在加载历史消息…</p>
    <p v-else-if="!messages.length" class="message-list__hint">
      输入一个问题开始对话；开启「Agent 模式」后模型可以联网搜索。
    </p>

    <MessageItem
      v-for="(item, index) in messages"
      :key="index"
      :message="item"
      :typing="pendingText"
    />
  </div>
</template>
