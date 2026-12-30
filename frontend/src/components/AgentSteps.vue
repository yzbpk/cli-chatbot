<script setup>
import { ref } from 'vue'

const props = defineProps({
  steps: { type: Array, default: () => [] },
  sources: { type: Array, default: () => [] },
  traceId: { type: String, default: '' },
  durationMs: { type: Number, default: 0 },
})

const copied = ref(false)

const LABELS = {
  search: '联网搜索',
  calculator: '计算器',
  notes: '项目知识库',
  unknown: '未知工具',
}

function label(step) {
  return LABELS[step.type] || step.tool || '工具'
}

function isExternal(url) {
  return /^https?:\/\//.test(url || '')
}

function seconds(value) {
  return `${(value / 1000).toFixed(2)} s`
}

async function copyTrace() {
  const payload = {
    trace_id: props.traceId,
    duration_ms: props.durationMs,
    steps: props.steps,
    sources: props.sources,
  }
  try {
    await navigator.clipboard.writeText(JSON.stringify(payload, null, 2))
    copied.value = true
    setTimeout(() => {
      copied.value = false
    }, 1500)
  } catch {
    copied.value = false
  }
}
</script>

<template>
  <section v-if="steps.length || sources.length" class="agent-trace" aria-live="polite">
    <header class="agent-trace__head">
      <span class="agent-trace__title">Agent 执行轨迹</span>
      <span class="agent-trace__meta">
        {{ steps.length }} 步
        <template v-if="durationMs"> · {{ seconds(durationMs) }}</template>
        <template v-if="traceId"> · {{ traceId }}</template>
      </span>
      <button type="button" class="agent-trace__copy" @click="copyTrace">
        {{ copied ? '已复制' : '复制轨迹' }}
      </button>
    </header>

    <ol v-if="steps.length" class="agent-trace__steps">
      <li v-for="(step, index) in steps" :key="`${step.tool}-${index}`" class="agent-trace__item">
        <span class="agent-trace__dot" :class="`is-${step.status || 'ok'}`"></span>
        <div class="agent-trace__body">
          <div class="agent-trace__line">
            <strong>{{ label(step) }}</strong>
            <span class="agent-trace__query">{{ step.query || '—' }}</span>
            <span v-if="step.status === 'running'" class="agent-trace__running">进行中…</span>
            <span v-else class="agent-trace__time">{{ step.duration_ms || 0 }} ms</span>
          </div>
          <p
            v-if="step.detail"
            class="agent-trace__detail"
            :class="{ 'is-error': step.status === 'error' }"
          >
            {{ step.detail }}
          </p>
        </div>
      </li>
    </ol>

    <div v-if="sources.length" class="agent-trace__sources">
      <span class="agent-trace__label">来源</span>
      <template v-for="source in sources" :key="source.url">
        <a
          v-if="isExternal(source.url)"
          :href="source.url"
          target="_blank"
          rel="noopener noreferrer"
        >
          {{ source.title || source.url }}
        </a>
        <span v-else class="agent-trace__note">{{ source.title || '项目知识库' }}</span>
      </template>
    </div>
  </section>
</template>
