<template>
  <div style="max-width: 900px">
    <h2>召回调试台</h2>
    <el-select v-model="kbId" style="width: 240px">
      <el-option v-for="kb in kbs" :key="kb.id" :label="kb.name" :value="kb.id" />
    </el-select>
    <el-input v-model="question" placeholder="输入问题" style="width: 400px; margin-left: 8px" />
    <el-button type="primary" @click="debug">检索</el-button>
    <div v-for="(h, i) in hits" :key="i" style="margin-top: 12px; border: 1px solid #e4e7ed; padding: 12px">
      <strong>[{{ i + 1 }}] {{ h.source }}</strong> — 相似度 {{ h.score }}
      <el-progress :percentage="Math.max(0, Math.min(100, h.score * 100))" />
      <p>{{ h.content }}</p>
    </div>
  </div>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import { apiFetch } from '../api'
const kbs = ref([]), kbId = ref(null), question = ref(''), hits = ref([])
onMounted(async () => { kbs.value = await apiFetch('/api/v1/kb'); if (kbs.value.length) kbId.value = kbs.value[0].id })
async function debug() {
  hits.value = await apiFetch('/api/v1/retrieve/debug', {
    method: 'POST', body: JSON.stringify({ kb_id: kbId.value, question: question.value, top_k: 4 }),
  })
}
</script>
