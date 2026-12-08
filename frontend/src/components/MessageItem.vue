<script setup>
defineProps({
  message: { type: Object, required: true },
  typing: { type: String, default: '正在输入…' },
})
</script>

<template>
  <div class="message" :class="`message--${message.role}`">
    <span class="message__role">{{ message.role === 'user' ? '我' : '助手' }}</span>
    <div class="message__bubble">
      <span v-if="message.content">{{ message.content }}</span>
      <span v-else class="message__typing">{{ typing }}</span>
    </div>
  </div>
</template>
