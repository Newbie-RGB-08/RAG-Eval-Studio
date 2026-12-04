<template>
  <div style="max-width: 1000px">
    <h2>评测看板</h2>
    <div style="margin-bottom: 12px">
      <el-button type="primary" size="small" @click="load">刷新</el-button>
      <span style="margin-left: 12px; color: #909399; font-size: 13px">{{ statusText }}</span>
    </div>
    <el-alert
      v-if="!doneRuns.length" type="info" :closable="false" show-icon style="margin-bottom: 12px"
      title="暂无已完成的评测"
      description="请先在「评测集」页导入用例并运行评测；有运行中的任务时本页会每 3 秒自动刷新。"
    />
    <div ref="chartEl" style="height: 320px"></div>
    <h3>最差用例（最近一次完成 run #{{ latestDoneId || '-' }}）</h3>
    <el-table :data="worst" style="margin-top: 8px" size="small">
      <el-table-column prop="question" label="问题" show-overflow-tooltip />
      <el-table-column prop="answer" label="答案" show-overflow-tooltip />
      <el-table-column prop="score" label="分数" width="80" />
      <el-table-column prop="judge_reason" label="裁判理由" show-overflow-tooltip />
    </el-table>
  </div>
</template>
<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import { apiFetch } from '../api'

const chartEl = ref(null), worst = ref([]), runs = ref([]), lastRefresh = ref('')
let timer = null, chart = null
const doneRuns = computed(() => runs.value.filter((r) => r.status === 'done'))
const latestDoneId = computed(() => (doneRuns.value.length ? doneRuns.value[0].id : null))
const statusText = computed(() => {
  const running = runs.value.filter((r) => r.status === 'running').length
  const prefix = lastRefresh.value ? `最后刷新 ${lastRefresh.value}｜` : ''
  return `${prefix}共 ${runs.value.length} 个 run，完成 ${doneRuns.value.length}，运行中 ${running}`
})

function renderChart() {
  if (!chartEl.value) return
  if (!chart) chart = echarts.init(chartEl.value)
  chart.setOption({
    title: { text: 'Faithfulness 多 Run 对比' },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: doneRuns.value.map((r) => `run#${r.id}`) },
    yAxis: { type: 'value', min: 0, max: 1 },
    series: [{
      type: 'bar',
      data: doneRuns.value.map((r) => r.metrics?.faithfulness ?? 0),
      itemStyle: { color: '#409EFF' },
      label: { show: true, position: 'top' },
    }],
  }, true)
}

async function load() {
  try {
    runs.value = await apiFetch('/api/v1/eval/runs')
    lastRefresh.value = new Date().toLocaleTimeString()
    await nextTick()
    renderChart()
    if (doneRuns.value.length) {
      const detail = await apiFetch(`/api/v1/eval/runs/${doneRuns.value[0].id}`)
      worst.value = detail.worst_cases || []
    } else {
      worst.value = []
    }
    if (runs.value.some((r) => r.status === 'running')) {
      if (!timer) timer = setInterval(load, 3000)
    } else if (timer) {
      clearInterval(timer)
      timer = null
    }
  } catch (e) {
    console.error('看板加载失败', e)
  }
}

onMounted(load)
onUnmounted(() => {
  if (timer) clearInterval(timer)
  if (chart) chart.dispose()
})
</script>
