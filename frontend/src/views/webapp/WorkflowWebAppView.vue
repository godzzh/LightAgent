<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NButton, NInput, NInputNumber, NProgress, NSpin, NSwitch, useMessage } from 'naive-ui'
import BlockIcon from '@/components/workflow/BlockIcon.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import { getOrCreateWebAppUserId, webappApi } from '@/api/webapp'
import type { WebAppMeta } from '@/types'
import { useThemeStore } from '@/stores/theme'
import { formatDate, formatDuration, formatNumber } from '@/utils/format'
import { handleMarkdownCopyClick, renderMarkdown } from '@/utils/markdown'

interface StepTrace {
  node_id: string
  node_type: string
  title: string
  status: 'running' | 'succeeded' | 'failed'
  duration_ms?: number
  error?: string
}

interface BatchTask {
  index: number
  inputs: Record<string, any>
  status: 'pending' | 'running' | 'succeeded' | 'failed'
  text: string
  outputs?: Record<string, any>
  error?: string
  duration_ms?: number
  expanded?: boolean
}

interface SavedResultItem {
  id: string
  inputs: Record<string, any>
  text: string
  outputs: Record<string, any>
  created_at: string
}

const route = useRoute()
const router = useRouter()
const message = useMessage()
const themeStore = useThemeStore()

const siteToken = computed(() => route.params.token as string)
const endUserId = computed(() => getOrCreateWebAppUserId(siteToken.value))

const loading = ref(true)
const loadError = ref('')
const meta = ref<WebAppMeta | null>(null)
const currentTab = ref<'create' | 'batch' | 'saved'>('create')

const formInputs = reactive<Record<string, any>>({})
const running = ref(false)
const streamText = ref('')
const streamReasoning = ref('')
const reasoningOpen = ref(true)
const runOutputs = ref<Record<string, any> | null>(null)
const runError = ref('')
const runDuration = ref(0)
const runTokens = ref(0)
const steps = ref<StepTrace[]>([])
const stepsExpanded = ref(false)
const resultMode = ref<'markdown' | 'json'>('markdown')
const resultScrollRef = ref<HTMLDivElement | null>(null)
const isDraggingCsv = ref(false)
let streamHandle: { abort: () => void } | null = null

// 批量运行状态
const csvInput = ref<HTMLInputElement | null>(null)
const batchTasks = ref<BatchTask[]>([])
const batchRunning = ref(false)
const batchAbort = ref(false)

// 本地收藏结果
const savedList = ref<SavedResultItem[]>([])
const selectedSavedId = ref('')

const displayTitle = computed(() => meta.value?.site_config?.title || meta.value?.name || 'Web 应用')
const displayDesc = computed(() => meta.value?.site_config?.description || meta.value?.description || '')
const showWorkflowSteps = computed(() => meta.value?.site_config?.show_workflow_steps !== false)
const startParams = computed(() => meta.value?.start_params || [])

const primaryOutputText = computed(() => {
  if (streamText.value) return streamText.value
  const out = runOutputs.value
  if (!out) return ''
  for (const k of ['answer', 'text', 'output', 'result']) {
    if (typeof out[k] === 'string' && out[k].trim()) return out[k]
  }
  return ''
})

const activeRunningStep = computed(() => steps.value.find((s) => s.status === 'running'))

const selectedSavedItem = computed(
  () => savedList.value.find((x) => x.id === selectedSavedId.value) || savedList.value[0] || null,
)

const batchDoneCount = computed(
  () => batchTasks.value.filter((t) => t.status === 'succeeded' || t.status === 'failed').length,
)
const batchPercent = computed(() =>
  batchTasks.value.length ? Math.round((batchDoneCount.value / batchTasks.value.length) * 100) : 0,
)

function savedStorageKey() {
  return `la_webapp_saved_${siteToken.value}`
}

function loadSaved() {
  try {
    const raw = localStorage.getItem(savedStorageKey())
    savedList.value = raw ? JSON.parse(raw) : []
    selectedSavedId.value = savedList.value[0]?.id || ''
  } catch {
    savedList.value = []
    selectedSavedId.value = ''
  }
}

function persistSaved() {
  localStorage.setItem(savedStorageKey(), JSON.stringify(savedList.value.slice(0, 50)))
}

function resetForm() {
  for (const p of startParams.value) {
    if (p.type === 'number') formInputs[p.name] = p.default ?? 0
    else if (p.type === 'boolean') formInputs[p.name] = Boolean(p.default)
    else formInputs[p.name] = p.default ?? ''
  }
}

function scrollResultToBottom() {
  nextTick(() => {
    const el = resultScrollRef.value
    if (!el) return
    if (el.scrollHeight - el.scrollTop - el.clientHeight <= 120) {
      el.scrollTop = el.scrollHeight
    }
  })
}

async function initMeta() {
  loading.value = true
  loadError.value = ''
  try {
    const data = await webappApi.meta(siteToken.value)
    if (data.mode === 'chatflow') {
      router.replace(`/app/chat/${siteToken.value}`)
      return
    }
    meta.value = data
    document.title = `${data.site_config?.title || data.name} · Web 应用`
    resetForm()
    loadSaved()
  } catch (e: any) {
    loadError.value = e?.message || 'Web 应用无法访问'
  } finally {
    loading.value = false
  }
}

function buildPayloadInputs() {
  const res: Record<string, any> = {}
  for (const p of startParams.value) {
    const val = formInputs[p.name]
    if (p.required && (val === undefined || val === null || String(val).trim() === '')) {
      throw new Error(`请填写必填参数「${p.description || p.name}」`)
    }
    if (p.type === 'number') res[p.name] = Number(val ?? 0)
    else if (p.type === 'boolean') res[p.name] = Boolean(val)
    else res[p.name] = val ?? ''
  }
  return res
}

function startRun() {
  if (running.value) return
  let payloadInputs: Record<string, any>
  try {
    payloadInputs = buildPayloadInputs()
  } catch (e: any) {
    message.warning(e.message)
    return
  }

  running.value = true
  streamText.value = ''
  streamReasoning.value = ''
  reasoningOpen.value = true
  runOutputs.value = null
  runError.value = ''
  runDuration.value = 0
  runTokens.value = 0
  steps.value = []

  const started = Date.now()
  streamHandle = webappApi.runStream(
    siteToken.value,
    { inputs: payloadInputs, end_user_id: endUserId.value },
    {
      onEvent: (ev) => {
        const d = ev.data || {}
        if (ev.event === 'node_started') {
          if (!steps.value.some((s) => s.node_id === d.node_id)) {
            steps.value.push({
              node_id: d.node_id,
              node_type: d.node_type || 'llm',
              title: d.title || d.node_id,
              status: 'running',
            })
          }
        } else if (ev.event === 'node_reasoning') {
          streamReasoning.value += d.content || ''
          scrollResultToBottom()
        } else if (ev.event === 'node_token') {
          streamText.value += d.content || ''
          scrollResultToBottom()
        } else if (ev.event === 'node_completed') {
          const st = steps.value.find((s) => s.node_id === d.node_id)
          if (st) {
            st.status = 'succeeded'
            st.duration_ms = d.duration_ms
          }
          if (
            d.node_type === 'answer' &&
            typeof d.outputs?.answer === 'string' &&
            d.outputs.answer.trim() &&
            d.outputs.answer !== streamText.value
          ) {
            streamText.value = d.outputs.answer
            scrollResultToBottom()
          }
        } else if (ev.event === 'node_failed') {
          const st = steps.value.find((s) => s.node_id === d.node_id)
          if (st) {
            st.status = 'failed'
            st.error = d.error
          }
        } else if (ev.event === 'run_completed') {
          runOutputs.value = d.outputs || {}
          runDuration.value = d.duration_ms || Date.now() - started
          runTokens.value = d.usage?.total_tokens || 0
        } else if (ev.event === 'run_error' || ev.event === 'run_failed') {
          runError.value = d.message || '执行失败'
        }
      },
      onError: (err) => {
        runError.value = err.message
        running.value = false
      },
      onClose: () => {
        running.value = false
        streamHandle = null
      },
    },
  )
}

function stopRun() {
  streamHandle?.abort()
  running.value = false
}

function onFormKeydown(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
    e.preventDefault()
    startRun()
  }
}

async function copyOutput(txt?: string) {
  const content = txt ?? (primaryOutputText.value || JSON.stringify(runOutputs.value || {}, null, 2))
  if (!content) return
  await navigator.clipboard.writeText(content)
  message.success('已复制结果')
}

function saveCurrentResult() {
  if (!runOutputs.value && !streamText.value) return
  const item: SavedResultItem = {
    id: `save_${Date.now().toString(36)}`,
    inputs: { ...formInputs },
    text: primaryOutputText.value,
    outputs: runOutputs.value || {},
    created_at: new Date().toISOString(),
  }
  savedList.value.unshift(item)
  selectedSavedId.value = item.id
  persistSaved()
  message.success('已保存到「已保存」列表')
}

function deleteSaved(id: string) {
  savedList.value = savedList.value.filter((x) => x.id !== id)
  if (selectedSavedId.value === id) {
    selectedSavedId.value = savedList.value[0]?.id || ''
  }
  persistSaved()
}

function onMarkdownClick(e: MouseEvent) {
  handleMarkdownCopyClick(e, () => message.success('已复制代码'))
}

function downloadCsvTemplate() {
  const headers = startParams.value.length ? startParams.value.map((p) => p.name) : ['query']
  const sample = headers.map((h) => `"示例-${h}"`).join(',')
  const csv = `\uFEFF${headers.join(',')}\n${sample}\n`
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${displayTitle.value}-template.csv`
  a.click()
  URL.revokeObjectURL(url)
}

function parseCsvLine(line: string): string[] {
  const out: string[] = []
  let cur = ''
  let inQuotes = false
  for (let i = 0; i < line.length; i++) {
    const ch = line[i]
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        cur += '"'
        i++
      } else {
        inQuotes = !inQuotes
      }
    } else if (ch === ',' && !inQuotes) {
      out.push(cur.trim())
      cur = ''
    } else {
      cur += ch
    }
  }
  out.push(cur.trim())
  return out
}

async function processCsvFile(file: File) {
  const text = (await file.text()).replace(/^\uFEFF/, '')
  const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0)
  if (lines.length < 2) {
    message.warning('CSV 至少需要表头和一行数据')
    return
  }
  const headers = parseCsvLine(lines[0])
  const tasks: BatchTask[] = []
  for (let i = 1; i < lines.length; i++) {
    const cells = parseCsvLine(lines[i])
    const obj: Record<string, any> = {}
    headers.forEach((h, idx) => {
      obj[h] = cells[idx] ?? ''
    })
    tasks.push({ index: i, inputs: obj, status: 'pending', text: '', expanded: false })
  }
  batchTasks.value = tasks
  message.success(`已解析 ${tasks.length} 条待运行任务`)
}

async function onCsvSelected(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (!file) return
  try {
    await processCsvFile(file)
  } finally {
    if (csvInput.value) csvInput.value.value = ''
  }
}

async function onCsvDrop(e: DragEvent) {
  isDraggingCsv.value = false
  const file = e.dataTransfer?.files?.[0]
  if (!file) return
  if (!file.name.toLowerCase().endsWith('.csv')) {
    message.warning('请上传 .csv 格式文件')
    return
  }
  await processCsvFile(file)
}

async function executeBatch(onlyFailed = false) {
  if (batchRunning.value || !batchTasks.value.length) return
  batchRunning.value = true
  batchAbort.value = false
  try {
    for (const task of batchTasks.value) {
      if (batchAbort.value) break
      if (onlyFailed && task.status !== 'failed') continue
      if (!onlyFailed && task.status === 'succeeded') continue
      task.status = 'running'
      task.error = ''
      const t0 = Date.now()
      try {
        const res = await webappApi.run(siteToken.value, {
          inputs: task.inputs,
          end_user_id: endUserId.value,
        })
        task.status = 'succeeded'
        task.outputs = res.outputs || {}
        task.duration_ms = res.duration_ms || Date.now() - t0
        const outs = res.outputs || {}
        task.text =
          outs.answer || outs.text || outs.output || outs.result || JSON.stringify(outs, null, 2)
      } catch (err: any) {
        task.status = 'failed'
        task.error = err?.message || '执行失败'
        task.duration_ms = Date.now() - t0
      }
    }
  } finally {
    batchRunning.value = false
  }
}

function exportBatchCsv() {
  const esc = (v: any) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const header = ['序号', '状态', '输入', '输出', '错误信息', '耗时(ms)']
  const rows = batchTasks.value.map((t) =>
    [t.index, t.status, JSON.stringify(t.inputs), t.text, t.error || '', t.duration_ms || 0]
      .map(esc)
      .join(','),
  )
  const blob = new Blob([`\uFEFF${header.join(',')}\n${rows.join('\n')}`], {
    type: 'text/csv;charset=utf-8;',
  })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${displayTitle.value}-results.csv`
  a.click()
  URL.revokeObjectURL(url)
}

watch(siteToken, initMeta)
onMounted(initMeta)
onBeforeUnmount(() => streamHandle?.abort())
</script>

<template>
  <div class="h-screen w-screen overflow-hidden flex flex-col bg-canvas text-ink">
    <!-- 加载态 -->
    <div v-if="loading" class="flex-1 flex flex-col items-center justify-center gap-3">
      <NSpin size="large" />
      <span class="text-[13px] text-muted">正在加载工作流应用…</span>
    </div>

    <!-- 异常状态页 -->
    <div v-else-if="loadError" class="flex-1 flex items-center justify-center p-6">
      <div class="la-card max-w-[440px] w-full p-8 text-center space-y-4">
        <div class="w-12 h-12 rounded-2xl bg-inset mx-auto flex items-center justify-center text-muted">
          <LaIcon name="warn" :size="24" />
        </div>
        <div class="space-y-1.5">
          <h1 class="text-[18px] font-semibold text-ink m-0">无法访问该 Web 应用</h1>
          <p class="text-[13.5px] text-muted m-0">{{ loadError }}</p>
        </div>
        <NButton size="small" @click="initMeta">
          <template #icon><LaIcon name="refresh" :size="14" /></template>
          重新加载
        </NButton>
      </div>
    </div>

    <template v-else-if="meta">
      <!-- 顶部单行应用栏 -->
      <header class="h-[56px] shrink-0 px-4 sm:px-6 border-b border-line bg-elevated/90 backdrop-blur-md flex items-center justify-between gap-4">
        <div class="flex items-center gap-3 min-w-0">
          <span
            class="w-8 h-8 rounded-[9px] shrink-0 flex items-center justify-center text-[17px] border border-black/5 shadow-[inset_0_1px_0_rgba(255,255,255,0.4)]"
            :style="{ background: meta.icon_bg || '#EEF2FF' }"
          >
            {{ meta.icon || '⚡' }}
          </span>
          <h1 class="text-[15px] font-semibold text-ink truncate m-0">{{ displayTitle }}</h1>
          <span v-if="meta.version" class="hidden sm:inline-block text-[11.5px] text-muted tabular-nums">
            v{{ meta.version }}
          </span>
        </div>

        <!-- 分段模式切换 -->
        <div class="inline-flex p-1 rounded-[9px] bg-inset border border-line shrink-0">
          <button
            v-for="tab in [
              { key: 'create', label: '单次运行' },
              { key: 'batch', label: '批量运行' },
              { key: 'saved', label: `已保存 (${savedList.length})` },
            ]"
            :key="tab.key"
            type="button"
            class="px-3 h-7 rounded-[6px] text-[12.5px] font-medium transition-colors"
            :class="
              currentTab === tab.key
                ? 'bg-elevated text-ink shadow-xs font-semibold'
                : 'text-muted hover:text-ink'
            "
            @click="currentTab = tab.key as any"
          >
            {{ tab.label }}
          </button>
        </div>

        <button
          type="button"
          class="w-8 h-8 rounded-[8px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset shrink-0"
          :title="themeStore.isDark ? '切换浅色模式' : '切换深色模式'"
          @click="themeStore.toggle()"
        >
          <LaIcon :name="themeStore.isDark ? 'sun' : 'moon'" :size="16" />
        </button>
      </header>

      <!-- 主工作区 -->
      <div class="flex-1 min-h-0 flex flex-col md:flex-row overflow-hidden">
        <!-- 左侧参数 / 控制栏 -->
        <aside class="w-full md:w-[400px] lg:w-[420px] shrink-0 border-b md:border-b-0 md:border-r border-line bg-elevated flex flex-col max-h-[48vh] md:max-h-none">
          <div class="flex-1 min-h-0 overflow-y-auto p-5" @keydown="onFormKeydown">
            <!-- Tab 1: 单次运行 -->
            <template v-if="currentTab === 'create'">
              <p v-if="displayDesc" class="text-[13px] text-muted mt-0 mb-4 leading-relaxed">
                {{ displayDesc }}
              </p>

              <div v-if="!startParams.length" class="p-4 rounded-[10px] bg-subtle border border-line text-[13px] text-muted">
                该工作流无需填写额外输入参数，可直接点击下方「开始运行」。
              </div>
              <div v-else class="space-y-4">
                <div v-for="p in startParams" :key="p.name">
                  <label class="flex items-center gap-1 text-[13px] font-medium text-ink mb-1.5">
                    <span>{{ p.description || p.name }}</span>
                    <span v-if="p.required" class="text-red-500">*</span>
                  </label>
                  <NInputNumber
                    v-if="p.type === 'number'"
                    v-model:value="formInputs[p.name]"
                    class="w-full"
                    :placeholder="`请输入 ${p.name}`"
                  />
                  <div v-else-if="p.type === 'boolean'" class="flex items-center gap-2">
                    <NSwitch v-model:value="formInputs[p.name]" :round="false" />
                    <span class="text-[13px] text-muted">{{ formInputs[p.name] ? '是' : '否' }}</span>
                  </div>
                  <NInput
                    v-else
                    v-model:value="formInputs[p.name]"
                    type="textarea"
                    :autosize="{ minRows: 2, maxRows: 7 }"
                    :placeholder="`请输入 ${p.description || p.name}`"
                  />
                </div>
              </div>
            </template>

            <!-- Tab 2: 批量运行 -->
            <template v-else-if="currentTab === 'batch'">
              <div class="space-y-4">
                <div class="p-4 rounded-[10px] bg-subtle border border-line space-y-2.5">
                  <div class="text-[13.5px] font-medium text-ink">1. 下载并填写 CSV 模板</div>
                  <p class="text-[12.5px] text-muted m-0 leading-relaxed">
                    表头对应工作流开始节点的输入变量，每行代表一次独立执行。
                  </p>
                  <NButton size="small" @click="downloadCsvTemplate">
                    <template #icon><LaIcon name="download" :size="14" /></template>
                    下载 CSV 模板
                  </NButton>
                </div>

                <div
                  class="p-5 rounded-[12px] border border-dashed transition-colors text-center space-y-2.5 cursor-pointer"
                  :class="isDraggingCsv ? 'border-primary bg-primary/5' : 'border-line bg-subtle hover:border-primary/50'"
                  @dragover.prevent="isDraggingCsv = true"
                  @dragleave="isDraggingCsv = false"
                  @drop.prevent="onCsvDrop"
                  @click="csvInput?.click()"
                >
                  <input ref="csvInput" type="file" accept=".csv" class="hidden" @change="onCsvSelected" />
                  <div class="w-10 h-10 rounded-xl bg-elevated border border-line mx-auto flex items-center justify-center text-muted">
                    <LaIcon name="upload" :size="18" />
                  </div>
                  <div class="text-[13.5px] font-medium text-ink">2. 拖放或点击上传 CSV 文件</div>
                  <div class="text-[12px] text-muted">
                    <span v-if="batchTasks.length" class="text-primary font-medium">
                      已就绪 {{ batchTasks.length }} 条任务
                    </span>
                    <span v-else>仅支持 .csv 格式</span>
                  </div>
                </div>
              </div>
            </template>

            <!-- Tab 3: 已保存列表 -->
            <template v-else>
              <div v-if="!savedList.length" class="py-12 text-center text-[13px] text-muted">
                暂无保存的结果，运行生成后点击右上角「保存」即可收藏到这里。
              </div>
              <div v-else class="space-y-2">
                <div
                  v-for="item in savedList"
                  :key="item.id"
                  class="group p-3.5 rounded-[10px] border cursor-pointer transition-colors space-y-1.5"
                  :class="
                    selectedSavedItem?.id === item.id
                      ? 'border-primary bg-primary/5'
                      : 'border-line bg-subtle/50 hover:bg-subtle'
                  "
                  @click="selectedSavedId = item.id"
                >
                  <div class="flex items-center justify-between gap-2">
                    <span class="text-[11.5px] text-muted tabular-nums">{{ formatDate(item.created_at) }}</span>
                    <button
                      type="button"
                      class="w-6 h-6 rounded flex items-center justify-center text-muted hover:text-red-500 hover:bg-elevated"
                      title="删除"
                      @click.stop="deleteSaved(item.id)"
                    >
                      <LaIcon name="trash" :size="12" />
                    </button>
                  </div>
                  <div class="text-[13px] text-ink line-clamp-2 leading-snug">
                    {{ item.text || JSON.stringify(item.outputs) }}
                  </div>
                </div>
              </div>
            </template>
          </div>

          <!-- 左侧底部固定操作栏 -->
          <div v-if="currentTab !== 'saved'" class="p-4 border-t border-line bg-elevated space-y-2">
            <div v-if="currentTab === 'create'" class="flex items-center gap-2">
              <NButton @click="resetForm">重置</NButton>
              <NButton v-if="!running" type="primary" class="flex-1" @click="startRun">
                <template #icon><LaIcon name="play" :size="14" /></template>
                开始运行
              </NButton>
              <NButton v-else type="error" class="flex-1" @click="stopRun">
                <template #icon><LaIcon name="stop" :size="14" /></template>
                停止生成
              </NButton>
            </div>
            <div v-else-if="currentTab === 'batch'" class="flex items-center gap-2">
              <NButton
                v-if="!batchRunning"
                type="primary"
                block
                :disabled="!batchTasks.length"
                @click="executeBatch(false)"
              >
                <template #icon><LaIcon name="play" :size="14" /></template>
                开始批量运行
              </NButton>
              <NButton v-else type="error" block @click="batchAbort = true">
                停止批量任务
              </NButton>
            </div>
          </div>
        </aside>

        <!-- 右侧结果阅读舞台 -->
        <main
          ref="resultScrollRef"
          class="flex-1 min-w-0 h-full overflow-y-auto px-5 sm:px-8 py-6 bg-surface"
          @click="onMarkdownClick"
        >
          <!-- 批量运行结果区 -->
          <template v-if="currentTab === 'batch'">
            <div v-if="!batchTasks.length" class="h-full flex flex-col items-center justify-center text-center text-muted">
              <LaIcon name="table" :size="36" class="mb-3 opacity-50" />
              <div class="text-[15px] font-medium text-ink">批量生成结果将展示在这里</div>
              <div class="text-[13px] mt-1">请在左侧下载模板并上传 CSV 后开始运行</div>
            </div>

            <div v-else class="max-w-[860px] mx-auto space-y-4">
              <div class="la-card p-4 flex flex-wrap items-center justify-between gap-3">
                <div class="flex-1 min-w-[200px] space-y-1.5">
                  <div class="flex items-center justify-between text-[13px]">
                    <span class="font-medium text-ink">执行进度 ({{ batchDoneCount }} / {{ batchTasks.length }})</span>
                    <span class="text-muted tabular-nums">{{ batchPercent }}%</span>
                  </div>
                  <NProgress type="line" :percentage="batchPercent" :show-indicator="false" />
                </div>
                <div class="flex items-center gap-2">
                  <NButton
                    v-if="batchTasks.some((t) => t.status === 'failed') && !batchRunning"
                    size="small"
                    @click="executeBatch(true)"
                  >
                    重试失败项
                  </NButton>
                  <NButton size="small" type="primary" :disabled="!batchDoneCount" @click="exportBatchCsv">
                    <template #icon><LaIcon name="download" :size="14" /></template>
                    导出结果 CSV
                  </NButton>
                </div>
              </div>

              <div v-for="task in batchTasks" :key="task.index" class="la-card p-4 space-y-2.5">
                <div class="flex items-center justify-between text-[13px]">
                  <span class="font-semibold text-ink">任务 #{{ task.index }}</span>
                  <div class="flex items-center gap-2.5">
                    <span v-if="task.duration_ms" class="text-muted tabular-nums text-[12px]">
                      {{ formatDuration(task.duration_ms) }}
                    </span>
                    <span
                      class="px-2 py-0.5 rounded-full text-[11.5px] font-medium"
                      :class="
                        task.status === 'succeeded'
                          ? 'bg-emerald-500/15 text-emerald-500'
                          : task.status === 'failed'
                            ? 'bg-red-500/15 text-red-500'
                            : task.status === 'running'
                              ? 'bg-primary/15 text-primary'
                              : 'bg-inset text-muted'
                      "
                    >
                      {{
                        task.status === 'succeeded'
                          ? '成功'
                          : task.status === 'failed'
                            ? '失败'
                            : task.status === 'running'
                              ? '运行中'
                              : '排队中'
                      }}
                    </span>
                  </div>
                </div>
                <div class="text-[12px] text-muted font-mono truncate">
                  输入：{{ JSON.stringify(task.inputs) }}
                </div>
                <div v-if="task.error" class="text-[13px] text-red-500">{{ task.error }}</div>
                <div
                  v-else-if="task.text"
                  class="text-[13.5px] text-ink whitespace-pre-wrap bg-subtle p-3 rounded-[8px] border border-line"
                  :class="task.expanded ? '' : 'line-clamp-5'"
                >
                  {{ task.text }}
                </div>
                <button
                  v-if="task.text && task.text.length > 240"
                  type="button"
                  class="text-[12px] text-primary hover:underline"
                  @click="task.expanded = !task.expanded"
                >
                  {{ task.expanded ? '收起内容' : '展开全部' }}
                </button>
              </div>
            </div>
          </template>

          <!-- 已保存详情阅读区 -->
          <template v-else-if="currentTab === 'saved'">
            <div v-if="!selectedSavedItem" class="h-full flex flex-col items-center justify-center text-center text-muted">
              <LaIcon name="bookmark" :size="36" class="mb-3 opacity-50" />
              <div class="text-[15px] font-medium text-ink">暂无已保存的生成结果</div>
              <div class="text-[13px] mt-1">在单次运行生成结果后点击「保存」，即可在此处完整回顾</div>
            </div>

            <div v-else class="max-w-[820px] mx-auto space-y-5">
              <div class="flex items-center justify-between gap-3 pb-3 border-b border-line">
                <span class="text-[13px] text-muted tabular-nums">
                  保存于 {{ formatDate(selectedSavedItem.created_at) }}
                </span>
                <NButton
                  size="small"
                  @click="copyOutput(selectedSavedItem.text || JSON.stringify(selectedSavedItem.outputs, null, 2))"
                >
                  <template #icon><LaIcon name="copy" :size="13" /></template>
                  复制全文
                </NButton>
              </div>

              <div v-if="Object.keys(selectedSavedItem.inputs || {}).length" class="p-3.5 rounded-[10px] bg-subtle border border-line">
                <div class="text-[12px] font-medium text-muted mb-1.5">输入参数快照</div>
                <div class="text-[12.5px] font-mono text-ink-2 break-all">
                  {{ JSON.stringify(selectedSavedItem.inputs) }}
                </div>
              </div>

              <div
                v-if="selectedSavedItem.text"
                class="la-markdown"
                v-html="renderMarkdown(selectedSavedItem.text)"
              />
              <pre
                v-else
                class="p-4 rounded-[10px] bg-subtle border border-line text-[12.5px] font-mono overflow-x-auto m-0"
              >{{ JSON.stringify(selectedSavedItem.outputs, null, 2) }}</pre>
            </div>
          </template>

          <!-- 单次运行结果区 -->
          <template v-else>
            <div
              v-if="!running && !streamText && !streamReasoning && !runOutputs && !runError"
              class="h-full flex flex-col items-center justify-center text-center text-muted"
            >
              <div
                class="w-14 h-14 rounded-2xl flex items-center justify-center text-[28px] mb-4 border border-black/5 shadow-xs"
                :style="{ background: meta.icon_bg || '#EEF2FF' }"
              >
                {{ meta.icon || '⚡' }}
              </div>
              <div class="text-[17px] font-semibold text-ink">{{ displayTitle }}</div>
              <div class="text-[13.5px] mt-1.5 max-w-[400px] leading-relaxed">
                {{ displayDesc || '请在左侧填写输入参数并点击「开始运行」，结果将实时流式展示在此处。' }}
              </div>
            </div>

            <div v-else class="max-w-[820px] mx-auto space-y-5">
              <!-- 结果头部栏 -->
              <div class="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-line">
                <div class="flex items-center gap-2.5 text-[13px]">
                  <span class="font-semibold text-ink">生成结果</span>
                  <span v-if="running" class="inline-flex items-center gap-1.5 text-primary text-[12.5px]">
                    <span class="w-2 h-2 rounded-full bg-primary animate-pulse" />
                    流式生成中
                  </span>
                  <span v-else-if="runDuration" class="text-muted text-[12.5px] tabular-nums">
                    {{ formatDuration(runDuration) }}
                    <span v-if="runTokens"> · {{ formatNumber(runTokens) }} tokens</span>
                  </span>
                </div>

                <div class="flex items-center gap-2">
                  <div class="inline-flex p-0.5 rounded-[7px] bg-inset border border-line">
                    <button
                      type="button"
                      class="px-2.5 py-0.5 rounded-[5px] text-[12px]"
                      :class="resultMode === 'markdown' ? 'bg-elevated text-ink font-medium shadow-xs' : 'text-muted'"
                      @click="resultMode = 'markdown'"
                    >
                      排版
                    </button>
                    <button
                      type="button"
                      class="px-2.5 py-0.5 rounded-[5px] text-[12px]"
                      :class="resultMode === 'json' ? 'bg-elevated text-ink font-medium shadow-xs' : 'text-muted'"
                      @click="resultMode = 'json'"
                    >
                      JSON
                    </button>
                  </div>
                  <NButton size="tiny" :disabled="!runOutputs && !streamText" @click="copyOutput()">
                    <template #icon><LaIcon name="copy" :size="12" /></template>
                    复制
                  </NButton>
                  <NButton size="tiny" :disabled="running || (!runOutputs && !streamText)" @click="saveCurrentResult">
                    <template #icon><LaIcon name="bookmark" :size="12" /></template>
                    保存
                  </NButton>
                </div>
              </div>

              <!-- 可折叠节点过程 -->
              <div v-if="showWorkflowSteps && steps.length" class="rounded-[10px] border border-line bg-elevated/80 overflow-hidden">
                <button
                  type="button"
                  class="w-full px-3.5 py-2 flex items-center justify-between text-[12.5px] font-medium text-ink-2 hover:bg-inset/60"
                  @click="stepsExpanded = !stepsExpanded"
                >
                  <span class="flex items-center gap-2">
                    <span v-if="activeRunningStep" class="w-2 h-2 rounded-full bg-primary animate-pulse" />
                    <span>
                      {{ activeRunningStep ? `正在执行：${activeRunningStep.title}` : `工作流执行过程 (${steps.length} 步)` }}
                    </span>
                  </span>
                  <LaIcon :name="stepsExpanded ? 'chevronDown' : 'chevronRight'" :size="14" />
                </button>
                <div v-if="stepsExpanded" class="px-3.5 pb-3 pt-1.5 space-y-1.5 border-t border-line">
                  <div
                    v-for="st in steps"
                    :key="st.node_id"
                    class="flex items-center justify-between text-[12.5px] py-1"
                  >
                    <div class="flex items-center gap-2 min-w-0">
                      <BlockIcon :type="st.node_type" size="xs" />
                      <span class="text-ink truncate">{{ st.title }}</span>
                    </div>
                    <div class="flex items-center gap-2 shrink-0 text-muted tabular-nums">
                      <span v-if="st.duration_ms">{{ formatDuration(st.duration_ms) }}</span>
                      <span
                        :class="
                          st.status === 'succeeded'
                            ? 'text-emerald-500'
                            : st.status === 'failed'
                              ? 'text-red-500'
                              : 'text-primary'
                        "
                      >
                        {{ st.status === 'succeeded' ? '✓' : st.status === 'failed' ? '✕' : '…' }}
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              <!-- 深度思考折叠区 -->
              <div v-if="streamReasoning" class="border-l-2 border-line pl-3.5 py-0.5 space-y-1">
                <button
                  type="button"
                  class="inline-flex items-center gap-1.5 text-[12.5px] text-muted hover:text-ink"
                  @click="reasoningOpen = !reasoningOpen"
                >
                  <LaIcon name="brain" :size="13" />
                  <span>深度思考</span>
                  <LaIcon :name="reasoningOpen ? 'chevronDown' : 'chevronRight'" :size="12" />
                </button>
                <div v-if="reasoningOpen" class="text-[13px] leading-[1.65] text-muted whitespace-pre-wrap break-words">
                  {{ streamReasoning }}
                </div>
              </div>

              <div
                v-if="runError"
                role="alert"
                class="p-3.5 rounded-[10px] bg-red-500/10 border border-red-400/30 text-[13.5px] text-red-500"
              >
                {{ runError }}
              </div>

              <div v-if="resultMode === 'markdown'">
                <div v-if="primaryOutputText" class="text-ink">
                  <div class="la-markdown" v-html="renderMarkdown(primaryOutputText)" />
                  <span v-if="running" class="la-stream-cursor" aria-hidden="true" />
                </div>
                <div v-else-if="running" class="la-typing py-2">
                  <i /><i /><i />
                </div>
              </div>
              <pre
                v-else-if="runOutputs"
                class="p-4 rounded-[10px] bg-subtle border border-line text-[12.5px] font-mono overflow-x-auto m-0"
              >{{ JSON.stringify(runOutputs, null, 2) }}</pre>
            </div>
          </template>
        </main>
      </div>
    </template>
  </div>
</template>
