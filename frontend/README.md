# 前端（Vue 3 + Vite）

## 本次实现的功能（第七次作业）

用 Vue 3 + `<script setup>` 做了一个「班级作业提交板」，只改动 `src/App.vue`，不拆组件、不接后端。

- **页头**：标题、课程信息（`Web 前端开发 · 个人主页`）、当天日期（`toLocaleDateString('zh-CN')`）
- **提示区**：固定文案用 `v-html` 渲染，外链用 `:href` + `target="_blank"`
- **提交进度**：已提交 / 未提交 / 完成率全部由 `computed` 从列表派生；进度条宽度用 `:style`，状态色用 `:class` 对象语法（`done` / `doing`）
- **状态文案**：`v-if` / `v-else-if` / `v-else` 三种情况，另有 `v-show` 控制"已有人提交"提示
- **按类型统计**：个人主页 / 聊天机器人 / 其他的数量由列表通过 `computed` 派生
- **提交表单**：学号、姓名、项目地址用 `v-model.trim`；作业类型用 `<select v-model>`；备注限制 `maxlength="100"` 并实时显示 `{{ form.note.length }}/100`
- **表单校验**：必填项为空时在输入框下方用 `v-if` 显示错误提示，且不添加记录；重新输入时错误提示自动消失，输入框显示红色边框
- **记录列表**：`v-for` + `:key` 渲染，新提交的记录排在最前，每条可删除，顶部可一键清空（`confirm` 确认，无记录时按钮禁用），空列表显示「暂无提交记录」
- **样式**：`<style scoped>` 卡片式布局，内容最大宽度 720px 居中，窄屏自适应，输入框和按钮有 hover / focus 效果，完成率进度条带过渡动画

## 启动方式

```bash
cd frontend
npm install
npm run dev
```

打开终端里显示的地址（通常是 http://localhost:5173 ）。

## 目录

```
frontend/
├── index.html
├── package.json
├── vite.config.js
└── src/
    ├── main.js      # 挂载 App
    └── App.vue      # 本次作业的全部实现
```
