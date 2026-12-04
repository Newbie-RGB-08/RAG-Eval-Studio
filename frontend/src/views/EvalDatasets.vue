<template>
  <div style="max-width: 900px">
    <h2>评测集</h2>
    <el-alert
      type="info" :closable="false" show-icon style="margin-bottom: 12px"
      title="CSV 表头必须为：question,reference_answer,reference_doc_ids（UTF-8）"
      description="示例文件：tests/data/golden_set.csv。导入用例后点击「运行评测」，完成后到评测看板查看分数。"
    />
    <el-button type="primary" @click="dsDialog = true">新建数据集</el-button>
    <el-table :data="datasets" style="margin-top: 12px">
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="name" label="名称" />
      <el-table-column prop="source" label="来源" width="100" />
      <el-table-column label="操作" width="220">
        <template #default="{ row }">
          <el-button size="small" @click="select(row)">查看用例</el-button>
          <el-button size="small" type="primary" @click="openRun(row)">运行评测</el-button>
        </template>
      </el-table-column>
    </el-table>

    <div v-if="current" style="margin-top: 20px">
      <h3>用例（{{ total }}）— {{ current.name }}</h3>
      <el-upload
        :action="apiUrl(`/api/v1/eval/datasets/${current.id}/cases/import`)"
        :headers="headers" :show-file-list="false"
        :on-success="onImported" :on-error="onImportError" accept=".csv"
      >
        <el-button size="small">导入 CSV</el-button>
      </el-upload>
      <el-table :data="cases" style="margin-top: 8px" size="small">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="question" label="问题" />
        <el-table-column prop="reference_answer" label="参考答案" />
      </el-table>
    </div>

    <el-dialog v-model="dsDialog" title="新建数据集" width="420px">
      <el-form label-width="90px">
        <el-form-item label="名称"><el-input v-model="dsName" /></el-form-item>
      </el-form>
      <template #footer><el-button type="primary" @click="createDs">确定</el-button></template>
    </el-dialog>

    <el-dialog v-model="runDialog" title="运行评测" width="460px">
      <el-form label-width="90px">
        <el-form-item label="知识库">
          <el-select v-model="runForm.kb_id" style="width: 100%">
            <el-option v-for="kb in kbs" :key="kb.id" :label="`${kb.name} (#${kb.id})`" :value="kb.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="top_k"><el-input-number v-model="runForm.top_k" :min="1" :max="20" /></el-form-item>
      </el-form>
      <p style="color: #909399; font-size: 13px">评测在后台执行，完成后看板会自动刷新。</p>
      <template #footer><el-button type="primary" @click="submitRun">开始评测</el-button></template>
    </el-dialog>
  </div>
</template>
<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { apiFetch, authHeaders, apiUrl } from '../api'

const router = useRouter()
const datasets = ref([]), current = ref(null), cases = ref([]), total = ref(0)
const kbs = ref([]), dsDialog = ref(false), runDialog = ref(false)
const dsName = ref(''), runTarget = ref(null)
const runForm = ref({ kb_id: null, top_k: 4 })
const headers = computed(() => authHeaders())

async function load() { datasets.value = await apiFetch('/api/v1/eval/datasets') }
async function createDs() {
  if (!dsName.value.trim()) return ElMessage.warning('请填写数据集名称')
  try {
    await apiFetch('/api/v1/eval/datasets', {
      method: 'POST', body: JSON.stringify({ name: dsName.value.trim(), source: 'manual' }),
    })
    dsDialog.value = false
    dsName.value = ''
    await load()
    ElMessage.success('数据集已创建')
  } catch (e) { ElMessage.error(e.message) }
}
async function select(ds) { current.value = ds; await loadCases() }
async function loadCases() {
  const data = await apiFetch(`/api/v1/eval/datasets/${current.value.id}/cases?page=1&size=50`)
  cases.value = data.items
  total.value = data.total
}
function onImported(resp) {
  ElMessage.success(`导入成功 ${resp.imported} 条，失败 ${resp.failed_rows?.length || 0} 行`)
  loadCases()
}
function onImportError(e) { ElMessage.error(`导入失败：${String(e?.message || e || '请检查 CSV 表头')}`) }
async function openRun(ds) {
  kbs.value = await apiFetch('/api/v1/kb')
  if (!kbs.value.length) return ElMessage.warning('请先到「知识库」页创建知识库并上传文档')
  runTarget.value = ds
  runForm.value.kb_id = kbs.value[0].id
  runDialog.value = true
}
async function submitRun() {
  try {
    const r = await apiFetch('/api/v1/eval/runs', {
      method: 'POST',
      body: JSON.stringify({
        kb_id: runForm.value.kb_id,
        dataset_id: runTarget.value.id,
        config: { top_k: runForm.value.top_k },
      }),
    })
    runDialog.value = false
    ElMessage.success(`评测已启动 run_id=${r.run_id}，正在跳转看板`)
    setTimeout(() => router.push('/eval/board'), 800)
  } catch (e) { ElMessage.error(e.message) }
}
onMounted(load)
</script>
