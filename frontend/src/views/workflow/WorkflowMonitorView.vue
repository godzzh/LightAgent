<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { NButton, NSelect, NSpin } from 'naive-ui'
import EChart from '@/components/common/EChart.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import StatCard from '@/components/common/StatCard.vue'
import { workflowApi } from '@/api/workflows'
import type { WorkflowStatistics } from '@/types'
import { formatDuration, formatNumber } from '@/utils/format'
import { WORKFLOW_DETAIL_KEY } from './workflowContext'

const route = useRoute()
const detailCtx = inject(WORKFLOW_DETAIL_KEY, null)

const workflowId = computed(() => route.params.id as string)
const days = ref<number>(7)
const loading = ref(true)
const stats = ref<WorkflowStatistics | null>(null)

const rangeOptions = [
  { label: '今天', value: 0 },
  { label: '近 7 天', value: 7 },
  { label: '近 30 天', value: 30 },
  { label: '近 3 个月', value: 90 },
  { label: '近 1 年', value: 365 },
]

async function loadStats() {
  loading.value = true
  try {
    stats.value = await workflowApi.statistics(workflowId.value, { days: days.value })
  } finally {
    loading.value = false
  }
}

function makeAreaLineOption(dates: string[], values: number[], name: string, color: string) {
  return {
    grid: { left: 42, right: 16, top: 18, bottom: 26 },
    tooltip: { trigger: 'axis' },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: dates.map((d) => d.slice(5)),
    },
    yAxis: { type: 'value', minInterval: 1 },
    series: [
      {
        name,
        type: 'line',
        smooth: true,
        symbol: 'circle',
        symbolSize: 5,
        data: values,
        itemStyle: { color },
        lineStyle: { width: 2, color },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: `${color}38` },
              { offset: 1, color: `${color}03` },
            ],
          },
        },
      },
    ],
  }
}

const runsOption = computed(() => {
  const list = stats.value?.daily_runs || []
  return makeAreaLineOption(
    list.map((i) => i.date),
    list.map((i) => i.runs),
    '运行次数',
    '#184CFF',
  )
})

const usersOption = computed(() => {
  const list = stats.value?.daily_users || []
  return makeAreaLineOption(
    list.map((i) => i.date),
    list.map((i) => i.terminal_count),
    '活跃用户数',
    '#34C759',
  )
})

const tokensOption = computed(() => {
  const list = stats.value?.daily_tokens || []
  return {
    grid: { left: 48, right: 16, top: 18, bottom: 26 },
    tooltip: { trigger: 'axis' },
    xAxis: {
      type: 'category',
      data: list.map((i) => i.date.slice(5)),
    },
    yAxis: { type: 'value', minInterval: 1 },
    series: [
      {
        name: 'Token 消耗',
        type: 'bar',
        barMaxWidth: 26,
        data: list.map((i) => i.token_count),
        itemStyle: { color: '#FF9500', borderRadius: [5, 5, 0, 0] },
      },
    ],
  }
})

const latencyOption = computed(() => {
  const list = stats.value?.daily_avg_latency || []
  return makeAreaLineOption(
    list.map((i) => i.date),
    list.map((i) => i.latency_ms),
    '平均耗时 (ms)',
    '#AF52DE',
  )
})

const interactionsOption = computed(() => {
  const list = stats.value?.daily_avg_interactions || []
  return makeAreaLineOption(
    list.map((i) => i.date),
    list.map((i) => i.interactions),
    '平均调用次数',
    '#30B0C7',
  )
})

const sourceOption = computed(() => {
  const labelMap: Record<string, string> = {
    webapp: 'Web 应用',
    api: '服务 API',
    debug: '画布调试',
  }
  const list = (stats.value?.source_breakdown || []).map((item) => ({
    name: labelMap[item.source] || item.source,
    value: item.count,
  }))
  return {
    tooltip: { trigger: 'item' },
    legend: { bottom: 0, left: 'center' },
    series: [
      {
        name: '调用来源',
        type: 'pie',
        radius: ['48%', '70%'],
        center: ['50%', '44%'],
        avoidLabelOverlap: true,
        label: { show: false },
        data: list,
      },
    ],
  }
})

watch(workflowId, loadStats)
onMounted(loadStats)
</script>

<template>
  <div class="h-full flex flex-col overflow-hidden bg-canvas">
    <!-- 顶部（1:1 Dify Overview ChartView） -->
    <div class="px-6 pt-5 pb-3 shrink-0 border-b border-line bg-elevated/60">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 class="text-[19px] font-semibold text-ink m-0">监测</h1>
          <p class="text-[12.5px] text-muted mt-1 mb-0">
            实时追踪工作流调用量、活跃终端用户、Token 消耗与响应耗时趋势。
          </p>
        </div>
        <div class="flex items-center gap-2">
          <NSelect
            v-model:value="days"
            size="small"
            class="!w-[130px]"
            :options="rangeOptions"
            @update:value="loadStats"
          />
          <NButton size="small" @click="loadStats">
            <template #icon><LaIcon name="refresh" :size="14" /></template>
            刷新
          </NButton>
        </div>
      </div>
    </div>

    <div class="flex-1 min-h-0 overflow-y-auto px-6 py-4">
      <div v-if="loading && !stats" class="la-card p-12 flex justify-center"><NSpin /></div>

      <div v-else-if="stats" class="max-w-[1260px] mx-auto space-y-4">
        <!-- 核心指标条 -->
        <div class="grid grid-cols-2 lg:grid-cols-5 gap-3">
          <StatCard
            label="全部运行次数"
            :value="formatNumber(stats.summary.total_runs)"
            icon="play"
            :hint="`成功 ${stats.summary.succeeded_runs} · 失败 ${stats.summary.failed_runs}`"
          />
          <StatCard
            label="执行成功率"
            :value="`${stats.summary.success_rate}%`"
            icon="checkDouble"
            hint="所选时间范围内"
          />
          <StatCard
            label="活跃用户数"
            :value="formatNumber(stats.summary.active_users)"
            icon="user"
            hint="去重终端访客"
          />
          <StatCard
            label="Token 消耗"
            :value="formatNumber(stats.summary.total_tokens)"
            icon="zap"
            :hint="`Prompt ${formatNumber(stats.summary.prompt_tokens)}`"
          />
          <StatCard
            label="平均响应耗时"
            :value="formatDuration(stats.summary.avg_duration_ms)"
            icon="clock"
            :hint="`人均调用 ${stats.summary.avg_interactions} 次`"
          />
        </div>

        <!-- 2 列图表网格（参考 Dify AppCharts） -->
        <div class="grid grid-cols-1 xl:grid-cols-2 gap-4">
          <section class="la-card p-5">
            <div class="flex items-baseline justify-between mb-2">
              <div>
                <div class="text-[12px] font-semibold uppercase tracking-wide text-muted">全部运行次数</div>
                <div class="text-[24px] font-semibold text-ink tabular-nums mt-0.5">
                  {{ formatNumber(stats.summary.total_runs) }}
                </div>
              </div>
              <span class="text-[11.5px] text-muted">每日调用趋势</span>
            </div>
            <EChart :option="runsOption" height="220px" :loading="loading" label="全部运行次数趋势" />
          </section>

          <section class="la-card p-5">
            <div class="flex items-baseline justify-between mb-2">
              <div>
                <div class="text-[12px] font-semibold uppercase tracking-wide text-muted">活跃用户数</div>
                <div class="text-[24px] font-semibold text-ink tabular-nums mt-0.5">
                  {{ formatNumber(stats.summary.active_users) }}
                </div>
              </div>
              <span class="text-[11.5px] text-muted">按日独立访客</span>
            </div>
            <EChart :option="usersOption" height="220px" :loading="loading" label="活跃用户数趋势" />
          </section>

          <section class="la-card p-5">
            <div class="flex items-baseline justify-between mb-2">
              <div>
                <div class="text-[12px] font-semibold uppercase tracking-wide text-muted">费用与 Token 消耗</div>
                <div class="text-[24px] font-semibold text-ink tabular-nums mt-0.5">
                  {{ formatNumber(stats.summary.total_tokens) }}
                  <span class="text-[12px] font-normal text-muted ml-1">Tokens</span>
                </div>
              </div>
              <span class="text-[11.5px] text-muted">按日消耗柱状图</span>
            </div>
            <EChart :option="tokensOption" height="220px" :loading="loading" label="Token 消耗趋势" />
          </section>

          <section class="la-card p-5">
            <div class="flex items-baseline justify-between mb-2">
              <div>
                <div class="text-[12px] font-semibold uppercase tracking-wide text-muted">平均响应耗时</div>
                <div class="text-[24px] font-semibold text-ink tabular-nums mt-0.5">
                  {{ formatDuration(stats.summary.avg_duration_ms) }}
                </div>
              </div>
              <span class="text-[11.5px] text-muted">端到端执行耗时</span>
            </div>
            <EChart :option="latencyOption" height="220px" :loading="loading" label="平均响应耗时趋势" />
          </section>

          <section class="la-card p-5">
            <div class="flex items-baseline justify-between mb-2">
              <div>
                <div class="text-[12px] font-semibold uppercase tracking-wide text-muted">
                  {{
                    detailCtx?.workflow.value?.mode === 'chatflow'
                      ? '平均会话互动数'
                      : '平均用户调用次数'
                  }}
                </div>
                <div class="text-[24px] font-semibold text-ink tabular-nums mt-0.5">
                  {{ stats.summary.avg_interactions }}
                </div>
              </div>
              <span class="text-[11.5px] text-muted">调用数 / 活跃用户</span>
            </div>
            <EChart :option="interactionsOption" height="220px" :loading="loading" label="平均调用次数趋势" />
          </section>

          <section class="la-card p-5">
            <div class="flex items-baseline justify-between mb-2">
              <div>
                <div class="text-[12px] font-semibold uppercase tracking-wide text-muted">调用来源分布</div>
                <div class="text-[24px] font-semibold text-ink tabular-nums mt-0.5">
                  {{ formatNumber(stats.summary.total_runs) }}
                </div>
              </div>
              <span class="text-[11.5px] text-muted">Web 应用 / 服务 API / 调试</span>
            </div>
            <EChart :option="sourceOption" height="220px" :loading="loading" label="调用来源分布" />
          </section>
        </div>
      </div>
    </div>
  </div>
</template>
