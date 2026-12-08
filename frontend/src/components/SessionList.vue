<script setup>
defineProps({
  sessions: { type: Array, default: () => [] },
  activeId: { type: String, default: '' },
})

const emit = defineEmits(['select', 'create', 'delete'])

function onDelete(id) {
  if (window.confirm('删除后该会话的所有消息都会消失，确定删除？')) {
    emit('delete', id)
  }
}
</script>

<template>
  <aside class="session-list">
    <div class="session-list__head">
      <span>会话</span>
      <button class="btn btn--ghost btn--sm" type="button" @click="emit('create')">
        + 新建
      </button>
    </div>

    <p v-if="!sessions.length" class="session-list__empty">还没有会话，点「新建」开始</p>

    <ul v-else class="session-list__items">
      <li v-for="item in sessions" :key="item.id">
        <button
          type="button"
          class="session-list__item"
          :class="{ 'is-active': item.id === activeId }"
          @click="emit('select', item.id)"
        >
          <span class="session-list__title">{{ item.title }}</span>
          <span class="session-list__id">{{ item.id }}</span>
        </button>
        <button
          type="button"
          class="session-list__delete"
          title="删除会话"
          @click.stop="onDelete(item.id)"
        >
          ×
        </button>
      </li>
    </ul>
  </aside>
</template>
