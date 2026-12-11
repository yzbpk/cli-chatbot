<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import DOMPurify from 'dompurify'
import { marked } from 'marked'

const props = defineProps({
  message: { type: Object, required: true },
  typing: { type: String, default: '正在输入…' },
})

const copied = ref(false)
let timer = null

const isAssistant = computed(() => props.message.role === 'assistant')

// 模型输出可能是 Markdown，先渲染再清洗，避免把不可信 HTML 注入页面
const rendered = computed(() => {
  if (!isAssistant.value || !props.message.content) return ''
  const html = marked.parse(props.message.content, { gfm: true, breaks: true })
  return DOMPurify.sanitize(html)
})

async function copy() {
  try {
    await navigator.clipboard.writeText(props.message.content)
    copied.value = true
    clearTimeout(timer)
    timer = setTimeout(() => {
      copied.value = false
    }, 1500)
  } catch {
    copied.value = false
  }
}

onBeforeUnmount(() => clearTimeout(timer))
</script>

<template>
  <div class="message" :class="`message--${message.role}`">
    <span class="message__role">{{ message.role === 'user' ? '我' : '助手' }}</span>
    <div class="message__row">
      <div class="message__bubble">
        <template v-if="message.content">
          <div v-if="isAssistant" class="message__markdown" v-html="rendered"></div>
          <span v-else>{{ message.content }}</span>
        </template>
        <span v-else class="message__typing">{{ typing }}</span>
      </div>
      <button
        v-if="isAssistant && message.content"
        type="button"
        class="message__copy"
        @click="copy"
      >
        {{ copied ? '已复制' : '复制' }}
      </button>
    </div>
  </div>
</template>
