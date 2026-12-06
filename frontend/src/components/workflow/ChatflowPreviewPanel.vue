<script setup lang="ts">
import { nextTick, reactive, ref, watch } from 'vue'
import { NButton, NInput, useMessage } from 'naive-ui'
import BlockIcon from './BlockIcon.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import { workflowApi } from '@/api/workflows'
import { renderMarkdown } from '@/utils/markdown'

interface TraceStep {
  node_id: string
  node_type: string
  title: string
  status: 'running' | 'succeeded' | 'failed' | 'skipped'
  duration_ms?: number
  outputs?: any
  error?: string
}

interface PreviewMsg {
  id: string
  role: 'user' | 'assistant'
  content: string
  streaming?: boolean
  error?: string
  steps?: TraceStep[]
  stepsOpen?: boolean
  duration_ms?: number
}

const props = defineProps<{
  workflowId: string
  startParams: { name: string; type: string; required: boolean; default: any; description?: string }[]
  welcomeMessage?: string
  openingQuestions?: string[]
  onSaveDraft: () => Promise<void>
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'node-status', payload: { nodeId: string; status: string; durationMs?: number; outputs?: any; error?: string }): void
  (e: 'reset-status'): void
}>()

const message = useMessage()
const showParams = ref(false)
const userInputs = reactive<Record<string, string>>({})
const draft = ref('')
const sending = ref(false)
const conversationId = ref(`conv_${Date.now().toString(36)}`)
const convVars = ref<Record<string, any>>({})
const messages = ref<PreviewMsg[]>([])
const listRef = ref<HTMLDivElement | null>(null)
let streamHandle: { abort: () => void } | null = null

watch(
  () => props.startParams,
  (list) => {
    for (const p of list || []) {
      if (!(p.name in userInputs)) userInputs[p.name] = String(p.default ?? '')
    }
  },
  { immediate: true },
)

function scrollToBottom() {
  nextTick(() => {
    if (listRef.value) listRef.value.scrollTop = listRef.value.scrollHeight
  })
}

function restartChat() {
  streamHandle?.abort()
  sending.value = false
  messages.value = []
  convVars.value = {}
  conversationId.value = `conv_${Date.now().toString(36)}`
  emit('reset-status')
  message.info('已开启新对话')
}

async function sendText(text?: string) {
  const q = (text ?? draft.value).trim()
  if (!q || sending.value) return
  draft.value = ''

  const history = messages.value
    .filter((m) => !m.error && m.content)
    .map((m) => ({ role: m.role, content: m.content }))

  messages.value.push({ id: `u_${Date.now()}`, role: 'user', content: q })
  const assistantMsg = reactive<PreviewMsg>({
    id: `a_${Date.now()}`,
    role: 'assistant',
    content: '',
    streaming: true,
    steps: [],
    stepsOpen: false,
  })
  messages.value.push(assistantMsg)
  scrollToBottom()

  sending.value = true
  emit('reset-status')
  await props.onSaveDraft()

  const inputs: Record<string, any> = { query: q }
  for (const p of props.startParams || []) {
    const raw = userInputs[p.name] ?? ''
    inputs[p.name] = p.type === 'number' ? Number(raw) : p.type === 'boolean' ? raw === 'true' : raw
  }

  streamHandle = workflowApi.runStream(
    props.workflowId,
    inputs,
    {
      onEvent: (ev) => {
        const d = ev.data || {}
        if (ev.event === 'node_started') {
          emit('node-status', { nodeId: d.node_id, status: 'running' })
          assistantMsg.steps?.push({
            node_id: d.node_id,
            node_type: d.node_type || 'llm',
            title: d.title || d.node_id,
            status: 'running',
          })
        } else if (ev.event === 'node_token') {
          assistantMsg.content += d.content || ''
          scrollToBottom()
        } else if (ev.event === 'node_completed') {
          emit('node-status', {
            nodeId: d.node_id,
            status: 'succeeded',
            durationMs: d.duration_ms,
            outputs: d.outputs,
          })
          const step = assistantMsg.steps?.find((s) => s.node_id === d.node_id)
          if (step) {
            step.status = 'succeeded'
            step.duration_ms = d.duration_ms
            step.outputs = d.outputs
          }
          if (d.node_type === 'answer' && d.outputs?.answer && !assistantMsg.content) {
            assistantMsg.content = d.outputs.answer
          }
        } else if (ev.event === 'node_failed') {
          emit('node-status', { nodeId: d.node_id, status: 'failed', error: d.error })
          const step = assistantMsg.steps?.find((s) => s.node_id === d.node_id)
          if (step) {
            step.status = 'failed'
            step.error = d.error
          }
        } else if (ev.event === 'run_completed') {
          assistantMsg.streaming = false
          assistantMsg.duration_ms = d.duration_ms
          if (!assistantMsg.content) {
            assistantMsg.content = d.answer || d.outputs?.answer || JSON.stringify(d.outputs || {})
          }
          if (d.conversation_variables) convVars.value = d.conversation_variables
          scrollToBottom()
        } else if (ev.event === 'run_error' || ev.event === 'run_failed') {
          assistantMsg.streaming = false
          assistantMsg.error = d.message || '执行失败'
        }
      },
      onError: (err) => {
        assistantMsg.streaming = false
        assistantMsg.error = err.message
        sending.value = false
      },
      onClose: () => {
        assistantMsg.streaming = false
        sending.value = false
        streamHandle = null
      },
    },
    {
      query: q,
      history,
      conversation_id: conversationId.value,
      conversation_variables: convVars.value,
    },
  )
}
</script>

<template>
  <div class="w-[420px] max-w-[92vw] h-full flex flex-col bg-elevated border border-line rounded-[16px] shadow-xl overflow-hidden">
    <!-- 顶部栏 -->
    <div class="px-4 h-[52px] flex items-center justify-between border-b border-line shrink-0">
      <div class="flex items-center gap-2">
        <span class="text-[14.5px] font-semibold text-ink">调试与预览</span>
        <span class="text-[10.5px] px-1.5 py-0.5 rounded bg-primary/10 text-primary font-medium">Chatflow</span>
      </div>
      <div class="flex items-center gap-1">
        <button
          type="button"
          class="w-7 h-7 rounded-[6px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
          title="重新开始对话"
          @click="restartChat"
        >
          <LaIcon name="refresh" :size="15" />
        </button>
        <button
          v-if="startParams.length"
          type="button"
          class="w-7 h-7 rounded-[6px] flex items-center justify-center hover:bg-inset"
          :class="showParams ? 'bg-primary/10 text-primary' : 'text-muted hover:text-ink'"
          title="用户输入参数"
          @click="showParams = !showParams"
        >
          <LaIcon name="sliders" :size="15" />
        </button>
        <div class="w-px h-3.5 bg-line mx-1" />
        <button
          type="button"
          class="w-7 h-7 rounded-[6px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
          @click="emit('close')"
        >
          <LaIcon name="close" :size="15" />
        </button>
      </div>
    </div>

    <!-- 可折叠输入字段 -->
    <div v-if="showParams && startParams.length" class="p-3 border-b border-line bg-subtle/60 space-y-2 shrink-0">
      <div class="text-[11.5px] font-semibold text-ink-2">对话起始参数</div>
      <div v-for="p in startParams" :key="p.name">
        <div class="text-[11px] text-muted mb-0.5">{{ p.name }}</div>
        <NInput v-model:value="userInputs[p.name]" size="small" :placeholder="p.description || p.name" />
      </div>
    </div>

    <!-- 对话消息流 -->
    <div ref="listRef" class="flex-1 overflow-y-auto p-4 space-y-4 bg-subtle/30">
      <!-- 开场白 + 推荐问题 -->
      <div v-if="!messages.length" class="space-y-3 pt-4">
        <div class="bg-elevated border border-line rounded-[14px] p-4 shadow-xs">
          <div class="flex items-center gap-2 mb-2">
            <span class="w-7 h-7 rounded-[8px] bg-primary/10 text-primary flex items-center justify-center">
              <LaIcon name="chatSmile" :size="16" />
            </span>
            <span class="text-[13.5px] font-semibold text-ink">对话预览已就绪</span>
          </div>
          <p class="text-[13px] text-ink-2 leading-[1.6] m-0">
            {{ welcomeMessage || '你好！输入消息即可触发当前对话工作流，支持多轮上下文记忆与节点执行过程追踪。' }}
          </p>
        </div>

        <div v-if="openingQuestions?.length" class="space-y-1.5">
          <div class="text-[11.5px] text-muted px-1">试试这样问：</div>
          <button
            v-for="(q, i) in openingQuestions"
            :key="i"
            type="button"
            class="w-full text-left px-3 py-2 rounded-[10px] bg-elevated border border-line hover:border-primary/50 text-[12.5px] text-ink transition-colors duration-150"
            @click="sendText(q)"
          >
            {{ q }}
          </button>
        </div>
      </div>

      <!-- 气泡列表 -->
      <div
        v-for="m in messages"
        :key="m.id"
        class="flex flex-col"
        :class="m.role === 'user' ? 'items-end' : 'items-start'"
      >
        <div
          v-if="m.role === 'user'"
          class="max-w-[85%] px-3.5 py-2.5 rounded-[14px] rounded-tr-[4px] bg-primary text-white text-[13px] leading-[1.55] whitespace-pre-wrap"
        >
          {{ m.content }}
        </div>

        <div v-else class="w-full bg-elevated border border-line rounded-[14px] rounded-tl-[4px] p-3.5 shadow-xs space-y-2.5">
          <!-- Dify 工作流过程折叠条 -->
          <div v-if="m.steps?.length" class="rounded-[10px] border border-line bg-subtle/60 overflow-hidden">
            <button
              type="button"
              class="w-full px-3 py-2 flex items-center justify-between text-[11.5px] font-medium text-ink-2 hover:bg-inset"
              @click="m.stepsOpen = !m.stepsOpen"
            >
              <span class="flex items-center gap-1.5">
                <LaIcon name="flow" :size="13" class="text-primary" />
                <span>工作流过程（{{ m.steps.length }} 个节点）</span>
                <span v-if="m.duration_ms" class="text-muted font-mono">· {{ m.duration_ms }}ms</span>
              </span>
              <LaIcon :name="m.stepsOpen ? 'chevronDown' : 'chevronRight'" :size="13" class="text-muted" />
            </button>
            <div v-if="m.stepsOpen" class="px-2.5 pb-2.5 space-y-1.5 border-t border-line/60 pt-2">
              <div
                v-for="s in m.steps"
                :key="s.node_id"
                class="flex items-center justify-between px-2 py-1.5 rounded-[7px] bg-elevated border border-line/70 text-[11.5px]"
              >
                <div class="flex items-center gap-1.5 min-w-0">
                  <BlockIcon :type="s.node_type" size="xs" />
                  <span class="text-ink truncate">{{ s.title }}</span>
                </div>
                <span class="text-[11px] font-mono text-muted shrink-0">
                  {{ s.status === 'running' ? '执行中...' : s.status === 'failed' ? '失败' : `${s.duration_ms ?? 0}ms` }}
                </span>
              </div>
            </div>
          </div>

          <div v-if="m.error" class="text-[12.5px] p-2.5 rounded-[8px]" style="background: var(--la-error-bg); color: var(--la-error-text)">
            {{ m.error }}
          </div>
          <div
            v-else-if="m.content"
            class="la-markdown text-[13px]"
            :class="{ 'la-caret': m.streaming }"
            v-html="renderMarkdown(m.content)"
          />
          <div v-else-if="m.streaming" class="la-typing py-1"><i /><i /><i /></div>
        </div>
      </div>
    </div>

    <!-- 底部输入框 -->
    <div class="p-3 border-t border-line bg-elevated shrink-0">
      <div class="flex items-end gap-2">
        <NInput
          v-model:value="draft"
          type="textarea"
          :autosize="{ minRows: 1, maxRows: 4 }"
          placeholder="输入问题，按 Enter 发送..."
          @keydown.enter.exact.prevent="sendText()"
        />
        <NButton v-if="sending" type="error" secondary @click="streamHandle?.abort(); sending = false">
          <template #icon><LaIcon name="stop" :size="14" /></template>
        </NButton>
        <NButton v-else type="primary" :disabled="!draft.trim()" @click="sendText()">
          <template #icon><LaIcon name="send" :size="14" /></template>
        </NButton>
      </div>
    </div>
  </div>
</template>
