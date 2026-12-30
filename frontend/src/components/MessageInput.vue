<script setup>
import { ref } from 'vue'

const props = defineProps({
  disabled: { type: Boolean, default: false },
  sending: { type: Boolean, default: false },
  agent: { type: Boolean, default: false },
})

const emit = defineEmits(['send', 'stop', 'update:agent'])

const text = ref('')
const hint = ref('')
const inputEl = ref(null)

function submit() {
  if (props.disabled) return
  const value = text.value.trim()
  if (!value) {
    hint.value = '请先输入问题再发送'
    inputEl.value?.focus()
    return
  }
  hint.value = ''
  emit('send', value)
  text.value = ''
}

function onInput() {
  if (hint.value) hint.value = ''
}
</script>

<template>
  <div class="composer">
    <textarea
      ref="inputEl"
      v-model="text"
      class="composer__input"
      rows="2"
      placeholder="输入消息，Enter 发送，Shift + Enter 换行"
      :disabled="disabled"
      @input="onInput"
      @keydown.enter.exact.prevent="submit"
    ></textarea>

    <p v-if="hint" class="composer__hint">{{ hint }}</p>

    <div class="composer__actions">
      <label class="switch" title="开启后调用 /agent/stream，模型可以搜索、计算或查项目知识库">
        <input
          type="checkbox"
          :checked="agent"
          @change="emit('update:agent', $event.target.checked)"
        />
        <span>Agent 模式</span>
      </label>

      <button v-if="sending" type="button" class="btn btn--danger" @click="emit('stop')">
        停止
      </button>
      <button v-else type="button" class="btn btn--primary" :disabled="disabled" @click="submit">
        发送
      </button>
    </div>
  </div>
</template>
