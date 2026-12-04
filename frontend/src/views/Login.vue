<template>
  <div style="max-width: 420px; margin: 12vh auto">
    <h2>RAG-Eval Studio 登录</h2>
    <el-form @submit.prevent="submit">
      <el-form-item label="用户名"><el-input v-model="username" /></el-form-item>
      <el-form-item label="密码"><el-input v-model="password" type="password" show-password @keyup.enter="submit" /></el-form-item>
      <el-button type="primary" @click="submit">登录</el-button>
    </el-form>
    <p v-if="error" style="color: red">{{ error }}</p>
    <p style="color: #909399; font-size: 13px; margin-top: 16px">
      默认账号：<code>admin</code> / <code>admin123</code>（可在 .env 的 DEFAULT_ADMIN_PASSWORD 修改）
    </p>
  </div>
</template>
<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { setToken, apiUrl } from '../api'
const username = ref('admin'), password = ref(''), error = ref('')
const router = useRouter()
async function submit() {
  error.value = ''
  try {
    const resp = await fetch(apiUrl('/api/v1/auth/login'), {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: username.value, password: password.value }),
    })
    if (!resp.ok) throw new Error('用户名或密码错误')
    setToken((await resp.json()).access_token)
    router.push('/chat')
  } catch (e) { error.value = e.message }
}
</script>
