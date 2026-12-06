<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { NButton, NSpin } from 'naive-ui'
import PageHeader from '@/components/common/PageHeader.vue'
import StatCard from '@/components/common/StatCard.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import VEcharts from '@/components/common/VEcharts/index.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import { dashboardApi } from '@/api/auth'
import { useThemeStore } from '@/stores/theme'
import { formatNumber, truncate, formatDate, formatDuration } from '@/utils/format'

const router = useRouter()
const themeStore = useThemeStore()

const loading = ref(true)
const error = ref('')
const overview = ref<any>(null)
const recent = ref<any>({ applications: [], workflows: [], runs: [] })
const trend = ref<any>({ trend: [], models: [] })

const stats = computed(() => overview.value?.stats || {})

const trendOption = computed(() => {
  const dark = themeStore.isDark
  const lineColor = dark ? '#4D7CFF' : '#184CFF'
  const axisLine = dark ? 'rgba(148, 163, 184, 0.16)' : 'rgba(15, 23, 42, 0.10)'
  const splitLine = dark ? 'rgba(148, 163, 184, 0.08)' : 'rgba(15, 23, 42, 0.06)'
  const labelColor = dark ? '#94A3B8' : '#64748B'
  const pointBorder = dark ? '#161B26' : '#FFFFFF'

  return {
    grid: { left: 4, right: 24, top: 18, bottom: 2, containLabel: true },
    tooltip: {
      trigger: 'axis',
      axisPointer: {
        type: 'line',
        lineStyle: { color: dark ? 'rgba(77,124,255,0.45)' : 'rgba(24,76,255,0.3)' },
      },
    },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: (trend.value.trend || []).map((d: any) => d.date.slice(5)),
      axisLine: { lineStyle: { color: axisLine } },
      axisLabel: { color: labelColor, fontSize: 11.5 },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      splitLine: { lineStyle: { color: splitLine } },
      axisLabel: { color: labelColor, fontSize: 11.5 },
    },
    series: [
      {
        type: 'line',
        smooth: 0.35,
        symbol: 'circle',
        symbolSize: 6,
        showSymbol: false,
        emphasis: { scale: 1.35 },
        data: (trend.value.trend || []).map((d: any) => d.count),
        itemStyle: { color: lineColor, borderColor: pointBorder, borderWidth: 2 },
        lineStyle: { width: 2.5, color: lineColor, type: 'solid' },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: dark ? 'rgba(77,124,255,0.26)' : 'rgba(24,76,255,0.18)' },
              { offset: 1, color: dark ? 'rgba(77,124,255,0.01)' : 'rgba(24,76,255,0.01)' },
            ],
          },
        },
      },
    ],
  }
})

const modelOption = computed(() => {
  const dark = themeStore.isDark
  const models = trend.value.models || []
  const sliceBorder = dark ? '#161B26' : '#FFFFFF'
  const labelColor = dark ? '#CBD5E1' : '#475569'
  const emptyColor = dark ? 'rgba(148, 163, 184, 0.2)' : 'rgba(100, 116, 139, 0.16)'

  return {
    tooltip: { trigger: 'item' },
    legend: {
      bottom: 0,
      icon: 'circle',
      itemWidth: 8,
      itemHeight: 8,
      textStyle: { color: labelColor, fontSize: 12 },
    },
    color: dark
      ? ['#4D7CFF', '#4ADE80', '#FBBF24', '#C084FC', '#38BDF8', '#818CF8']
      : ['#184CFF', '#16A34A', '#D97706', '#9333EA', '#0891B2', '#4F46E5'],
    series: [
      {
        type: 'pie',
        radius: ['52%', '74%'],
        center: ['50%', '43%'],
        avoidLabelOverlap: true,
        padAngle: 2,
        itemStyle: { borderRadius: 6, borderColor: sliceBorder, borderWidth: 2 },
        label: { show: true, formatter: '{b}', fontSize: 11.5, color: labelColor },
        data: models.length
          ? models.map((m: any) => ({ name: m.name, value: m.count }))
          : [{ name: '暂无调用', value: 1, itemStyle: { color: emptyColor } }],
      },
    ],
  }
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [o, r, t] = await Promise.all([
      dashboardApi.overview(),
      dashboardApi.recent(),
      dashboardApi.trend(),
    ])
    overview.value = o
    recent.value = r
    trend.value = t
  } catch (e: any) {
    error.value = e?.message || '加载失败'
  } finally {
    loading.value = false
  }
}

const quickActions = [
  {
    label: '创建对话工作流',
    desc: '支持多轮记忆与流式回复的 Chatflow',
    icon: 'chatSmile',
    to: '/workflows?create=chatflow',
    bg: 'var(--la-info-bg)',
    fg: 'var(--la-info-text)',
  },
  {
    label: '创建编排工作流',
    desc: '可视化 DAG 节点连线与自动化批处理',
    icon: 'flow',
    to: '/workflows?create=workflow',
    bg: 'rgba(79, 70, 229, 0.13)',
    fg: '#818CF8',
  },
  {
    label: '构建知识库',
    desc: '三步导入文档、切片向量化与召回测试',
    icon: 'book',
    to: '/knowledge/create',
    bg: 'rgba(8, 145, 178, 0.13)',
    fg: '#06B6D4',
  },
  {
    label: '接入模型',
    desc: '配置 DeepSeek 或 OpenAI 兼容服务',
    icon: 'cpu',
    to: '/models',
    bg: 'var(--la-success-bg)',
    fg: 'var(--la-success-text)',
  },
]

function openRun(run: any) {
  router.push({ name: 'logs', query: { run: run.id } })
}

onMounted(load)
</script>

<template>
  <div class="la-page">
    <PageHeader title="工作空间" subtitle="实时掌握应用运行指标、调用趋势与近期动态">
      <template #actions>
        <NButton :loading="loading" @click="load">
          <template #icon><LaIcon name="refresh" :size="14" /></template>
          刷新
        </NButton>
        <NButton type="primary" @click="router.push('/workflows?create=1')">
          <template #icon><LaIcon name="plus" :size="14" /></template>
          创建工作流
        </NButton>
      </template>
    </PageHeader>

    <!-- 错误态 -->
    <div v-if="error" class="la-card p-10 text-center" role="alert" aria-live="assertive">
      <div class="flex items-center justify-center gap-2 text-[14px]" style="color: var(--la-error-text)">
        <LaIcon name="warn" :size="15" />
        <span>{{ error }}</span>
      </div>
      <NButton class="mt-4" @click="load">重试</NButton>
    </div>

    <template v-else>
      <!-- 核心指标 -->
      <div class="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
        <StatCard label="工作流总数" :value="stats.workflows ?? 0" icon="flow" tone="indigo" :loading="loading" />
        <StatCard label="对话工作流" :value="stats.chatflows ?? 0" icon="chatSmile" tone="blue" :loading="loading" />
        <StatCard label="已发布工作流" :value="stats.published_workflows ?? 0" icon="zap" tone="green" :loading="loading" />
        <StatCard label="知识库" :value="stats.datasets ?? 0" icon="book" tone="teal" :loading="loading" />
        <StatCard label="累计运行" :value="formatNumber(stats.runs)" icon="history" tone="purple" :loading="loading" />
        <StatCard label="Token 消耗" :value="formatNumber(stats.tokens)" icon="chart" tone="orange" :loading="loading" />
      </div>

      <!-- 快捷工作台入口 -->
      <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 mt-4">
        <button
          v-for="q in quickActions"
          :key="q.label"
          type="button"
          class="la-tile p-4 flex items-center gap-3.5 group"
          @click="router.push(q.to)"
        >
          <span
            class="w-10 h-10 rounded-[8px] flex items-center justify-center shrink-0"
            :style="{ background: q.bg, color: q.fg }"
          >
            <LaIcon :name="q.icon" :size="19" />
          </span>
          <div class="min-w-0 flex-1">
            <div class="text-[14px] font-semibold text-ink truncate">{{ q.label }}</div>
            <div class="text-[12.5px] text-muted truncate mt-0.5">{{ q.desc }}</div>
          </div>
          <LaIcon
            name="arrowUpRight"
            :size="16"
            class="text-muted shrink-0 opacity-60 transition-transform duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-primary"
          />
        </button>
      </div>

      <!-- 非对称分析图表区（8 / 4） -->
      <div class="grid grid-cols-1 xl:grid-cols-12 gap-3 mt-4">
        <div class="la-card p-5 xl:col-span-8">
          <div class="flex items-center justify-between mb-2">
            <h2 class="text-[15px] font-semibold text-ink m-0 tracking-tight">应用调用趋势</h2>
            <span class="text-[12.5px] text-muted">近 7 天</span>
          </div>
          <VEcharts :options="trendOption" height="240px" label="近 7 天应用调用趋势折线图" />
        </div>
        <div class="la-card p-5 xl:col-span-4">
          <div class="flex items-center justify-between mb-2">
            <h2 class="text-[15px] font-semibold text-ink m-0 tracking-tight">模型使用分布</h2>
            <span class="text-[12.5px] text-muted">按调用次数</span>
          </div>
          <VEcharts :options="modelOption" height="240px" label="模型使用分布饼图" />
        </div>
      </div>

      <!-- 近期动态双栏 -->
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-3 mt-4">
        <div class="la-card overflow-hidden">
          <div class="flex items-center justify-between px-4 h-[48px]">
            <h2 class="text-[14.5px] font-semibold text-ink m-0 tracking-tight">最近编辑的工作流</h2>
            <button
              type="button"
              class="text-[13px] text-primary font-medium ios-press"
              @click="router.push('/workflows')"
            >
              查看全部
            </button>
          </div>
          <div v-if="loading" class="py-10 flex justify-center"><NSpin /></div>
          <EmptyState
            v-else-if="!recent.workflows?.length"
            compact
            icon="flow"
            title="还没有工作流"
            description="创建一个对话工作流或编排工作流，几分钟即可跑通第一次运行"
          >
            <NButton type="primary" @click="router.push('/workflows?create=1')">创建工作流</NButton>
          </EmptyState>
          <div v-else class="la-list border-t border-line">
            <div
              v-for="w in recent.workflows"
              :key="w.id"
              class="la-row cursor-pointer"
              @click="router.push(`/workflows/${w.id}`)"
            >
              <span
                class="w-8 h-8 rounded-[8px] flex items-center justify-center shrink-0 text-[15px]"
                :style="{ background: w.icon_bg || '#EEF2FF' }"
              >
                {{ w.icon || (w.mode === 'chatflow' ? '💬' : '⚡') }}
              </span>
              <div class="min-w-0 flex-1 ml-3">
                <div class="flex items-center gap-1.5">
                  <span class="text-[14px] font-medium text-ink truncate">{{ w.name }}</span>
                  <span class="text-[10.5px] px-1.5 py-0.5 rounded bg-inset text-muted shrink-0">
                    {{ w.mode === 'chatflow' ? '对话工作流' : '编排工作流' }}
                  </span>
                </div>
                <div class="text-[12px] text-muted mt-0.5 tabular-nums">
                  {{ w.node_count || 0 }} 个节点 · {{ formatDate(w.updated_at) }}
                </div>
              </div>
              <StatusTag :status="w.status" />
              <LaIcon name="chevronRight" :size="15" class="text-muted ml-2 opacity-60" />
            </div>
          </div>
        </div>

        <div class="la-card overflow-hidden">
          <div class="flex items-center justify-between px-4 h-[48px]">
            <h2 class="text-[14.5px] font-semibold text-ink m-0 tracking-tight">最近运行记录</h2>
            <button
              type="button"
              class="text-[13px] text-primary font-medium ios-press"
              @click="router.push('/logs')"
            >
              查看全部
            </button>
          </div>
          <div v-if="loading" class="py-10 flex justify-center"><NSpin /></div>
          <EmptyState
            v-else-if="!recent.runs?.length"
            compact
            icon="history"
            title="暂无运行记录"
            description="在 Agent 调试页发起一次对话，这里会记录耗时与 Token 消耗"
          />
          <div v-else class="la-list border-t border-line">
            <div
              v-for="r in recent.runs"
              :key="r.id"
              class="la-row cursor-pointer"
              @click="openRun(r)"
            >
              <div class="min-w-0 flex-1 pr-3">
                <div class="text-[14px] text-ink truncate">
                  {{ truncate(r.user_input, 48) || '（无输入）' }}
                </div>
                <div class="text-[12px] text-muted mt-0.5 tabular-nums">
                  {{ r.application_name }} · {{ formatDuration(r.duration_ms) }} · {{ r.total_tokens }} tokens
                </div>
              </div>
              <StatusTag :status="r.status" />
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
