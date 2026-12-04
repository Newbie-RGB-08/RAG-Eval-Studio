<template>
  <el-container style="height: 100vh">
    <el-aside width="200px" style="border-right: 1px solid #e4e7ed; position: relative">
      <div style="padding: 18px; font-weight: bold">RAG-Eval Studio</div>
      <el-menu :router="true" :default-active="$route.path">
        <el-menu-item index="/chat">问答</el-menu-item>
        <el-menu-item index="/kb">知识库</el-menu-item>
        <el-menu-item index="/debug">召回调试台</el-menu-item>
        <el-menu-item index="/eval/datasets">评测集</el-menu-item>
        <el-menu-item index="/eval/board">评测看板</el-menu-item>
      </el-menu>
      <div style="position: absolute; bottom: 16px; left: 18px">
        <el-button size="small" @click="logout">退出登录</el-button>
      </div>
    </el-aside>
    <el-main><router-view /></el-main>
  </el-container>
</template>
<script setup>
import { useRouter } from 'vue-router'
import { clearToken } from './api'
const router = useRouter()
function logout() {
  clearToken()
  router.push('/login')
}
</script>
