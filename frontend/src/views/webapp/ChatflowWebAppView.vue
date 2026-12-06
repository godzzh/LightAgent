<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NButton, NInput, NInputNumber, NSpin, NSwitch, useDialog, useMessage } from 'naive-ui'
import BlockIcon from '@/components/workflow/BlockIcon.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import { getOrCreateWebAppUserId, webappApi } from '@/api/webapp'
import type { WebAppConversation, WebAppMeta } from '@/types'
import { useThemeStore } from '@/stores/theme'
import { formatDuration, formatNumber } from '@/utils/format'
import { handleMarkdownCopyClick, renderMarkdown } from '@/utils/markdown'

interface StepTrace {
  node_id: string
  node_type: string
  title: string
  status: 'running' | 'succeeded' | 'failed'
  duration_ms?: number
  error?: string
}

interface ChatMsg {
  id: string
  role: 'user' | 'assistant'
  content: string
  reasoning?: string
  reasoningOpen?: boolean
  streaming?: boolean
  interrupted?: boolean
  error?: string
  steps?: StepTrace[]
  stepsOpen?: boolean
  duration_ms?: number
  usage?: { total_tokens?: number }
  created_at?: string
}

const route = useRoute()
const router = useRouter()
const message = useMessage()
const dialog = useDialog()
const themeStore = useThemeStore()

const siteToken = computed(() => route.params.token as string)
const endUserId = computed(() => getOrCreateWebAppUserId(siteToken.value))

const loading = ref(true)
const loadError = ref('')
const meta = ref<WebAppMeta | null>(null)
const sidebarCollapsed = ref(false)
const mobileDrawer = ref(false)

const conversations = ref<WebAppConversation[]>([])
const activeConvId = ref<string>('')
const convVariables = ref<Record<string, any>>({})
const messages = ref<ChatMsg[]>([])
const msgLoading = ref(false)

const showInputsPanel = ref(false)
const userInputs = reactive<Record<string, any>>({})
const draft = ref('')
const composing = ref(false)
const sending = ref(false)
const copiedMsgId = ref('')

const listRef = ref<HTMLDivElement | null>(null)
const inputElRef = ref<HTMLTextAreaElement | null>(null)
const isNearBottom = ref(true)
const showScrollBottomBtn = ref(false)
let streamHandle: { abort: () => void } | null = null
let scrollRaf = 0

const displayTitle = computed(() => meta.value?.site_config?.title || meta.value?.name || '对话应用')
const displayDesc = computed(() => meta.value?.site_config?.description || meta.value?.description || '')
const showWorkflowSteps = computed(() => meta.value?.site_config?.show_workflow_steps !== false)
const extraParams = computed(() => (meta.value?.start_params || []).filter((p) => p.name !== 'query'))
const welcomeMessage = computed(
  () => meta.value?.features?.welcome_message || `你好！我是 ${displayTitle.value}，有什么可以帮您的？`,
)
const openingQuestions = computed(() => (meta.value?.features?.opening_questions || []).filter(Boolean))
const activeConversation = computed(() => conversations.value.find((c) => c.id === activeConvId.value) || null)

const groupedConversations = computed(() => {
  const now = new Date()
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  const startOfYesterday = startOfToday - 86400000
  const startOf7Days = startOfToday - 6 * 86400000

  const groups: { label: string; items: WebAppConversation[] }[] = [
    { label: '今天', items: [] },
    { label: '昨天', items: [] },
    { label: '近 7 天', items: [] },
    { label: '更早', items: [] },
  ]

  for (const conv of conversations.value) {
    const raw = conv.updated_at || conv.created_at || ''
    const ts = raw ? new Date(raw.endsWith('Z') ? raw : `${raw}Z`).getTime() : 0
    if (ts >= startOfToday) groups[0].items.push(conv)
    else if (ts >= startOfYesterday) groups[1].items.push(conv)
    else if (ts >= startOf7Days) groups[2].items.push(conv)
    else groups[3].items.push(conv)
  }

  return groups.filter((g) => g.items.length > 0)
})

function onListScroll() {
  const el = listRef.value
  if (!el) return
  const dist = el.scrollHeight - el.scrollTop - el.clientHeight
  isNearBottom.value = dist <= 90
  showScrollBottomBtn.value = dist > 160 && messages.value.length > 0
}

function scrollToBottom(force = false, smooth = false) {
  if (!force && !isNearBottom.value) return
  if (scrollRaf) cancelAnimationFrame(scrollRaf)
  scrollRaf = requestAnimationFrame(() => {
    nextTick(() => {
      const el = listRef.value
      if (!el) return
      if (smooth) {
        el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
      } else {
        el.scrollTop = el.scrollHeight
      }
      isNearBottom.value = true
      showScrollBottomBtn.value = false
    })
  })
}

function adjustTextareaHeight() {
  const el = inputElRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 160)}px`
}

watch(draft, () => {
  nextTick(adjustTextareaHeight)
})

function initInputs() {
  for (const p of extraParams.value) {
    if (p.type === 'number') userInputs[p.name] = p.default ?? 0
    else if (p.type === 'boolean') userInputs[p.name] = Boolean(p.default)
    else userInputs[p.name] = p.default ?? ''
  }
}

async function loadConversations() {
  conversations.value = await webappApi.conversations(siteToken.value, endUserId.value)
}

async function selectConversation(convId: string) {
  streamHandle?.abort()
  sending.value = false
  activeConvId.value = convId
  mobileDrawer.value = false
  msgLoading.value = true
  try {
    const res = await webappApi.messages(siteToken.value, convId, endUserId.value)
    convVariables.value = res.conversation.conversation_variables || {}
    messages.value = res.messages.map((m) =>
      reactive<ChatMsg>({
        id: m.id,
        role: m.role,
        content: m.content,
        reasoning: m.meta?.reasoning || '',
        reasoningOpen: false,
        steps: m.meta?.steps || [],
        stepsOpen: false,
        duration_ms: m.meta?.duration_ms,
        usage: m.meta?.usage,
        error: m.meta?.error,
        interrupted: m.meta?.interrupted,
        created_at: m.created_at,
      }),
    )
    scrollToBottom(true)
  } finally {
    msgLoading.value = false
  }
}

function startNewChat() {
  streamHandle?.abort()
  sending.value = false
  activeConvId.value = ''
  convVariables.value = {}
  messages.value = []
  mobileDrawer.value = false
  showScrollBottomBtn.value = false
  nextTick(() => inputElRef.value?.focus())
}

const renameModalOpen = ref(false)
const renameTargetId = ref('')
const renameTitle = ref('')

function openRename(conv: WebAppConversation) {
  renameTargetId.value = conv.id
  renameTitle.value = conv.title
  renameModalOpen.value = true
}

async function confirmRename() {
  if (!renameTitle.value.trim()) return
  await webappApi.renameConversation(
    siteToken.value,
    renameTargetId.value,
    renameTitle.value.trim(),
    endUserId.value,
  )
  const target = conversations.value.find((c) => c.id === renameTargetId.value)
  if (target) target.title = renameTitle.value.trim()
  renameModalOpen.value = false
  message.success('已重命名')
}

function removeConversation(conv: WebAppConversation) {
  dialog.warning({
    title: '删除对话',
    content: `确定删除「${conv.title}」吗？删除后不可恢复。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      await webappApi.deleteConversation(siteToken.value, conv.id, endUserId.value)
      conversations.value = conversations.value.filter((c) => c.id !== conv.id)
      if (activeConvId.value === conv.id) startNewChat()
      message.success('已删除')
    },
  })
}

function startAssistantStream(
  q: string,
  history: { role: string; content: string }[],
) {
  const assistantMsg = reactive<ChatMsg>({
    id: `a_${Date.now()}`,
    role: 'assistant',
    content: '',
    reasoning: '',
    reasoningOpen: true,
    streaming: true,
    steps: [],
    stepsOpen: false,
  })
  messages.value.push(assistantMsg)
  scrollToBottom(true)

  sending.value = true
  const inputs: Record<string, any> = { query: q }
  for (const p of extraParams.value) {
    inputs[p.name] = userInputs[p.name]
  }

  let activeTokenNodeId = ''

  streamHandle = webappApi.runStream(
    siteToken.value,
    {
      inputs,
      query: q,
      history,
      conversation_id: activeConvId.value || undefined,
      conversation_variables: convVariables.value,
      end_user_id: endUserId.value,
    },
    {
      onEvent: (ev) => {
        const d = ev.data || {}
        if (ev.event === 'run_started') {
          if (d.conversation_id && d.conversation_id !== activeConvId.value) {
            activeConvId.value = d.conversation_id
          }
        } else if (ev.event === 'node_started') {
          const exists = assistantMsg.steps?.some((s) => s.node_id === d.node_id)
          if (!exists) {
            assistantMsg.steps?.push({
              node_id: d.node_id,
              node_type: d.node_type || 'llm',
              title: d.title || d.node_id,
              status: 'running',
            })
          }
        } else if (ev.event === 'node_reasoning') {
          assistantMsg.reasoning = `${assistantMsg.reasoning || ''}${d.content || ''}`
          scrollToBottom()
        } else if (ev.event === 'node_token') {
          const nodeId = String(d.node_id || '')
          if (
            d.node_type === 'llm' &&
            activeTokenNodeId &&
            nodeId &&
            activeTokenNodeId !== nodeId &&
            assistantMsg.content
          ) {
            assistantMsg.content += '\n\n'
          }
          if (nodeId) activeTokenNodeId = nodeId
          assistantMsg.content += d.content || ''
          scrollToBottom()
        } else if (ev.event === 'node_completed') {
          const st = assistantMsg.steps?.find((s) => s.node_id === d.node_id)
          if (st) {
            st.status = 'succeeded'
            st.duration_ms = d.duration_ms
          }
          if (
            d.node_type === 'answer' &&
            typeof d.outputs?.answer === 'string' &&
            d.outputs.answer.trim() &&
            d.outputs.answer !== assistantMsg.content
          ) {
            assistantMsg.content = d.outputs.answer
            scrollToBottom()
          }
        } else if (ev.event === 'node_failed') {
          const st = assistantMsg.steps?.find((s) => s.node_id === d.node_id)
          if (st) {
            st.status = 'failed'
            st.error = d.error
          }
        } else if (ev.event === 'run_completed') {
          assistantMsg.streaming = false
          assistantMsg.duration_ms = d.duration_ms
          assistantMsg.usage = d.usage
          if (d.conversation_id) activeConvId.value = d.conversation_id
          if (!assistantMsg.content) {
            assistantMsg.content = d.answer || d.outputs?.answer || JSON.stringify(d.outputs || {})
          }
          if (d.conversation_variables) convVariables.value = d.conversation_variables
          scrollToBottom()
          loadConversations()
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
  )
}

function sendText(preset?: string) {
  const q = (preset ?? draft.value).trim()
  if (!q || sending.value) return
  draft.value = ''
  nextTick(adjustTextareaHeight)

  const history = messages.value
    .filter((m) => !m.error && m.content)
    .map((m) => ({ role: m.role, content: m.content }))

  messages.value.push({ id: `u_${Date.now()}`, role: 'user', content: q })
  startAssistantStream(q, history)
}

function regenerateMessage(msgIndex: number) {
  if (sending.value) return
  let userIdx = -1
  for (let i = msgIndex - 1; i >= 0; i--) {
    if (messages.value[i].role === 'user') {
      userIdx = i
      break
    }
  }
  if (userIdx === -1) return
  const q = messages.value[userIdx].content
  const history = messages.value
    .slice(0, userIdx)
    .filter((m) => !m.error && m.content)
    .map((m) => ({ role: m.role, content: m.content }))

  messages.value.splice(msgIndex, 1)
  startAssistantStream(q, history)
}

function stopSending() {
  streamHandle?.abort()
  const last = messages.value[messages.value.length - 1]
  if (last && last.role === 'assistant' && last.streaming) {
    last.streaming = false
    last.interrupted = true
  }
  sending.value = false
}

function onInputKeydown(e: KeyboardEvent) {
  if (e.isComposing || composing.value) return
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    sendText()
  }
}

async function copyMessage(msg: ChatMsg) {
  if (!msg.content) return
  await navigator.clipboard.writeText(msg.content)
  copiedMsgId.value = msg.id
  message.success('已复制回复内容')
  window.setTimeout(() => {
    if (copiedMsgId.value === msg.id) copiedMsgId.value = ''
  }, 1500)
}

function onMarkdownClick(e: MouseEvent) {
  handleMarkdownCopyClick(e, () => message.success('已复制代码'))
}

function activeRunningStep(msg: ChatMsg): StepTrace | undefined {
  return msg.steps?.find((s) => s.status === 'running')
}

async function initMeta() {
  loading.value = true
  loadError.value = ''
  try {
    const data = await webappApi.meta(siteToken.value)
    if (data.mode !== 'chatflow') {
      router.replace(`/app/workflow/${siteToken.value}`)
      return
    }
    meta.value = data
    document.title = `${data.site_config?.title || data.name} · Web 应用`
    initInputs()
    await loadConversations()
  } catch (e: any) {
    loadError.value = e?.message || 'Web 应用无法访问'
  } finally {
    loading.value = false
  }
}

watch(siteToken, initMeta)
onMounted(initMeta)
onBeforeUnmount(() => {
  streamHandle?.abort()
  if (scrollRaf) cancelAnimationFrame(scrollRaf)
})
</script>

<template>
  <div class="h-screen w-screen overflow-hidden flex bg-canvas text-ink">
    <!-- 加载态 -->
    <div v-if="loading" class="flex-1 flex flex-col items-center justify-center gap-3">
      <NSpin size="large" />
      <span class="text-[13px] text-muted">正在加载应用…</span>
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
      <!-- 左侧历史会话栏 -->
      <aside
        class="shrink-0 h-full border-r border-line bg-elevated flex flex-col z-30 transition-[width,transform] duration-200 ease-ios"
        :class="[
          sidebarCollapsed ? 'md:w-0 md:overflow-hidden md:border-r-0' : 'md:w-[268px]',
          mobileDrawer ? 'fixed inset-y-0 left-0 w-[272px] shadow-float' : 'hidden md:flex',
        ]"
      >
        <!-- 应用品牌头 -->
        <div class="h-[56px] shrink-0 px-3.5 border-b border-line flex items-center justify-between gap-2">
          <div class="flex items-center gap-2.5 min-w-0">
            <span
              class="w-8 h-8 rounded-[9px] shrink-0 flex items-center justify-center text-[17px] border border-black/5 shadow-[inset_0_1px_0_rgba(255,255,255,0.4)]"
              :style="{ background: meta.icon_bg || '#E0F2FE' }"
            >
              {{ meta.icon || '💬' }}
            </span>
            <span class="text-[14px] font-semibold text-ink truncate">{{ displayTitle }}</span>
          </div>
          <button
            type="button"
            class="hidden md:flex w-7 h-7 rounded-[7px] items-center justify-center text-muted hover:text-ink hover:bg-inset shrink-0"
            title="收起侧栏"
            @click="sidebarCollapsed = true"
          >
            <LaIcon name="sidebar" :size="15" />
          </button>
        </div>

        <!-- 新建对话按钮 -->
        <div class="p-3">
          <button
            type="button"
            class="w-full h-9 px-3 rounded-[9px] border border-line bg-subtle hover:bg-inset hover:border-primary/40 text-ink text-[13px] font-medium flex items-center justify-center gap-2"
            @click="startNewChat"
          >
            <LaIcon name="plus" :size="15" class="text-primary" />
            <span>开启新对话</span>
          </button>
        </div>

        <!-- 分组会话列表 -->
        <div class="flex-1 min-h-0 overflow-y-auto px-2.5 pb-3 space-y-4">
          <div v-if="!conversations.length" class="py-10 px-3 text-center text-[12.5px] text-muted">
            暂无历史对话
          </div>
          <div v-for="grp in groupedConversations" :key="grp.label" class="space-y-1">
            <div class="px-2.5 py-1 text-[11.5px] font-medium text-muted">{{ grp.label }}</div>
            <div
              v-for="conv in grp.items"
              :key="conv.id"
              class="group relative flex items-center gap-2 px-2.5 h-9 rounded-[8px] cursor-pointer transition-colors"
              :class="
                activeConvId === conv.id
                  ? 'bg-primary/10 text-primary font-medium'
                  : 'text-ink-2 hover:bg-inset'
              "
              @click="selectConversation(conv.id)"
            >
              <LaIcon name="chat" :size="14" class="shrink-0 opacity-75" />
              <span class="flex-1 truncate text-[13px]">{{ conv.title }}</span>
              <div
                class="flex md:hidden md:group-hover:flex items-center gap-0.5 shrink-0"
                @click.stop
              >
                <button
                  type="button"
                  class="w-6 h-6 rounded flex items-center justify-center text-muted hover:text-ink hover:bg-elevated"
                  title="重命名"
                  @click="openRename(conv)"
                >
                  <LaIcon name="edit" :size="12" />
                </button>
                <button
                  type="button"
                  class="w-6 h-6 rounded flex items-center justify-center text-muted hover:text-red-500 hover:bg-elevated"
                  title="删除"
                  @click="removeConversation(conv)"
                >
                  <LaIcon name="trash" :size="12" />
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- 侧栏底栏 -->
        <div class="px-3.5 py-2.5 border-t border-line flex items-center justify-between gap-2">
          <span class="text-[11.5px] text-muted truncate">
            {{ meta.site_config?.copyright || 'Powered by LightAgent' }}
          </span>
          <button
            type="button"
            class="w-7 h-7 rounded-[7px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset shrink-0"
            :title="themeStore.isDark ? '切换浅色模式' : '切换深色模式'"
            @click="themeStore.toggle()"
          >
            <LaIcon :name="themeStore.isDark ? 'sun' : 'moon'" :size="15" />
          </button>
        </div>
      </aside>

      <!-- 移动端遮罩 -->
      <div
        v-if="mobileDrawer"
        class="fixed inset-0 bg-black/45 backdrop-blur-[2px] z-20 md:hidden"
        @click="mobileDrawer = false"
      />

      <!-- 右侧对话主区 -->
      <main class="flex-1 min-w-0 h-full flex flex-col overflow-hidden bg-surface">
        <!-- 顶部毛玻璃导航栏 -->
        <header class="h-[56px] shrink-0 px-4 border-b border-line bg-elevated/85 backdrop-blur-md flex items-center justify-between gap-3">
          <div class="flex items-center gap-2 min-w-0">
            <button
              type="button"
              class="md:hidden w-8 h-8 rounded-[7px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
              aria-label="打开会话列表"
              @click="mobileDrawer = true"
            >
              <LaIcon name="menu" :size="17" />
            </button>
            <button
              v-if="sidebarCollapsed"
              type="button"
              class="hidden md:flex w-8 h-8 rounded-[7px] items-center justify-center text-muted hover:text-ink hover:bg-inset"
              title="展开侧栏"
              @click="sidebarCollapsed = false"
            >
              <LaIcon name="sidebar" :size="16" />
            </button>
            <button
              v-if="sidebarCollapsed"
              type="button"
              class="hidden md:flex w-8 h-8 rounded-[7px] items-center justify-center text-muted hover:text-ink hover:bg-inset"
              title="开启新对话"
              @click="startNewChat"
            >
              <LaIcon name="plus" :size="16" />
            </button>
            <span class="text-[14px] font-semibold text-ink truncate">
              {{ activeConversation?.title || displayTitle }}
            </span>
          </div>
          <div class="flex items-center gap-2">
            <NButton v-if="extraParams.length" size="small" @click="showInputsPanel = !showInputsPanel">
              <template #icon><LaIcon name="sliders" :size="14" /></template>
              对话参数
            </NButton>
          </div>
        </header>

        <!-- 可折叠自定义参数面板 -->
        <div v-if="showInputsPanel && extraParams.length" class="px-4 sm:px-6 py-3.5 border-b border-line bg-subtle/80">
          <div class="max-w-[800px] mx-auto grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div v-for="p in extraParams" :key="p.name">
              <label class="block text-[12px] font-medium text-muted mb-1">{{ p.description || p.name }}</label>
              <NInputNumber v-if="p.type === 'number'" v-model:value="userInputs[p.name]" size="small" class="w-full" />
              <NSwitch v-else-if="p.type === 'boolean'" v-model:value="userInputs[p.name]" :round="false" />
              <NInput v-else v-model:value="userInputs[p.name]" size="small" :placeholder="`输入 ${p.name}`" />
            </div>
          </div>
        </div>

        <!-- 消息滚动区 -->
        <div
          ref="listRef"
          class="relative flex-1 min-h-0 overflow-y-auto px-4 sm:px-6 py-6"
          @scroll="onListScroll"
          @click="onMarkdownClick"
        >
          <div v-if="msgLoading" class="h-full flex items-center justify-center"><NSpin /></div>

          <!-- 空白欢迎屏 -->
          <div
            v-else-if="!messages.length"
            class="max-w-[660px] mx-auto min-h-full flex flex-col items-center justify-center text-center py-8"
          >
            <span
              class="w-16 h-16 rounded-2xl flex items-center justify-center text-[32px] mb-5 border border-black/5 shadow-card"
              :style="{ background: meta.icon_bg || '#E0F2FE' }"
            >
              {{ meta.icon || '💬' }}
            </span>
            <h1 class="text-[26px] font-semibold tracking-[-0.025em] text-ink m-0">{{ displayTitle }}</h1>
            <p v-if="displayDesc" class="text-[14px] text-muted mt-2 mb-0 max-w-[480px] leading-relaxed">
              {{ displayDesc }}
            </p>
            <p class="text-[14.5px] text-ink-2 mt-4 mb-0 max-w-[540px] leading-[1.7]">
              {{ welcomeMessage }}
            </p>

            <div
              v-if="openingQuestions.length"
              class="w-full grid grid-cols-1 sm:grid-cols-2 gap-2.5 mt-7 max-w-[620px]"
            >
              <button
                v-for="(q, idx) in openingQuestions"
                :key="idx"
                type="button"
                class="group px-4 py-3 rounded-[12px] border border-line bg-elevated hover:border-primary/50 hover:bg-subtle/60 text-[13.5px] text-ink-2 hover:text-ink transition-colors text-left flex items-center justify-between gap-2"
                @click="sendText(q)"
              >
                <span class="line-clamp-2 leading-[1.5]">{{ q }}</span>
                <LaIcon
                  name="arrowUpRight"
                  :size="14"
                  class="shrink-0 text-muted group-hover:text-primary transition-colors"
                />
              </button>
            </div>
          </div>

          <!-- 对话消息流 -->
          <div v-else class="max-w-[800px] mx-auto space-y-6 pb-4">
            <div
              v-for="(msg, idx) in messages"
              :key="msg.id"
              class="flex gap-3.5 la-enter"
              :class="msg.role === 'user' ? 'justify-end' : 'justify-start'"
            >
              <!-- AI 头像 -->
              <div
                v-if="msg.role === 'assistant'"
                class="w-8 h-8 rounded-[9px] shrink-0 flex items-center justify-center text-[16px] border border-black/5 mt-0.5 shadow-xs"
                :style="{ background: meta.icon_bg || '#E0F2FE' }"
              >
                {{ meta.icon || '💬' }}
              </div>

              <!-- 用户消息 -->
              <div v-if="msg.role === 'user'" class="max-w-[78%] flex flex-col items-end">
                <div class="rounded-2xl rounded-br-[4px] bg-primary text-white px-4 py-2.5 text-[14.5px] leading-[1.65] shadow-xs whitespace-pre-wrap break-words">
                  {{ msg.content }}
                </div>
              </div>

              <!-- AI 回复（开放阅读流） -->
              <div v-else class="flex-1 min-w-0 space-y-2.5">
                <!-- 节点执行轨迹 -->
                <div
                  v-if="showWorkflowSteps && msg.steps && msg.steps.length"
                  class="rounded-[10px] border border-line bg-elevated/80 overflow-hidden"
                >
                  <button
                    type="button"
                    class="w-full px-3 py-1.5 flex items-center justify-between text-[12px] text-muted hover:text-ink"
                    @click="msg.stepsOpen = !msg.stepsOpen"
                  >
                    <span class="flex items-center gap-2 min-w-0">
                      <span
                        v-if="activeRunningStep(msg)"
                        class="w-2 h-2 rounded-full bg-primary animate-pulse shrink-0"
                      />
                      <span class="truncate">
                        <template v-if="activeRunningStep(msg)">
                          正在执行：{{ activeRunningStep(msg)?.title }}
                        </template>
                        <template v-else>
                          已执行 {{ msg.steps.length }} 个步骤
                        </template>
                      </span>
                    </span>
                    <LaIcon :name="msg.stepsOpen ? 'chevronDown' : 'chevronRight'" :size="13" class="shrink-0" />
                  </button>
                  <div v-if="msg.stepsOpen" class="px-3 pb-2.5 pt-1.5 border-t border-line space-y-1.5">
                    <div
                      v-for="st in msg.steps"
                      :key="st.node_id"
                      class="flex items-center justify-between text-[12px]"
                    >
                      <div class="flex items-center gap-2 min-w-0">
                        <BlockIcon :type="st.node_type" size="xs" />
                        <span class="text-ink truncate">{{ st.title }}</span>
                      </div>
                      <span class="text-muted tabular-nums shrink-0 flex items-center gap-1.5">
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
                      </span>
                    </div>
                  </div>
                </div>

                <!-- 深度思考过程 -->
                <div v-if="msg.reasoning" class="border-l-2 border-line pl-3 py-0.5 space-y-1">
                  <button
                    type="button"
                    class="inline-flex items-center gap-1.5 text-[12px] text-muted hover:text-ink"
                    @click="msg.reasoningOpen = !msg.reasoningOpen"
                  >
                    <LaIcon name="brain" :size="13" />
                    <span>深度思考</span>
                    <LaIcon :name="msg.reasoningOpen ? 'chevronDown' : 'chevronRight'" :size="12" />
                  </button>
                  <div
                    v-if="msg.reasoningOpen"
                    class="text-[13px] leading-[1.65] text-muted whitespace-pre-wrap break-words"
                  >
                    {{ msg.reasoning }}
                  </div>
                </div>

                <!-- 正文内容 -->
                <div v-if="msg.error" role="alert" class="p-3 rounded-[10px] bg-red-500/10 border border-red-400/30 text-[13.5px] text-red-500">
                  {{ msg.error }}
                </div>
                <template v-else>
                  <div v-if="msg.content" class="text-ink">
                    <div class="la-markdown" v-html="renderMarkdown(msg.content)" />
                    <span v-if="msg.streaming" class="la-stream-cursor" aria-hidden="true" />
                  </div>
                  <div v-else-if="msg.streaming" class="la-typing py-2">
                    <i /><i /><i />
                  </div>
                </template>

                <!-- 底部操作栏 -->
                <div
                  v-if="!msg.streaming && (msg.content || msg.error)"
                  class="flex flex-wrap items-center gap-3 pt-0.5 text-[12px] text-muted"
                >
                  <button
                    v-if="msg.content"
                    type="button"
                    class="hover:text-ink inline-flex items-center gap-1"
                    @click="copyMessage(msg)"
                  >
                    <LaIcon :name="copiedMsgId === msg.id ? 'check' : 'copy'" :size="12" />
                    <span>{{ copiedMsgId === msg.id ? '已复制' : '复制' }}</span>
                  </button>
                  <button
                    type="button"
                    class="hover:text-ink inline-flex items-center gap-1"
                    :disabled="sending"
                    @click="regenerateMessage(idx)"
                  >
                    <LaIcon name="refresh" :size="12" />
                    <span>重新生成</span>
                  </button>
                  <span v-if="msg.interrupted" class="text-amber-500">· 已停止生成</span>
                  <span v-if="msg.duration_ms" class="tabular-nums">· {{ formatDuration(msg.duration_ms) }}</span>
                  <span v-if="msg.usage?.total_tokens" class="tabular-nums">
                    · {{ formatNumber(msg.usage.total_tokens) }} tokens
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 底部输入坞 -->
        <div class="relative shrink-0 px-4 sm:px-6 pb-4 pt-2 bg-surface">
          <!-- 回到底部悬浮按钮 -->
          <button
            v-if="showScrollBottomBtn"
            type="button"
            class="absolute -top-11 left-1/2 -translate-x-1/2 w-8 h-8 rounded-full bg-elevated border border-line shadow-float flex items-center justify-center text-ink-2 hover:text-primary"
            title="回到底部"
            @click="scrollToBottom(true, true)"
          >
            <LaIcon name="chevronDown" :size="16" />
          </button>

          <div class="max-w-[800px] mx-auto">
            <div class="la-composer rounded-2xl border border-line bg-elevated shadow-card">
              <textarea
                ref="inputElRef"
                v-model="draft"
                rows="1"
                placeholder="输入消息，按 Enter 发送，Shift + Enter 换行"
                class="la-composer-input block w-full resize-none bg-transparent border-0 outline-none px-4 pt-3.5 pb-1.5 text-[14.5px] leading-[1.6] text-ink placeholder:text-muted max-h-[160px]"
                @keydown="onInputKeydown"
                @compositionstart="composing = true"
                @compositionend="composing = false"
              />
              <div class="px-3 pb-2.5 pt-1 flex items-center justify-between gap-2">
                <div class="text-[11.5px] text-muted pl-1 hidden sm:block">
                  Enter 发送 · Shift + Enter 换行
                </div>
                <div class="flex items-center gap-2 ml-auto">
                  <NButton
                    v-if="!sending"
                    type="primary"
                    size="small"
                    :disabled="!draft.trim()"
                    @click="sendText()"
                  >
                    <template #icon><LaIcon name="send" :size="14" /></template>
                    发送
                  </NButton>
                  <NButton v-else type="error" size="small" @click="stopSending">
                    <template #icon><LaIcon name="stop" :size="14" /></template>
                    停止生成
                  </NButton>
                </div>
              </div>
            </div>
          </div>
        </div>
      </main>

      <!-- 重命名弹窗 -->
      <div
        v-if="renameModalOpen"
        class="fixed inset-0 z-50 bg-black/45 backdrop-blur-[2px] flex items-center justify-center p-4"
        @click.self="renameModalOpen = false"
      >
        <div class="la-card w-full max-w-[380px] p-5 space-y-4">
          <div class="text-[15px] font-semibold text-ink">重命名对话</div>
          <NInput v-model:value="renameTitle" placeholder="请输入新的对话标题" @keyup.enter="confirmRename" />
          <div class="flex justify-end gap-2">
            <NButton size="small" @click="renameModalOpen = false">取消</NButton>
            <NButton size="small" type="primary" @click="confirmRename">保存</NButton>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
