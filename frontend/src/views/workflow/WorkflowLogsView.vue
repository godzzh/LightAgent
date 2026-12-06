<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  NButton,
  NDrawer,
  NDrawerContent,
  NInput,
  NPagination,
  NSelect,
  NSpin,
  NTabPane,
  NTabs,
  useMessage,
} from 'naive-ui'
import BlockIcon from '@/components/workflow/BlockIcon.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import { workflowApi } from '@/api/workflows'
import type { WorkflowRunDetail, WorkflowRunItem } from '@/types'
import { formatDate, formatDuration, formatNumber, truncate } from '@/utils/format'
import { renderMarkdown } from '@/utils/markdown'
import { WORKFLOW_DETAIL_KEY } from './workflowContext'

const route = useRoute()
const message = useMessage()
const detailCtx = inject(WORKFLOW_DETAIL_KEY, null)

const workflowId = computed(() => route.params.id as string)
const loading = ref(true)
const rows = ref<WorkflowRunItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(15)

const period = ref<'today' | '7d' | '30d' | '90d' | 'all'>('7d')
const statusFilter = ref<string>('all')
const sourceFilter = ref<string>('all')
const keyword = ref('')
let searchTimer: number | null = null

const drawerOpen = ref(false)
const detailLoading = ref(false)
const detail = ref<WorkflowRunDetail | null>(null)
const detailTab = ref<'result' | 'detail' | 'tracing'>('result')
const resultRenderMode = ref<'markdown' | 'json'>('markdown')
const expandedNodes = ref<Record<string, boolean>>({})

const sourceLabelMap: Record<string, string> = {
  webapp: 'Web 应用',
  api: '服务 API',
  debug: '画布调试',
}

function buildDateParams() {
  if (period.value === 'all') return {}
  const now = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  const fmt = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
  const end = fmt(now)
  const offsetMap: Record<string, number> = { today: 0, '7d': 6, '30d': 29, '90d': 89 }
  const startDt = new Date(now)
  startDt.setDate(startDt.getDate() - (offsetMap[period.value] ?? 6))
  return { start_at: fmt(startDt), end_at: end }
}

async function loadRuns() {
  loading.value = true
  try {
    const res = await workflowApi.runs(workflowId.value, {
      page: page.value,
      page_size: pageSize.value,
      status: statusFilter.value,
      source: sourceFilter.value,
      keyword: keyword.value.trim() || undefined,
      ...buildDateParams(),
    })
    rows.value = res.items
    total.value = res.total
  } finally {
    loading.value = false
  }
}

function onFilterChange() {
  page.value = 1
  loadRuns()
}

function onKeywordInput() {
  if (searchTimer) window.clearTimeout(searchTimer)
  searchTimer = window.setTimeout(() => {
    page.value = 1
    loadRuns()
  }, 400)
}

function summarizeInput(inputs?: Record<string, any>) {
  if (!inputs || !Object.keys(inputs).length) return '—'
  if (typeof inputs.query === 'string' && inputs.query.trim()) return truncate(inputs.query, 68)
  const firstKey = Object.keys(inputs)[0]
  const val = inputs[firstKey]
  const text = typeof val === 'string' ? val : JSON.stringify(val)
  return truncate(`${firstKey}: ${text}`, 68)
}

function extractPrimaryText(outputs?: Record<string, any>) {
  if (!outputs) return ''
  for (const k of ['answer', 'text', 'output', 'result']) {
    if (typeof outputs[k] === 'string' && outputs[k].trim()) return outputs[k]
  }
  return ''
}

async function openRow(row: WorkflowRunItem) {
  drawerOpen.value = true
  detailLoading.value = true
  detailTab.value = 'result'
  expandedNodes.value = {}
  try {
    detail.value = await workflowApi.runDetail(row.id)
  } finally {
    detailLoading.value = false
  }
}

function toggleNodeExpand(nodeId: string) {
  expandedNodes.value[nodeId] = !expandedNodes.value[nodeId]
}

async function copyJson(data: any, tip = '已复制') {
  const txt = typeof data === 'string' ? data : JSON.stringify(data, null, 2)
  await navigator.clipboard.writeText(txt)
  message.success(tip)
}

watch(workflowId, () => {
  page.value = 1
  loadRuns()
})

onMounted(loadRuns)
</script>

<template>
  <div class="h-full flex flex-col overflow-hidden bg-canvas">
    <!-- 顶部栏 -->
    <div class="px-6 pt-5 pb-3 shrink-0 border-b border-line bg-elevated/60">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 class="text-[19px] font-semibold text-ink m-0">日志</h1>
          <p class="text-[12.5px] text-muted mt-1 mb-0">
            {{
              detailCtx?.workflow.value?.mode === 'chatflow'
                ? '记录来自 Web 应用、API 与编排调试的全部对话工作流执行轨迹。'
                : '记录来自 Web 应用、API 与编排调试的全部工作流运行结果与节点耗时。'
            }}
          </p>
        </div>
        <NButton size="small" @click="loadRuns">
          <template #icon><LaIcon name="refresh" :size="14" /></template>
          刷新
        </NButton>
      </div>

      <!-- 筛选条（1:1 Dify workflow-log/filter） -->
      <div class="flex flex-wrap items-center gap-2.5 mt-4">
        <NSelect
          v-model:value="period"
          size="small"
          class="!w-[125px]"
          :options="[
            { label: '今天', value: 'today' },
            { label: '近 7 天', value: '7d' },
            { label: '近 30 天', value: '30d' },
            { label: '近 3 个月', value: '90d' },
            { label: '全部时间', value: 'all' },
          ]"
          @update:value="onFilterChange"
        />
        <NSelect
          v-model:value="statusFilter"
          size="small"
          class="!w-[115px]"
          :options="[
            { label: '全部状态', value: 'all' },
            { label: '成功', value: 'succeeded' },
            { label: '失败', value: 'failed' },
            { label: '运行中', value: 'running' },
          ]"
          @update:value="onFilterChange"
        />
        <NSelect
          v-model:value="sourceFilter"
          size="small"
          class="!w-[125px]"
          :options="[
            { label: '全部来源', value: 'all' },
            { label: 'Web 应用', value: 'webapp' },
            { label: '服务 API', value: 'api' },
            { label: '画布调试', value: 'debug' },
          ]"
          @update:value="onFilterChange"
        />
        <NInput
          v-model:value="keyword"
          size="small"
          clearable
          placeholder="搜索输入、输出、Run ID 或用户"
          class="!w-[250px]"
          @input="onKeywordInput"
          @clear="onFilterChange"
        >
          <template #prefix><LaIcon name="search" :size="13" class="text-muted" /></template>
        </NInput>
      </div>
    </div>

    <!-- 日志列表区 -->
    <div class="flex-1 min-h-0 overflow-y-auto px-6 py-4">
      <div v-if="loading" class="la-card p-12 flex justify-center"><NSpin /></div>

      <EmptyState
        v-else-if="!rows.length"
        class="la-card py-12"
        icon="logs"
        title="暂无运行日志"
        description="在「编排」中调试运行，或发布后通过 Web 应用与 API 调用后即可在此查看详细记录。"
      />

      <div v-else class="la-card overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full text-left border-collapse">
            <thead>
              <tr class="border-b border-line bg-subtle/60 text-[12px] font-medium text-muted">
                <th class="py-2.5 px-4 whitespace-nowrap">开始时间</th>
                <th class="py-2.5 px-3 whitespace-nowrap">状态</th>
                <th class="py-2.5 px-3">输入摘要</th>
                <th class="py-2.5 px-3 whitespace-nowrap">来源</th>
                <th class="py-2.5 px-3 whitespace-nowrap">运行时间</th>
                <th class="py-2.5 px-3 whitespace-nowrap">Tokens</th>
                <th class="py-2.5 px-4 whitespace-nowrap">用户</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-line text-[13px]">
              <tr
                v-for="row in rows"
                :key="row.id"
                class="hover:bg-subtle/60 cursor-pointer transition-colors"
                @click="openRow(row)"
              >
                <td class="py-3 px-4 whitespace-nowrap text-ink-2 text-[12.5px] tabular-nums">
                  {{ formatDate(row.created_at) }}
                </td>
                <td class="py-3 px-3 whitespace-nowrap">
                  <StatusTag :status="row.status" />
                </td>
                <td class="py-3 px-3 text-ink max-w-[340px] truncate">
                  {{ summarizeInput(row.inputs) }}
                </td>
                <td class="py-3 px-3 whitespace-nowrap">
                  <span class="px-2 py-0.5 rounded-[6px] text-[11.5px] bg-inset text-ink-2">
                    {{ sourceLabelMap[row.source] || row.source }}
                  </span>
                </td>
                <td class="py-3 px-3 whitespace-nowrap text-muted tabular-nums text-[12.5px]">
                  {{ formatDuration(row.duration_ms) }}
                </td>
                <td class="py-3 px-3 whitespace-nowrap text-muted tabular-nums text-[12.5px]">
                  {{ formatNumber(row.total_tokens) }}
                </td>
                <td class="py-3 px-4 whitespace-nowrap text-muted text-[12px] max-w-[140px] truncate">
                  {{ row.end_user_id || 'anonymous' }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div
          v-if="total > pageSize"
          class="px-4 py-3 border-t border-line flex items-center justify-between bg-subtle/30"
        >
          <span class="text-[12px] text-muted">共 {{ total }} 条记录</span>
          <NPagination
            v-model:page="page"
            :page-size="pageSize"
            :item-count="total"
            size="small"
            @update:page="loadRuns"
          />
        </div>
      </div>
    </div>

    <!-- 详情抽屉（Dify 结果 / 详情 / 追踪 三标签） -->
    <NDrawer v-model:show="drawerOpen" :width="620" placement="right">
      <NDrawerContent :title="detail ? `运行详情 · ${detail.run.id.slice(0, 8)}` : '运行详情'" closable>
        <div v-if="detailLoading" class="py-16 flex justify-center"><NSpin /></div>
        <template v-else-if="detail">
          <!-- 顶部摘要卡片 -->
          <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5 mb-4">
            <div class="p-2.5 rounded-[9px] bg-subtle border border-line">
              <div class="text-[11px] text-muted">执行状态</div>
              <div class="mt-1"><StatusTag :status="detail.run.status" /></div>
            </div>
            <div class="p-2.5 rounded-[9px] bg-subtle border border-line">
              <div class="text-[11px] text-muted">运行耗时</div>
              <div class="text-[13.5px] font-semibold text-ink mt-1 tabular-nums">
                {{ formatDuration(detail.run.duration_ms) }}
              </div>
            </div>
            <div class="p-2.5 rounded-[9px] bg-subtle border border-line">
              <div class="text-[11px] text-muted">Total Tokens</div>
              <div class="text-[13.5px] font-semibold text-ink mt-1 tabular-nums">
                {{ formatNumber(detail.run.total_tokens) }}
              </div>
            </div>
            <div class="p-2.5 rounded-[9px] bg-subtle border border-line">
              <div class="text-[11px] text-muted">来源 / 版本</div>
              <div class="text-[12.5px] font-medium text-ink mt-1">
                {{ sourceLabelMap[detail.run.source] || detail.run.source }}
                <span v-if="detail.run.workflow_version"> · v{{ detail.run.workflow_version }}</span>
              </div>
            </div>
          </div>

          <NTabs v-model:value="detailTab" type="line" animated>
            <!-- Tab 1：结果 -->
            <NTabPane name="result" tab="结果">
              <div class="space-y-3 pt-2">
                <div
                  v-if="detail.run.error"
                  role="alert"
                  class="p-3 rounded-[9px] border border-red-400/30 bg-red-500/10 text-[12.5px] text-red-500"
                >
                  {{ detail.run.error }}
                </div>

                <div class="flex items-center justify-between">
                  <div class="inline-flex p-0.5 rounded-[7px] bg-inset border border-line">
                    <button
                      type="button"
                      class="px-2.5 py-1 rounded-[5px] text-[12px]"
                      :class="resultRenderMode === 'markdown' ? 'bg-elevated text-ink font-medium shadow-xs' : 'text-muted'"
                      @click="resultRenderMode = 'markdown'"
                    >
                      文本预览
                    </button>
                    <button
                      type="button"
                      class="px-2.5 py-1 rounded-[5px] text-[12px]"
                      :class="resultRenderMode === 'json' ? 'bg-elevated text-ink font-medium shadow-xs' : 'text-muted'"
                      @click="resultRenderMode = 'json'"
                    >
                      JSON 原始输出
                    </button>
                  </div>
                  <NButton size="tiny" @click="copyJson(detail.run.outputs, '输出结果已复制')">
                    <template #icon><LaIcon name="copy" :size="12" /></template>
                    复制结果
                  </NButton>
                </div>

                <div
                  v-if="resultRenderMode === 'markdown' && extractPrimaryText(detail.run.outputs)"
                  class="la-md p-4 rounded-[10px] bg-subtle border border-line text-[13.5px] leading-[1.65]"
                  v-html="renderMarkdown(extractPrimaryText(detail.run.outputs))"
                />
                <pre
                  v-else
                  class="p-3.5 rounded-[10px] bg-subtle border border-line text-[12px] text-ink font-mono overflow-x-auto m-0"
                >{{ JSON.stringify(detail.run.outputs || {}, null, 2) }}</pre>
              </div>
            </NTabPane>

            <!-- Tab 2：详情 -->
            <NTabPane name="detail" tab="详情">
              <div class="space-y-4 pt-2">
                <div>
                  <div class="flex items-center justify-between mb-1.5">
                    <span class="text-[12.5px] font-semibold text-ink">输入 (INPUT)</span>
                    <NButton size="tiny" quaternary @click="copyJson(detail.run.inputs)">复制</NButton>
                  </div>
                  <pre class="p-3 rounded-[9px] bg-subtle border border-line text-[12px] font-mono overflow-x-auto m-0">{{ JSON.stringify(detail.run.inputs || {}, null, 2) }}</pre>
                </div>

                <div>
                  <div class="flex items-center justify-between mb-1.5">
                    <span class="text-[12.5px] font-semibold text-ink">输出 (OUTPUT)</span>
                    <NButton size="tiny" quaternary @click="copyJson(detail.run.outputs)">复制</NButton>
                  </div>
                  <pre class="p-3 rounded-[9px] bg-subtle border border-line text-[12px] font-mono overflow-x-auto m-0">{{ JSON.stringify(detail.run.outputs || {}, null, 2) }}</pre>
                </div>

                <div class="p-3.5 rounded-[10px] bg-subtle border border-line space-y-2 text-[12.5px]">
                  <div class="font-semibold text-ink">元数据</div>
                  <div class="grid grid-cols-2 gap-y-1.5 gap-x-4 text-[12px]">
                    <div class="text-muted">运行 ID</div>
                    <div class="text-ink font-mono truncate">{{ detail.run.id }}</div>
                    <div class="text-muted">终端用户</div>
                    <div class="text-ink truncate">{{ detail.run.end_user_id || 'anonymous' }}</div>
                    <div class="text-muted">会话 ID</div>
                    <div class="text-ink font-mono truncate">{{ detail.run.conversation_id || '—' }}</div>
                    <div class="text-muted">Prompt / Completion</div>
                    <div class="text-ink tabular-nums">
                      {{ detail.run.prompt_tokens || 0 }} / {{ detail.run.completion_tokens || 0 }}
                    </div>
                    <div class="text-muted">创建时间</div>
                    <div class="text-ink">{{ formatDate(detail.run.created_at) }}</div>
                  </div>
                </div>
              </div>
            </NTabPane>

            <!-- Tab 3：追踪 -->
            <NTabPane name="tracing" :tab="`追踪 (${detail.nodes.length})`">
              <div class="space-y-2 pt-2">
                <div
                  v-if="!detail.nodes.length"
                  class="py-8 text-center text-[12.5px] text-muted bg-subtle rounded-[10px] border border-line"
                >
                  暂无节点级追踪记录
                </div>
                <div
                  v-for="node in detail.nodes"
                  :key="node.node_id"
                  class="rounded-[10px] border border-line bg-subtle/70 overflow-hidden"
                >
                  <button
                    type="button"
                    class="w-full flex items-center justify-between gap-2 px-3 py-2.5 text-left hover:bg-inset/70 transition-colors"
                    @click="toggleNodeExpand(node.node_id)"
                  >
                    <div class="flex items-center gap-2 min-w-0">
                      <BlockIcon :type="node.node_type" size="sm" />
                      <span class="text-[13px] font-medium text-ink truncate">{{ node.title || node.node_id }}</span>
                      <StatusTag :status="node.status" />
                    </div>
                    <div class="flex items-center gap-2 shrink-0 text-[12px] text-muted">
                      <span class="tabular-nums">{{ formatDuration(node.duration_ms) }}</span>
                      <LaIcon :name="expandedNodes[node.node_id] ? 'chevronDown' : 'chevronRight'" :size="14" />
                    </div>
                  </button>

                  <div v-if="expandedNodes[node.node_id]" class="px-3 pb-3 pt-1 space-y-2 border-t border-line bg-elevated">
                    <div v-if="node.error" class="p-2 rounded bg-red-500/10 text-[12px] text-red-500">
                      {{ node.error }}
                    </div>
                    <div v-if="node.inputs && Object.keys(node.inputs).length">
                      <div class="text-[11px] font-medium text-muted mb-1">输入</div>
                      <pre class="p-2 rounded bg-subtle text-[11.5px] font-mono overflow-x-auto m-0">{{ JSON.stringify(node.inputs, null, 2) }}</pre>
                    </div>
                    <div>
                      <div class="text-[11px] font-medium text-muted mb-1">输出</div>
                      <pre class="p-2 rounded bg-subtle text-[11.5px] font-mono overflow-x-auto m-0">{{ JSON.stringify(node.outputs || {}, null, 2) }}</pre>
                    </div>
                  </div>
                </div>
              </div>
            </NTabPane>
          </NTabs>
        </template>
      </NDrawerContent>
    </NDrawer>
  </div>
</template>
