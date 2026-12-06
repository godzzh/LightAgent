<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { NButton, NInput, useMessage } from 'naive-ui'
import BlockIcon from './BlockIcon.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import { workflowApi } from '@/api/workflows'
import { formatDuration } from '@/utils/format'

interface TraceNode {
  node_id: string
  node_type: string
  title: string
  status: 'running' | 'succeeded' | 'failed' | 'skipped'
  duration_ms?: number
  outputs?: any
  error?: string
  expanded?: boolean
}

const props = defineProps<{
  workflowId: string
  startParams: { name: string; type: string; required: boolean; default: any; description?: string }[]
  onSaveDraft: () => Promise<void>
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'node-status', payload: { nodeId: string; status: string; durationMs?: number; outputs?: any; error?: string }): void
  (e: 'reset-status'): void
}>()

const message = useMessage()
const currentTab = ref<'INPUT' | 'RESULT' | 'DETAIL' | 'TRACING'>('INPUT')
const inputsForm = reactive<Record<string, string>>({})
const running = ref(false)
const streamText = ref('')
const runResult = ref<any>(null)
const runError = ref('')
const runDuration = ref(0)
const traceNodes = ref<TraceNode[]>([])
let streamHandle: { abort: () => void } | null = null

watch(
  () => props.startParams,
  (list) => {
    for (const p of list || []) {
      if (!(p.name in inputsForm)) inputsForm[p.name] = String(p.default ?? '')
    }
  },
  { immediate: true },
)

async function startRun() {
  if (running.value) return
  running.value = true
  currentTab.value = 'RESULT'
  streamText.value = ''
  runResult.value = null
  runError.value = ''
  runDuration.value = 0
  traceNodes.value = []
  emit('reset-status')
  await props.onSaveDraft()

  const inputs: Record<string, any> = {}
  for (const p of props.startParams || []) {
    const raw = inputsForm[p.name] ?? ''
    inputs[p.name] = p.type === 'number' ? Number(raw) : p.type === 'boolean' ? raw === 'true' : raw
  }

  const started = Date.now()
  streamHandle = workflowApi.runStream(props.workflowId, inputs, {
    onEvent: (ev) => {
      const d = ev.data || {}
      if (ev.event === 'node_started') {
        emit('node-status', { nodeId: d.node_id, status: 'running' })
        traceNodes.value.push({
          node_id: d.node_id,
          node_type: d.node_type || 'llm',
          title: d.title || d.node_id,
          status: 'running',
          expanded: false,
        })
      } else if (ev.event === 'node_token') {
        streamText.value += d.content || ''
      } else if (ev.event === 'node_completed') {
        emit('node-status', {
          nodeId: d.node_id,
          status: 'succeeded',
          durationMs: d.duration_ms,
          outputs: d.outputs,
        })
        const t = traceNodes.value.find((x) => x.node_id === d.node_id)
        if (t) {
          t.status = 'succeeded'
          t.duration_ms = d.duration_ms
          t.outputs = d.outputs
        }
      } else if (ev.event === 'node_failed') {
        emit('node-status', { nodeId: d.node_id, status: 'failed', error: d.error })
        const t = traceNodes.value.find((x) => x.node_id === d.node_id)
        if (t) {
          t.status = 'failed'
          t.error = d.error
        }
      } else if (ev.event === 'run_completed') {
        runResult.value = d
        runDuration.value = d.duration_ms || Date.now() - started
      } else if (ev.event === 'run_error' || ev.event === 'run_failed') {
        runError.value = d.message || '执行失败'
        message.error(runError.value)
      }
    },
    onError: (e) => {
      runError.value = e.message
      running.value = false
    },
    onClose: () => {
      running.value = false
      streamHandle = null
    },
  })
}

function copyOutput() {
  const txt = JSON.stringify(runResult.value?.outputs ?? streamText.value, null, 2)
  navigator.clipboard?.writeText(txt)
  message.success('已复制输出结果')
}
</script>

<template>
  <div class="w-[420px] max-w-[92vw] h-full flex flex-col bg-elevated border border-line rounded-[16px] shadow-xl overflow-hidden">
    <!-- 顶部 -->
    <div class="px-4 pt-3.5 pb-1 flex items-center justify-between shrink-0">
      <div class="flex items-center gap-2">
        <span class="text-[15px] font-semibold text-ink">测试运行</span>
        <span
          v-if="running"
          class="text-[11px] px-1.5 py-0.5 rounded-full bg-primary/10 text-primary font-medium"
        >
          执行中...
        </span>
        <span
          v-else-if="runResult"
          class="text-[11px] px-1.5 py-0.5 rounded-full font-medium"
          style="background: var(--la-success-bg); color: var(--la-success-text)"
        >
          成功 · {{ formatDuration(runDuration) }}
        </span>
      </div>
      <button
        type="button"
        class="w-7 h-7 rounded-[6px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
        @click="emit('close')"
      >
        <LaIcon name="close" :size="15" />
      </button>
    </div>

    <!-- Dify 四 Tab：输入 / 结果 / 详情 / 追踪 -->
    <div class="flex items-center gap-5 px-4 border-b border-line shrink-0">
      <button
        v-for="tab in [
          { key: 'INPUT', label: '输入' },
          { key: 'RESULT', label: '结果' },
          { key: 'DETAIL', label: '详情' },
          { key: 'TRACING', label: '追踪' },
        ]"
        :key="tab.key"
        type="button"
        class="py-2.5 text-[12.5px] font-semibold border-b-2 transition-colors duration-150"
        :class="
          currentTab === tab.key
            ? 'border-primary text-ink'
            : 'border-transparent text-muted hover:text-ink'
        "
        @click="currentTab = tab.key as any"
      >
        {{ tab.label }}
      </button>
    </div>

    <!-- 内容区 -->
    <div class="flex-1 overflow-y-auto p-4">
      <!-- INPUT -->
      <div v-if="currentTab === 'INPUT'" class="space-y-3.5">
        <div v-if="!startParams.length" class="text-[12.5px] text-muted bg-subtle rounded-[10px] p-3.5">
          当前开始节点未定义输入参数，可直接点击下方开始运行。
        </div>
        <div v-for="p in startParams" :key="p.name">
          <div class="text-[12.5px] font-medium text-ink-2 mb-1">
            {{ p.name }}
            <span class="text-[11px] text-muted font-normal">({{ p.type }}{{ p.required ? '，必填' : '' }})</span>
          </div>
          <NInput
            v-model:value="inputsForm[p.name]"
            type="textarea"
            :autosize="{ minRows: 2, maxRows: 5 }"
            :placeholder="p.description || String(p.default ?? '请输入测试值')"
          />
        </div>
        <div class="pt-2">
          <NButton type="primary" block :loading="running" @click="startRun">
            <template #icon><LaIcon name="play" :size="14" /></template>
            开始运行
          </NButton>
        </div>
      </div>

      <!-- RESULT -->
      <div v-else-if="currentTab === 'RESULT'" class="space-y-3">
        <div v-if="runError" class="p-3 rounded-[10px] text-[12.5px]" style="background: var(--la-error-bg); color: var(--la-error-text)">
          {{ runError }}
        </div>
        <div v-else-if="runResult || streamText" class="space-y-2">
          <div class="flex items-center justify-between">
            <span class="text-[12px] font-semibold text-muted">输出结果</span>
            <NButton size="tiny" quaternary @click="copyOutput">
              <template #icon><LaIcon name="copy" :size="12" /></template>
              复制
            </NButton>
          </div>
          <pre class="p-3.5 rounded-[10px] bg-subtle border border-line font-mono text-[12px] text-ink whitespace-pre-wrap break-all m-0">{{
            runResult ? JSON.stringify(runResult.outputs, null, 2) : streamText
          }}</pre>
        </div>
        <div v-else class="py-12 text-center text-[12.5px] text-muted">
          {{ running ? '工作流执行中，请稍候...' : '尚未运行，请在「输入」页签发起测试运行。' }}
        </div>
      </div>

      <!-- DETAIL -->
      <div v-else-if="currentTab === 'DETAIL'" class="space-y-3 text-[12.5px]">
        <div v-if="!runResult" class="py-12 text-center text-muted">暂无运行详情</div>
        <template v-else>
          <div class="grid grid-cols-2 gap-2.5">
            <div class="p-3 rounded-[10px] bg-subtle border border-line">
              <div class="text-[11px] text-muted">总耗时</div>
              <div class="text-[14px] font-semibold text-ink mt-0.5 tabular-nums">{{ formatDuration(runDuration) }}</div>
            </div>
            <div class="p-3 rounded-[10px] bg-subtle border border-line">
              <div class="text-[11px] text-muted">总 Token</div>
              <div class="text-[14px] font-semibold text-ink mt-0.5 tabular-nums">{{ runResult.usage?.total_tokens || 0 }}</div>
            </div>
          </div>
          <div>
            <div class="text-[11.5px] font-semibold text-muted mb-1">JSON 输出详情</div>
            <pre class="p-3 rounded-[10px] bg-subtle border border-line font-mono text-[11.5px] text-ink overflow-x-auto m-0">{{ JSON.stringify(runResult.outputs, null, 2) }}</pre>
          </div>
        </template>
      </div>

      <!-- TRACING -->
      <div v-else class="space-y-2">
        <div v-if="!traceNodes.length" class="py-12 text-center text-[12.5px] text-muted">暂无节点执行追踪</div>
        <div
          v-for="t in traceNodes"
          :key="t.node_id"
          class="border border-line rounded-[10px] bg-subtle/40 overflow-hidden"
        >
          <button
            type="button"
            class="w-full px-3 py-2.5 flex items-center justify-between text-left hover:bg-inset"
            @click="t.expanded = !t.expanded"
          >
            <div class="flex items-center gap-2 min-w-0">
              <BlockIcon :type="t.node_type" size="sm" />
              <span class="text-[12.5px] font-medium text-ink truncate">{{ t.title }}</span>
            </div>
            <div class="flex items-center gap-2 shrink-0">
              <span class="text-[11px] font-mono text-muted">{{ t.duration_ms ?? 0 }}ms</span>
              <span
                class="w-2 h-2 rounded-full"
                :style="{
                  background:
                    t.status === 'succeeded' ? '#16B364' : t.status === 'failed' ? '#F04438' : '#2970FF',
                }"
              />
            </div>
          </button>
          <div v-if="t.expanded" class="px-3 pb-3 pt-1 border-t border-line/60">
            <pre v-if="t.error" class="text-[11px] font-mono whitespace-pre-wrap m-0" style="color: var(--la-error-text)">{{ t.error }}</pre>
            <pre v-else class="text-[11px] font-mono text-ink-2 whitespace-pre-wrap break-all m-0 max-h-48 overflow-y-auto">{{ JSON.stringify(t.outputs || {}, null, 2) }}</pre>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
