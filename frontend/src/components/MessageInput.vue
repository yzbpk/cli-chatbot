<script setup>
import { ref } from 'vue'

const props = defineProps({
  disabled: { type: Boolean, default: false },
  sending: { type: Boolean, default: false },
  agent: { type: Boolean, default: false },
})

const emit = defineEmits(['send', 'stop', 'update:agent'])

const text = ref('')

function submit() {
  const value = text.value.trim()
  if (!value || props.disabled) return
  emit('send', value)
  text.value = ''
}
</script>

<template>
  <div class="composer">
    <textarea
      v-model="text"
      class="composer__input"
      rows="2"
      placeholder="输入消息，Enter 发送，Shift + Enter 换行"
      :disabled="disabled"
      @keydown.enter.exact.prevent="submit"
    ></textarea>

    <div class="composer__actions">
      <label class="switch" title="开启后调用 /agent，模型可以联网搜索">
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
