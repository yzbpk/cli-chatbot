<script setup>
import { computed, reactive, ref } from 'vue'

const course = reactive({
  name: 'Web 前端开发',
  assignment: '个人主页',
  total: 40,
})

const today = new Date().toLocaleDateString('zh-CN')
const repoUrl = 'https://github.com/a76854/vue-demo'
const tip = '提交前请确认<strong>项目地址可以公开访问</strong>，否则老师无法查看。'

const records = ref([])
let nextId = 1

const form = reactive({
  studentId: '',
  name: '',
  url: '',
  type: '个人主页',
  note: '',
})

const errors = reactive({
  studentId: '',
  name: '',
  url: '',
})

const submitted = computed(() => records.value.length)
const remaining = computed(() => Math.max(0, course.total - submitted.value))
const rate = computed(() => Math.min(100, Math.round((submitted.value / course.total) * 100)))

const typeCounts = computed(() => {
  const counts = { 个人主页: 0, 聊天机器人: 0, 其他: 0 }
  for (const record of records.value) {
    counts[record.type] += 1
  }
  return counts
})

function clearError(field) {
  errors[field] = ''
}

function submitForm() {
  errors.studentId = form.studentId ? '' : '请输入学号'
  errors.name = form.name ? '' : '请输入姓名'
  errors.url = form.url ? '' : '请输入项目地址'

  if (errors.studentId || errors.name || errors.url) return

  // 新记录放在最前面，方便刚提交完就看到
  records.value.unshift({
    id: nextId++,
    studentId: form.studentId,
    name: form.name,
    url: form.url,
    type: form.type,
    note: form.note,
  })
  resetForm()
}

function resetForm() {
  form.studentId = ''
  form.name = ''
  form.url = ''
  form.type = '个人主页'
  form.note = ''
  errors.studentId = ''
  errors.name = ''
  errors.url = ''
}

function removeRecord(id) {
  records.value = records.value.filter((record) => record.id !== id)
}

function clearRecords() {
  if (records.value.length === 0) return
  if (confirm('确定清空全部记录吗？')) {
    records.value = []
  }
}
</script>

<template>
  <div class="board">
    <header class="page-header">
      <h1>班级作业提交板</h1>
      <p>{{ course.name }} · {{ course.assignment }}</p>
      <p class="date">今天是 {{ today }}</p>
    </header>

    <section class="card">
      <p class="tip" v-html="tip"></p>
      <a :href="repoUrl" target="_blank" rel="noopener">参考：课堂演示代码</a>
    </section>

    <section class="card">
      <h2>提交进度</h2>
      <p>已提交 {{ submitted }} 人，共 {{ course.total }} 人</p>
      <p>未提交 {{ remaining }} 人，完成率 {{ rate }}%</p>
      <div class="progress">
        <div
          class="bar"
          :class="{ done: rate === 100, doing: rate > 0 && rate < 100 }"
          :style="{ width: rate + '%' }"
        ></div>
      </div>
      <p v-if="submitted === 0">还没有人提交，快来抢占第一。</p>
      <p v-else-if="rate === 100">全员提交完成，辛苦了！</p>
      <p v-else>还有 {{ remaining }} 位同学未提交。</p>
      <p v-show="submitted > 0" class="hint">已经有人提交了，继续保持。</p>
      <div class="type-stats">
        <span>个人主页 {{ typeCounts['个人主页'] }}</span>
        <span>聊天机器人 {{ typeCounts['聊天机器人'] }}</span>
        <span>其他 {{ typeCounts['其他'] }}</span>
      </div>
    </section>

    <section class="card">
      <h2>提交作业</h2>
      <form class="form" @submit.prevent="submitForm">
        <div class="field">
          <label for="studentId">学号</label>
          <input
            id="studentId"
            v-model.trim="form.studentId"
            :class="{ invalid: errors.studentId }"
            placeholder="例如：2024001"
            @input="clearError('studentId')"
          />
          <p v-if="errors.studentId" class="error">{{ errors.studentId }}</p>
        </div>

        <div class="field">
          <label for="name">姓名</label>
          <input
            id="name"
            v-model.trim="form.name"
            :class="{ invalid: errors.name }"
            placeholder="例如：张三"
            @input="clearError('name')"
          />
          <p v-if="errors.name" class="error">{{ errors.name }}</p>
        </div>

        <div class="field">
          <label for="url">项目地址</label>
          <input
            id="url"
            v-model.trim="form.url"
            :class="{ invalid: errors.url }"
            placeholder="例如：https://github.com/用户名/项目"
            @input="clearError('url')"
          />
          <p v-if="errors.url" class="error">{{ errors.url }}</p>
        </div>

        <div class="field">
          <label for="type">作业类型</label>
          <select id="type" v-model="form.type">
            <option value="个人主页">个人主页</option>
            <option value="聊天机器人">聊天机器人</option>
            <option value="其他">其他</option>
          </select>
        </div>

        <div class="field">
          <label for="note">备注（选填）</label>
          <textarea
            id="note"
            v-model="form.note"
            maxlength="100"
            rows="2"
            placeholder="想对老师说的话"
          ></textarea>
          <span class="counter" :class="{ full: form.note.length >= 100 }">
            {{ form.note.length }}/100
          </span>
        </div>

        <button type="submit">提交作业</button>
      </form>
    </section>

    <section class="card">
      <div class="list-head">
        <h2>提交记录（{{ submitted }}）</h2>
        <button type="button" class="ghost" :disabled="records.length === 0" @click="clearRecords">
          清空
        </button>
      </div>
      <ul v-if="records.length" class="records">
        <li v-for="record in records" :key="record.id" class="record">
          <div class="record-main">
            <strong>{{ record.studentId }} {{ record.name }}</strong>
            <span class="type">{{ record.type }}</span>
            <a :href="record.url" target="_blank" rel="noopener">{{ record.url }}</a>
            <span v-if="record.note" class="note">{{ record.note }}</span>
          </div>
          <button type="button" class="delete" @click="removeRecord(record.id)">删除</button>
        </li>
      </ul>
      <p v-else class="empty">暂无提交记录</p>
    </section>
  </div>
</template>

<style scoped>
.board {
  max-width: 720px;
  margin: 0 auto;
  padding: 2rem 1rem 3rem;
  color: #2c3340;
  font-family: system-ui, -apple-system, 'Segoe UI', 'Microsoft YaHei', sans-serif;
  line-height: 1.6;
}

.page-header {
  margin-bottom: 1.5rem;
  text-align: center;
}

h1 {
  margin: 0 0 0.35rem;
  font-size: 1.75rem;
  letter-spacing: 0.02em;
}

.page-header p {
  margin: 0;
  color: #667;
}

.date {
  margin-top: 0.15rem !important;
  font-size: 0.9rem;
}

h2 {
  margin: 0 0 0.75rem;
  font-size: 1.1rem;
}

.card {
  padding: 1rem 1.25rem;
  border: 1px solid #e3e6ea;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 1px 2px rgb(16 24 40 / 4%);
  transition: box-shadow 0.2s ease;
}

.card:hover {
  box-shadow: 0 6px 18px rgb(16 24 40 / 6%);
}

.card + .card {
  margin-top: 1rem;
}

.card > p {
  margin: 0 0 0.5rem;
}

.tip {
  color: #445;
}

a {
  color: #2f9e7f;
  font-size: 0.9rem;
  text-decoration: none;
  word-break: break-all;
}

a:hover {
  text-decoration: underline;
}

.progress {
  height: 10px;
  margin: 0.75rem 0;
  border-radius: 999px;
  background: #e8ebef;
  overflow: hidden;
}

.bar {
  height: 100%;
  width: 0;
  background: #9aa4b2;
  transition: width 0.35s ease, background-color 0.35s ease;
}

.bar.doing {
  background: #42b883;
}

.bar.done {
  background: #2f9e7f;
}

.hint {
  color: #2f9e7f;
}

.type-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-top: 0.85rem;
}

.type-stats span {
  padding: 0.2rem 0.6rem;
  border-radius: 999px;
  background: #f2f4f7;
  color: #556;
  font-size: 0.82rem;
}

.form {
  display: grid;
  gap: 0.75rem;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.field label {
  color: #556;
  font-size: 0.85rem;
}

.form input,
.form select,
.form textarea {
  padding: 0.55rem 0.7rem;
  border: 1px solid #d5d9e0;
  border-radius: 6px;
  background: #fff;
  color: inherit;
  font: inherit;
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}

.form input:hover,
.form select:hover,
.form textarea:hover {
  border-color: #b9c0cb;
}

.form input:focus,
.form select:focus,
.form textarea:focus {
  border-color: #42b883;
  outline: none;
  box-shadow: 0 0 0 3px rgb(66 184 131 / 18%);
}

.form input.invalid,
.form textarea.invalid {
  border-color: #e08b84;
}

.form input.invalid:focus,
.form textarea.invalid:focus {
  box-shadow: 0 0 0 3px rgb(192 57 43 / 12%);
}

.form textarea {
  resize: vertical;
}

.error {
  margin: 0 !important;
  color: #c0392b;
  font-size: 0.8rem;
}

.counter {
  align-self: flex-end;
  color: #9aa4b2;
  font-size: 0.75rem;
}

.counter.full {
  color: #c0392b;
}

button {
  justify-self: start;
  padding: 0.5rem 1.1rem;
  border: none;
  border-radius: 6px;
  background: #42b883;
  color: #fff;
  font: inherit;
  cursor: pointer;
  transition: background-color 0.2s ease, transform 0.1s ease;
}

button:hover {
  background: #369b6f;
}

button:active {
  transform: translateY(1px);
}

button:focus-visible {
  outline: 2px solid #2f9e7f;
  outline-offset: 2px;
}

.list-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  margin-bottom: 0.5rem;
}

.list-head h2 {
  margin-bottom: 0;
}

button.ghost {
  padding: 0.25rem 0.6rem;
  border: 1px solid #d5d9e0;
  background: transparent;
  color: #667;
  font-size: 0.85rem;
}

button.ghost:hover {
  background: #f2f4f7;
}

button.ghost:disabled {
  color: #b9c0cb;
  cursor: not-allowed;
}

button.ghost:disabled:hover {
  background: transparent;
}

.records {
  margin: 0;
  padding: 0;
  list-style: none;
}

.record {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
  padding: 0.7rem 0;
  border-bottom: 1px solid #eceef2;
}

.record:last-child {
  border-bottom: none;
}

.record-main {
  display: flex;
  flex-direction: column;
  gap: 0.15rem;
}

.type {
  align-self: flex-start;
  padding: 0.05rem 0.45rem;
  border-radius: 999px;
  background: #eef7f3;
  color: #2f9e7f;
  font-size: 0.78rem;
}

.note {
  color: #889;
  font-size: 0.85rem;
}

.empty {
  margin: 0;
  color: #9aa4b2;
  font-size: 0.9rem;
}

button.delete {
  flex-shrink: 0;
  padding: 0.25rem 0.6rem;
  border: 1px solid #e7b8b4;
  background: transparent;
  color: #c0392b;
  font-size: 0.85rem;
}

button.delete:hover {
  background: #fdecea;
}

@media (max-width: 480px) {
  .board {
    padding: 1.25rem 0.75rem 2rem;
  }

  h1 {
    font-size: 1.4rem;
  }

  .card {
    padding: 0.85rem 0.9rem;
  }

  .record {
    flex-direction: column;
    gap: 0.5rem;
  }

  button {
    justify-self: stretch;
  }
}
</style>
