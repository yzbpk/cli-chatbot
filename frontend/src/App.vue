<script setup></script>

<template>
  <div class="app">
    <header class="app__nav">
      <router-link class="app__brand" to="/chat">智能式 AI 对话机器人</router-link>
      <nav class="app__links">
        <router-link to="/chat">聊天</router-link>
        <router-link to="/sessions">会话管理</router-link>
      </nav>
    </header>

    <router-view />
  </div>
</template>
