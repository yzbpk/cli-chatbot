<script setup>
import { ref } from 'vue'

const props = defineProps({
  steps: { type: Array, default: () => [] },
  sources: { type: Array, default: () => [] },
  traceId: { type: String, default: '' },
  durationMs: { type: Number, default: 0 },
})

const copied = ref(false)
const failed = ref(false)

const LABELS = {
  search: '联网搜索',
  calculator: '计算器',
  notes: '项目知识库',
  document: '文档生成',
  unknown: '未知工具',
}

function label(step) {
  return LABELS[step.type] || step.tool || '工具'
}

function isExternal(url) {
  return /^https?:\/\//.test(url || '')
}

function isFile(url) {
  return /^\/files\//.test(url || '')
}

function seconds(value) {
  return `${(value / 1000).toFixed(2)} s`
}

function fallbackCopy(text) {
  // 非安全上下文（例如用局域网 IP 打开）拿不到 navigator.clipboard，
  // 退回到临时 textarea + execCommand，保证演示时复制按钮一定有反馈
  const area = document.createElement('textarea')
  area.value = text
  area.setAttribute('readonly', '')
  area.style.position = 'fixed'
  area.style.top = '-1000px'
  document.body.appendChild(area)
  area.select()
  let ok = false
  try {
    ok = document.execCommand('copy')
  } catch {
    ok = false
  }
  document.body.removeChild(area)
  return ok
}

async function copyTrace() {
  const payload = {
    trace_id: props.traceId,
    duration_ms: props.durationMs,
    steps: props.steps,
    sources: props.sources,
  }
  const text = JSON.stringify(payload, null, 2)
  let ok = false
  try {
    await navigator.clipboard.writeText(text)
    ok = true
  } catch {
    ok = fallbackCopy(text)
  }

  copied.value = ok
  failed.value = !ok
  setTimeout(() => {
    copied.value = false
    failed.value = false
  }, 1500)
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
        {{ copied ? '已复制' : failed ? '复制失败' : '复制轨迹' }}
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
        <a v-else-if="isFile(source.url)" class="agent-trace__file" :href="source.url" download>
          ↓ {{ source.title || '下载文件' }}
        </a>
        <span v-else class="agent-trace__note">{{ source.title || '项目知识库' }}</span>
      </template>
    </div>
  </section>
</template>
