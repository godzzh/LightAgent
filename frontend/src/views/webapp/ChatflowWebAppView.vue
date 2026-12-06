<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NButton, NInput, NInputNumber, NSpin, NSwitch, useDialog, useMessage } from 'naive-ui'
import BlockIcon from '@/components/workflow/BlockIcon.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import { getOrCreateWebAppUserId, webappApi } from '@/api/webapp'
import type { WebAppConversation, WebAppMeta } from '@/types'
import { useThemeStore } from '@/stores/theme'
import { formatDuration } from '@/utils/format'
import { renderMarkdown } from '@/utils/markdown'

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
  streaming?: boolean
  error?: string
  steps?: StepTrace[]
  stepsOpen?: boolean
  duration_ms?: number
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
const sending = ref(false)
const listRef = ref<HTMLDivElement | null>(null)
let streamHandle: { abort: () => void } | null = null

const displayTitle = computed(() => meta.value?.site_config?.title || meta.value?.name || '对话应用')
const displayDesc = computed(() => meta.value?.site_config?.description || meta.value?.description || '')
const showWorkflowSteps = computed(() => meta.value?.site_config?.show_workflow_steps !== false)
const extraParams = computed(() => (meta.value?.start_params || []).filter((p) => p.name !== 'query'))
const welcomeMessage = computed(
  () => meta.value?.features?.welcome_message || `你好！我是 ${displayTitle.value}，有什么可以帮您的？`,
)
const openingQuestions = computed(() => (meta.value?.features?.opening_questions || []).filter(Boolean))
const activeConversation = computed(() => conversations.value.find((c) => c.id === activeConvId.value) || null)

function scrollToBottom() {
  nextTick(() => {
    if (listRef.value) listRef.value.scrollTop = listRef.value.scrollHeight
  })
}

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
    messages.value = res.messages.map((m) => ({
      id: m.id,
      role: m.role,
      content: m.content,
      steps: m.meta?.steps || [],
      stepsOpen: false,
      duration_ms: m.meta?.duration_ms,
      error: m.meta?.error,
    }))
    scrollToBottom()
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
}

function promptRename(conv: WebAppConversation) {
  let titleInput = conv.title
  dialog.create({
    title: '重命名对话',
    content: () =>
      // 使用原生回调配合 NaiveUI NInput，简洁可靠
      null,
    positiveText: '保存',
    negativeText: '取消',
  })
  void titleInput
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
    content: `确定删除「${conv.title}」吗？`,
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

async function sendText(preset?: string) {
  const q = (preset ?? draft.value).trim()
  if (!q || sending.value) return
  draft.value = ''

  const history = messages.value
    .filter((m) => !m.error && m.content)
    .map((m) => ({ role: m.role, content: m.content }))

  messages.value.push({ id: `u_${Date.now()}`, role: 'user', content: q })
  const assistantMsg: ChatMsg = {
    id: `a_${Date.now()}`,
    role: 'assistant',
    content: '',
    streaming: true,
    steps: [],
    stepsOpen: false,
  }
  messages.value.push(assistantMsg)
  scrollToBottom()

  sending.value = true
  const inputs: Record<string, any> = { query: q }
  for (const p of extraParams.value) {
    inputs[p.name] = userInputs[p.name]
  }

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
          const st = assistantMsg.steps?.find((s) => s.node_id === d.node_id)
          if (st) {
            st.status = 'succeeded'
            st.duration_ms = d.duration_ms
          }
          if (d.node_type === 'answer' && d.outputs?.answer && !assistantMsg.content) {
            assistantMsg.content = d.outputs.answer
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

function stopSending() {
  streamHandle?.abort()
  sending.value = false
}

function onInputKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    sendText()
  }
}

async function copyMessage(content: string) {
  if (!content) return
  await navigator.clipboard.writeText(content)
  message.success('已复制内容')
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
onBeforeUnmount(() => streamHandle?.abort())
void promptRename
</script>

<template>
  <div class="h-screen w-screen overflow-hidden flex bg-canvas text-ink">
    <div v-if="loading" class="flex-1 flex items-center justify-center"><NSpin size="large" /></div>

    <div v-else-if="loadError" class="flex-1 flex items-center justify-center p-6">
      <div class="la-card max-w-[440px] w-full p-8 text-center space-y-3">
        <div class="w-12 h-12 rounded-2xl bg-inset mx-auto flex items-center justify-center text-muted">
          <LaIcon name="warn" :size="24" />
        </div>
        <h1 class="text-[17px] font-semibold text-ink m-0">无法访问该 Web 应用</h1>
        <p class="text-[13px] text-muted m-0">{{ loadError }}</p>
      </div>
    </div>

    <template v-else-if="meta">
      <!-- 左侧历史会话栏 -->
      <aside
        class="shrink-0 h-full border-r border-line bg-elevated flex flex-col transition-[width] duration-200 z-30"
        :class="[
          sidebarCollapsed ? 'w-[68px]' : 'w-[260px]',
          mobileDrawer ? 'fixed inset-y-0 left-0 !w-[260px]' : 'hidden md:flex',
        ]"
      >
        <div class="p-3.5 border-b border-line flex items-center justify-between gap-2">
          <div class="flex items-center gap-2.5 min-w-0">
            <span
              class="w-9 h-9 rounded-[10px] shrink-0 flex items-center justify-center text-[18px] border border-black/5"
              :style="{ background: meta.icon_bg || '#E0F2FE' }"
            >
              {{ meta.icon || '💬' }}
            </span>
            <span v-if="!sidebarCollapsed || mobileDrawer" class="text-[14px] font-semibold text-ink truncate">
              {{ displayTitle }}
            </span>
          </div>
          <button
            type="button"
            class="hidden md:flex w-7 h-7 rounded-[7px] items-center justify-center text-muted hover:text-ink hover:bg-inset shrink-0"
            @click="sidebarCollapsed = !sidebarCollapsed"
          >
            <LaIcon name="sidebar" :size="15" />
          </button>
        </div>

        <div class="p-2.5">
          <NButton type="primary" dashed block @click="startNewChat">
            <template #icon><LaIcon name="plus" :size="14" /></template>
            <span v-if="!sidebarCollapsed || mobileDrawer">开启新对话</span>
          </NButton>
        </div>

        <!-- 会话列表 -->
        <div class="flex-1 min-h-0 overflow-y-auto px-2 pb-2 space-y-1">
          <div
            v-for="conv in conversations"
            :key="conv.id"
            class="group flex items-center gap-2 px-2.5 h-9 rounded-[8px] cursor-pointer transition-colors"
            :class="
              activeConvId === conv.id
                ? 'bg-primary/10 text-primary font-medium'
                : 'text-ink-2 hover:bg-inset'
            "
            @click="selectConversation(conv.id)"
          >
            <LaIcon name="chat" :size="15" class="shrink-0" />
            <span v-if="!sidebarCollapsed || mobileDrawer" class="flex-1 truncate text-[12.5px]">
              {{ conv.title }}
            </span>
            <div
              v-if="(!sidebarCollapsed || mobileDrawer)"
              class="hidden group-hover:flex items-center gap-0.5 shrink-0"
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

        <div class="p-3 border-t border-line flex items-center justify-between gap-2">
          <span
            v-if="(!sidebarCollapsed || mobileDrawer) && meta.site_config?.copyright"
            class="text-[11px] text-muted truncate"
          >
            {{ meta.site_config.copyright }}
          </span>
          <span v-else-if="!sidebarCollapsed || mobileDrawer" class="text-[11px] text-muted">
            Powered by LightAgent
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
        class="fixed inset-0 bg-black/40 z-20 md:hidden"
        @click="mobileDrawer = false"
      />

      <!-- 右侧对话主区 -->
      <main class="flex-1 min-w-0 h-full flex flex-col overflow-hidden">
        <!-- 顶部栏 -->
        <header class="h-[54px] shrink-0 px-4 border-b border-line bg-elevated/80 backdrop-blur-sm flex items-center justify-between gap-3">
          <div class="flex items-center gap-2 min-w-0">
            <button
              type="button"
              class="md:hidden w-8 h-8 rounded-[7px] flex items-center justify-center text-muted hover:bg-inset"
              @click="mobileDrawer = true"
            >
              <LaIcon name="menu" :size="17" />
            </button>
            <div class="text-[14px] font-semibold text-ink truncate">
              {{ activeConversation?.title || '新对话' }}
            </div>
          </div>
          <div class="flex items-center gap-2">
            <NButton v-if="extraParams.length" size="small" @click="showInputsPanel = !showInputsPanel">
              <template #icon><LaIcon name="sliders" :size="14" /></template>
              对话参数
            </NButton>
            <NButton size="small" @click="startNewChat">
              <template #icon><LaIcon name="plus" :size="14" /></template>
              新对话
            </NButton>
          </div>
        </header>

        <!-- 可折叠自定义参数面板 -->
        <div v-if="showInputsPanel && extraParams.length" class="px-5 py-3 border-b border-line bg-subtle/70">
          <div class="max-w-[780px] mx-auto grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div v-for="p in extraParams" :key="p.name">
              <label class="block text-[11.5px] font-medium text-muted mb-1">{{ p.description || p.name }}</label>
              <NInputNumber v-if="p.type === 'number'" v-model:value="userInputs[p.name]" size="small" class="w-full" />
              <NSwitch v-else-if="p.type === 'boolean'" v-model:value="userInputs[p.name]" :round="false" />
              <NInput v-else v-model:value="userInputs[p.name]" size="small" :placeholder="`输入 ${p.name}`" />
            </div>
          </div>
        </div>

        <!-- 消息流 -->
        <div ref="listRef" class="flex-1 min-h-0 overflow-y-auto px-4 py-6">
          <div v-if="msgLoading" class="h-full flex items-center justify-center"><NSpin /></div>

          <!-- 空白欢迎屏 -->
          <div
            v-else-if="!messages.length"
            class="max-w-[680px] mx-auto h-full flex flex-col items-center justify-center text-center py-8"
          >
            <span
              class="w-16 h-16 rounded-2xl flex items-center justify-center text-[32px] mb-4 border border-black/5 shadow-sm"
              :style="{ background: meta.icon_bg || '#E0F2FE' }"
            >
              {{ meta.icon || '💬' }}
            </span>
            <h2 class="text-[20px] font-semibold text-ink m-0">{{ displayTitle }}</h2>
            <p v-if="displayDesc" class="text-[13px] text-muted mt-1.5 mb-0 max-w-[460px]">
              {{ displayDesc }}
            </p>
            <div class="mt-5 p-4 rounded-2xl bg-elevated border border-line text-[13.5px] text-ink leading-[1.6] max-w-[540px]">
              {{ welcomeMessage }}
            </div>
            <div v-if="openingQuestions.length" class="flex flex-wrap items-center justify-center gap-2 mt-5 max-w-[600px]">
              <button
                v-for="(q, idx) in openingQuestions"
                :key="idx"
                type="button"
                class="px-3.5 py-2 rounded-xl border border-line bg-elevated hover:border-primary/50 hover:text-primary text-[12.5px] text-ink-2 transition-colors text-left"
                @click="sendText(q)"
              >
                {{ q }}
              </button>
            </div>
          </div>

          <!-- 对话气泡列表 -->
          <div v-else class="max-w-[780px] mx-auto space-y-5">
            <div
              v-for="msg in messages"
              :key="msg.id"
              class="flex gap-3"
              :class="msg.role === 'user' ? 'justify-end' : 'justify-start'"
            >
              <div
                v-if="msg.role === 'assistant'"
                class="w-8 h-8 rounded-[9px] shrink-0 flex items-center justify-center text-[16px] border border-black/5 mt-0.5"
                :style="{ background: meta.icon_bg || '#E0F2FE' }"
              >
                {{ meta.icon || '💬' }}
              </div>

              <div
                class="max-w-[82%] space-y-2"
                :class="msg.role === 'user' ? 'items-end flex flex-col' : 'flex-1 min-w-0'"
              >
                <!-- 可折叠工作流步骤 -->
                <div
                  v-if="msg.role === 'assistant' && showWorkflowSteps && msg.steps && msg.steps.length"
                  class="rounded-[10px] border border-line bg-elevated/80 overflow-hidden"
                >
                  <button
                    type="button"
                    class="w-full px-3 py-1.5 flex items-center justify-between text-[12px] text-muted hover:text-ink"
                    @click="msg.stepsOpen = !msg.stepsOpen"
                  >
                    <span>工作流执行过程 ({{ msg.steps.length }} 步)</span>
                    <LaIcon :name="msg.stepsOpen ? 'chevronDown' : 'chevronRight'" :size="13" />
                  </button>
                  <div v-if="msg.stepsOpen" class="px-3 pb-2.5 pt-1 border-t border-line space-y-1">
                    <div
                      v-for="st in msg.steps"
                      :key="st.node_id"
                      class="flex items-center justify-between text-[11.5px]"
                    >
                      <div class="flex items-center gap-1.5 min-w-0">
                        <BlockIcon :type="st.node_type" size="xs" />
                        <span class="text-ink truncate">{{ st.title }}</span>
                      </div>
                      <span class="text-muted tabular-nums shrink-0">
                        {{ st.duration_ms ? formatDuration(st.duration_ms) : '' }}
                        {{ st.status === 'succeeded' ? '✓' : st.status === 'failed' ? '✕' : '…' }}
                      </span>
                    </div>
                  </div>
                </div>

                <div
                  class="rounded-2xl px-4 py-2.5 text-[14px] leading-[1.65]"
                  :class="
                    msg.role === 'user'
                      ? 'bg-primary text-white rounded-br-sm'
                      : 'bg-elevated border border-line text-ink rounded-bl-sm'
                  "
                >
                  <div v-if="msg.error" class="text-red-500 text-[13px]">{{ msg.error }}</div>
                  <div v-else-if="msg.role === 'user'" class="whitespace-pre-wrap">{{ msg.content }}</div>
                  <div v-else-if="msg.content" class="la-md" v-html="renderMarkdown(msg.content)" />
                  <span v-else-if="msg.streaming" class="text-muted text-[13px]">思考中...</span>
                </div>

                <div
                  v-if="msg.role === 'assistant' && !msg.streaming && msg.content"
                  class="flex items-center gap-2 text-[11px] text-muted pl-1"
                >
                  <button type="button" class="hover:text-ink inline-flex items-center gap-1" @click="copyMessage(msg.content)">
                    <LaIcon name="copy" :size="12" />
                    复制
                  </button>
                  <span v-if="msg.duration_ms">· {{ formatDuration(msg.duration_ms) }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 底部输入区 -->
        <div class="shrink-0 px-4 pb-4 pt-2 border-t border-line bg-elevated/70">
          <div class="max-w-[780px] mx-auto flex items-end gap-2">
            <NInput
              v-model:value="draft"
              type="textarea"
              :autosize="{ minRows: 1, maxRows: 5 }"
              placeholder="输入消息，按 Enter 发送，Shift + Enter 换行"
              @keydown="onInputKeydown"
            />
            <NButton v-if="!sending" type="primary" :disabled="!draft.trim()" @click="sendText()">
              <template #icon><LaIcon name="send" :size="15" /></template>
              发送
            </NButton>
            <NButton v-else type="error" @click="stopSending">
              <template #icon><LaIcon name="stop" :size="15" /></template>
              停止
            </NButton>
          </div>
        </div>
      </main>

      <!-- 重命名弹窗 -->
      <div
        v-if="renameModalOpen"
        class="fixed inset-0 z-50 bg-black/45 flex items-center justify-center p-4"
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
