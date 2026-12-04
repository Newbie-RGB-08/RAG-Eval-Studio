<template>
  <div style="max-width: 900px">
    <h2>问答</h2>
    <el-select v-model="kbId" placeholder="选择知识库" style="width: 260px; margin-bottom: 12px">
      <el-option v-for="kb in kbs" :key="kb.id" :label="kb.name" :value="kb.id" />
    </el-select>
    <div style="border: 1px solid #e4e7ed; padding: 16px; min-height: 300px; border-radius: 4px">
      <div v-for="(m, i) in messages" :key="i" style="margin-bottom: 12px">
        <strong>{{ m.role === 'user' ? '我' : '助手' }}：</strong>
        <span>{{ m.text }}</span>
        <span v-if="m.citations">
          <el-button v-for="c in m.citations" :key="c.n" size="small" circle @click="showSource(c)">{{ c.n }}</el-button>
        </span>
      </div>
    </div>
    <el-input v-model="question" placeholder="输入问题" @keyup.enter="ask" style="margin-top: 12px" />
    <el-button type="primary" @click="ask" :loading="loading" style="margin-top: 8px">发送</el-button>
    <el-dialog v-model="sourceVisible" title="引用来源">
      <p v-if="current">来源：{{ current.source }}（相似度 {{ current.score }}）</p>
      <p v-if="current">{{ current.content }}</p>
    </el-dialog>
  </div>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import { apiFetch, authHeaders, apiUrl } from '../api'
const kbs = ref([]), kbId = ref(null), question = ref(''), messages = ref([])
const loading = ref(false), sourceVisible = ref(false), current = ref(null)
let controller = null
onMounted(async () => { kbs.value = await apiFetch('/api/v1/kb'); if (kbs.value.length) kbId.value = kbs.value[0].id })
function showSource(c) { current.value = c; sourceVisible.value = true }
async function ask() {
  if (!kbId.value || !question.value.trim()) return
  const q = question.value
  messages.value.push({ role: 'user', text: q })
  messages.value.push({ role: 'assistant', text: '' })
  const idx = messages.value.length - 1
  question.value = ''
  loading.value = true
  controller = new AbortController()
  try {
    // POST 场景用 fetch + ReadableStream 手动解析 SSE（EventSource 仅支持 GET）
    const resp = await fetch(apiUrl('/api/v1/query'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify({ kb_id: kbId.value, question: q }),
      signal: controller.signal,
    })
    if (!resp.ok) throw new Error('请求失败')
    const reader = resp.body.getReader(), decoder = new TextDecoder()
    let buffer = ''
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const frames = buffer.split('\n\n')
      buffer = frames.pop() || ''
      for (const frame of frames) {
        const line = frame.split('\n').find((l) => l.startsWith('data: '))
        if (!line) continue
        const payload = line.slice(6)
        if (payload === '[DONE]') continue
        const data = JSON.parse(payload)
        if (data.delta) messages.value[idx].text += data.delta
        if (data.error) messages.value[idx].text += `\n[错误] ${data.error}`
        if (data.citations) messages.value[idx].citations = data.citations
      }
    }
  } catch (e) {
    messages.value[idx].text += `\n[中断] ${e.message}`
  } finally { loading.value = false }
}
</script>
