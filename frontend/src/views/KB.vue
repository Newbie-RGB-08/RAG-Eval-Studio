<template>
  <div>
    <h2>知识库管理</h2>
    <el-alert
      type="info" :closable="false" show-icon style="margin-bottom: 12px"
      title="流程：新建知识库 → 上传文档 → 等待状态变为「就绪」→ 前往问答 / 召回调试台"
      description="支持 PDF / TXT / MD，单文件 ≤ 50MB。解析在后台进行，状态每 3 秒自动刷新。"
    />
    <el-button type="primary" @click="dialog = true">新建知识库</el-button>
    <el-button @click="load" style="margin-left: 8px">刷新</el-button>
    <el-table :data="kbs" style="width: 100%; margin-top: 16px">
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="name" label="名称" />
      <el-table-column prop="doc_count" label="文档数" width="90" />
      <el-table-column label="切分参数" width="130">
        <template #default="{ row }">{{ row.chunk_size }} / {{ row.chunk_overlap }}</template>
      </el-table-column>
      <el-table-column label="操作" width="220">
        <template #default="{ row }">
          <div style="display: flex; gap: 6px; align-items: center">
            <el-button size="small" @click="viewDocs(row)">查看文档</el-button>
            <el-upload
              :action="apiUrl(`/api/v1/kb/${row.id}/documents`)"
              :headers="headers" :show-file-list="false"
              :on-success="() => onUploaded(row.id)" :on-error="onUploadError"
              accept=".pdf,.txt,.md"
            >
              <el-button size="small" type="success">上传文档</el-button>
            </el-upload>
          </div>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" title="新建知识库" width="480px">
      <el-form label-width="120px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="form.description" /></el-form-item>
        <el-form-item label="chunk_size"><el-input-number v-model="form.chunk_size" :min="50" /></el-form-item>
        <el-form-item label="chunk_overlap"><el-input-number v-model="form.chunk_overlap" :min="0" /></el-form-item>
      </el-form>
      <template #footer><el-button type="primary" @click="create">确定</el-button></template>
    </el-dialog>

    <el-dialog v-model="docsVisible" :title="`文档列表 - ${currentKb?.name || ''}`" width="900px">
      <el-table :data="docs" size="small">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="filename" label="文件名" show-overflow-tooltip />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" size="small">{{ statusText(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="chunk_count" label="切片数" width="80" />
        <el-table-column prop="error_msg" label="错误信息" show-overflow-tooltip />
        <el-table-column label="操作" width="110">
          <template #default="{ row }">
            <el-button size="small" @click="rebuild(row)">重建向量</el-button>
          </template>
        </el-table-column>
      </el-table>
      <p v-if="polling" style="color: #909399; font-size: 13px">后台解析中，每 3 秒自动刷新状态…</p>
      <p v-else-if="!docs.length" style="color: #909399">该知识库还没有文档，请先在列表中点击「上传文档」。</p>
    </el-dialog>
  </div>
</template>
<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { apiFetch, authHeaders, apiUrl } from '../api'

const kbs = ref([]), dialog = ref(false)
const form = ref({ name: '', description: '', chunk_size: 500, chunk_overlap: 50 })
const docsVisible = ref(false), currentKb = ref(null), docs = ref([]), polling = ref(false)
let timer = null
const headers = computed(() => authHeaders())

async function load() { kbs.value = await apiFetch('/api/v1/kb') }
async function create() {
  if (!form.value.name.trim()) return ElMessage.warning('请填写知识库名称')
  try {
    await apiFetch('/api/v1/kb', { method: 'POST', body: JSON.stringify(form.value) })
    dialog.value = false
    await load()
    ElMessage.success('知识库已创建')
  } catch (e) { ElMessage.error(e.message) }
}
async function viewDocs(row) {
  currentKb.value = row
  docsVisible.value = true
  await loadDocs()
}
async function loadDocs() {
  if (!currentKb.value) return
  try {
    docs.value = await apiFetch(`/api/v1/kb/${currentKb.value.id}/documents`)
    const busy = docs.value.some((d) => ['pending', 'parsing'].includes(d.status))
    polling.value = busy
    if (busy) startPoll()
    else { stopPoll(); await load() }
  } catch (e) { ElMessage.error(e.message) }
}
function startPoll() { if (!timer) timer = setInterval(loadDocs, 3000) }
function stopPoll() { if (timer) { clearInterval(timer); timer = null } }
function onUploaded(kbId) {
  ElMessage.success('上传成功，后台开始解析')
  load()
  if (currentKb.value?.id === kbId && docsVisible.value) loadDocs()
}
function onUploadError(e) { ElMessage.error(`上传失败：${String(e?.message || e || '请检查文件类型与大小')}`) }
async function rebuild(row) {
  try {
    const r = await apiFetch(`/api/v1/documents/${row.id}/rebuild`, { method: 'POST' })
    ElMessage.success(`重建完成，切片数 ${r.chunk_count}`)
    await loadDocs()
  } catch (e) { ElMessage.error(e.message) }
}
function statusType(s) {
  return { ready: 'success', parsing: 'warning', pending: 'info', failed: 'danger' }[s] || 'info'
}
function statusText(s) {
  return { ready: '就绪', parsing: '解析中', pending: '排队中', failed: '失败' }[s] || s
}
onMounted(load)
onUnmounted(stopPoll)
</script>
