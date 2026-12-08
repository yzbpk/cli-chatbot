<script setup>
defineProps({
  steps: { type: Array, default: () => [] },
  sources: { type: Array, default: () => [] },
})
</script>

<template>
  <section v-if="steps.length || sources.length" class="agent-trace">
    <h3 class="agent-trace__title">本轮 Agent 过程</h3>

    <ul v-if="steps.length" class="agent-trace__steps">
      <li v-for="(step, index) in steps" :key="index">
        搜索：<strong>{{ step.query }}</strong>（{{ step.count }} 条结果）
      </li>
    </ul>

    <template v-if="sources.length">
      <p class="agent-trace__label">来源</p>
      <ul class="agent-trace__sources">
        <li v-for="source in sources" :key="source.url">
          <a :href="source.url" target="_blank" rel="noopener noreferrer">
            {{ source.title || source.url }}
          </a>
        </li>
      </ul>
    </template>
  </section>
</template>
