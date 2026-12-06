<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { NButton, NInput, NModal, NPopover, useMessage } from 'naive-ui'
import LaIcon from '@/components/common/LaIcon.vue'
import { workflowApi } from '@/api/workflows'
import type { Workflow, WorkflowMode } from '@/types'

const props = defineProps<{
  show: boolean
  defaultMode?: WorkflowMode
  defaultTab?: 'blank' | 'template'
}>()

const emit = defineEmits<{
  (e: 'update:show', v: boolean): void
  (e: 'created', wf: Workflow): void
}>()

const message = useMessage()
const tab = ref<'blank' | 'template'>('blank')
const creating = ref(false)
const iconPopover = ref(false)

const EMOJIS = ['🤖', '💬', '⚡', '🧠', '📚', '🔍', '🛠️', '✨', '📊', '🎯', '🚀', '🧩', '📝', '🌐', '🤝', '💡']
const COLORS = ['#E0F2FE', '#EEF2FF', '#FFEAD5', '#DCFCE7', '#FCE7F3', '#F3E8FF', '#FEF3C7', '#E2E8F0']

const form = reactive<{
  mode: WorkflowMode
  name: string
  description: string
  icon: string
  icon_bg: string
}>({
  mode: props.defaultMode || 'chatflow',
  name: '',
  description: '',
  icon: props.defaultMode === 'workflow' ? '⚡' : '💬',
  icon_bg: props.defaultMode === 'workflow' ? '#EEF2FF' : '#E0F2FE',
})

watch(
  () => props.show,
  (open) => {
    if (open) {
      tab.value = props.defaultTab || 'blank'
      const m = props.defaultMode || 'chatflow'
      form.mode = m
      form.name = ''
      form.description = ''
      form.icon = m === 'chatflow' ? '💬' : '⚡'
      form.icon_bg = m === 'chatflow' ? '#E0F2FE' : '#EEF2FF'
    }
  },
)

function selectMode(m: WorkflowMode) {
  form.mode = m
  if (form.icon === '💬' || form.icon === '⚡') {
    form.icon = m === 'chatflow' ? '💬' : '⚡'
  }
  if (form.icon_bg === '#E0F2FE' || form.icon_bg === '#EEF2FF') {
    form.icon_bg = m === 'chatflow' ? '#E0F2FE' : '#EEF2FF'
  }
}

const previewInfo = computed(() =>
  form.mode === 'chatflow'
    ? {
        badge: 'CHATFLOW',
        title: '对话工作流 (Chatflow)',
        desc: '面向多轮对话场景的工作流编排。内置对话记忆（Memory）、会话变量、开场白与流式直接回复节点，适合智能客服、知识库问答助手与多轮业务引导。',
      }
    : {
        badge: 'WORKFLOW',
        title: '编排工作流 (Workflow)',
        desc: '面向自动化任务与单轮批处理的数据流编排。支持自定义输入表单、条件分支、代码与 HTTP 处理，并通过结束节点返回结构化变量结果。',
      },
)

const TEMPLATES: {
  id: string
  mode: WorkflowMode
  icon: string
  icon_bg: string
  name: string
  description: string
  graph: { nodes: any[]; edges: any[] }
  features?: Record<string, any>
}[] = [
  {
    id: 'tpl_rag_chat',
    mode: 'chatflow',
    icon: '📚',
    icon_bg: '#E0F2FE',
    name: '知识库问答助手',
    description: '先检索知识库片段，再交由大模型结合上下文与历史记忆流式回复',
    features: {
      welcome_message: '你好！我可以基于你的知识库为你解答问题，请问想了解什么？',
      opening_questions: ['帮我总结这份文档的核心要点', '有哪些常见操作步骤？'],
    },
    graph: {
      nodes: [
        { id: 'start_1', type: 'start', position: { x: 60, y: 200 }, data: { title: '开始', params: [] } },
        {
          id: 'knowledge_1',
          type: 'knowledge',
          position: { x: 340, y: 200 },
          data: { title: '知识检索', dataset_ids: [], query: '{{sys.query}}', top_k: 4, threshold: 0.3 },
        },
        {
          id: 'llm_1',
          type: 'llm',
          position: { x: 640, y: 200 },
          data: {
            title: 'LLM',
            system_prompt: '请基于以下检索到的知识库内容回答用户问题。如知识库未覆盖，请如实说明。\n\n{{knowledge_1.text}}',
            user_prompt: '{{sys.query}}',
            memory_enabled: true,
            temperature: 0.5,
            max_tokens: 2048,
          },
        },
        { id: 'answer_1', type: 'answer', position: { x: 940, y: 200 }, data: { title: '直接回复', answer: '{{llm_1.text}}' } },
      ],
      edges: [
        { id: 'e_1', source: 'start_1', target: 'knowledge_1' },
        { id: 'e_2', source: 'knowledge_1', target: 'llm_1' },
        { id: 'e_3', source: 'llm_1', target: 'answer_1' },
      ],
    },
  },
  {
    id: 'tpl_intent_chat',
    mode: 'chatflow',
    icon: '🎯',
    icon_bg: '#DCFCE7',
    name: '智能意图路由客服',
    description: '通过问题分类器识别售后/咨询意图，分别路由到不同专业提示词节点',
    features: {
      welcome_message: '欢迎使用智能客服，我可以为你处理产品咨询或售后问题。',
      opening_questions: ['产品如何开通试用？', '我的订单需要退款处理'],
    },
    graph: {
      nodes: [
        { id: 'start_1', type: 'start', position: { x: 60, y: 220 }, data: { title: '开始', params: [] } },
        {
          id: 'classifier_1',
          type: 'question_classifier',
          position: { x: 330, y: 200 },
          data: {
            title: '问题分类器',
            query: '{{sys.query}}',
            classes: [
              { id: 'class_1', name: '产品咨询' },
              { id: 'class_2', name: '售后支持' },
            ],
          },
        },
        {
          id: 'llm_1',
          type: 'llm',
          position: { x: 650, y: 100 },
          data: { title: '售前顾问 LLM', system_prompt: '你是售前产品顾问，专业解答产品功能与定价。', user_prompt: '{{sys.query}}', memory_enabled: true },
        },
        {
          id: 'llm_2',
          type: 'llm',
          position: { x: 650, y: 310 },
          data: { title: '售后专员 LLM', system_prompt: '你是售后支持专员，耐心排查问题并给出解决方案。', user_prompt: '{{sys.query}}', memory_enabled: true },
        },
        { id: 'answer_1', type: 'answer', position: { x: 960, y: 100 }, data: { title: '咨询回复', answer: '{{llm_1.text}}' } },
        { id: 'answer_2', type: 'answer', position: { x: 960, y: 310 }, data: { title: '售后回复', answer: '{{llm_2.text}}' } },
      ],
      edges: [
        { id: 'e_1', source: 'start_1', target: 'classifier_1' },
        { id: 'e_2', source: 'classifier_1', sourceHandle: 'class_1', target: 'llm_1' },
        { id: 'e_3', source: 'classifier_1', sourceHandle: 'class_2', target: 'llm_2' },
        { id: 'e_4', source: 'llm_1', target: 'answer_1' },
        { id: 'e_5', source: 'llm_2', target: 'answer_2' },
      ],
    },
  },
  {
    id: 'tpl_text_extract',
    mode: 'workflow',
    icon: '📊',
    icon_bg: '#EEF2FF',
    name: '长文本摘要与结构化提取',
    description: '输入任意文章或工单，自动生成核心摘要与结构化 JSON 结论',
    graph: {
      nodes: [
        {
          id: 'start_1',
          type: 'start',
          position: { x: 60, y: 200 },
          data: {
            title: '开始',
            params: [
              { name: 'content', type: 'string', required: true, default: '', description: '待分析原始文本' },
              { name: 'language', type: 'string', required: false, default: '中文', description: '输出语言' },
            ],
          },
        },
        {
          id: 'llm_1',
          type: 'llm',
          position: { x: 360, y: 200 },
          data: {
            title: '摘要提取 LLM',
            system_prompt: '请使用 {{start.language}} 输出 3 条核心要点，并提取关键实体。',
            user_prompt: '{{start.content}}',
            temperature: 0.3,
          },
        },
        {
          id: 'end_1',
          type: 'end',
          position: { x: 680, y: 200 },
          data: { title: '结束', outputs: [{ name: 'summary', value_selector: 'llm_1.text' }] },
        },
      ],
      edges: [
        { id: 'e_1', source: 'start_1', target: 'llm_1' },
        { id: 'e_2', source: 'llm_1', target: 'end_1' },
      ],
    },
  },
  {
    id: 'tpl_cond_flow',
    mode: 'workflow',
    icon: '⚡',
    icon_bg: '#FFEAD5',
    name: '条件分流自动化处理',
    description: '根据输入长度或关键字走 IF/ELSE 不同处理分支，最后由变量聚合器统一输出',
    graph: {
      nodes: [
        {
          id: 'start_1',
          type: 'start',
          position: { x: 60, y: 210 },
          data: { title: '开始', params: [{ name: 'query', type: 'string', required: true, default: '', description: '输入文本' }] },
        },
        {
          id: 'condition_1',
          type: 'condition',
          position: { x: 330, y: 200 },
          data: {
            title: '条件分支',
            cases: [
              { id: 'true', logical_operator: 'and', conditions: [{ variable: 'start.query', operator: 'contains', value: '翻译' }] },
            ],
          },
        },
        {
          id: 'llm_1',
          type: 'llm',
          position: { x: 640, y: 100 },
          data: { title: '翻译助手', system_prompt: '将用户输入精准翻译为地道英文。', user_prompt: '{{start.query}}' },
        },
        {
          id: 'llm_2',
          type: 'llm',
          position: { x: 640, y: 300 },
          data: { title: '通用润色', system_prompt: '润色以下文本，使其更简洁专业。', user_prompt: '{{start.query}}' },
        },
        {
          id: 'agg_1',
          type: 'variable_aggregator',
          position: { x: 940, y: 200 },
          data: { title: '变量聚合器', variables: ['llm_1.text', 'llm_2.text'] },
        },
        {
          id: 'end_1',
          type: 'end',
          position: { x: 1220, y: 200 },
          data: { title: '结束', outputs: [{ name: 'result', value_selector: 'agg_1.output' }] },
        },
      ],
      edges: [
        { id: 'e_1', source: 'start_1', target: 'condition_1' },
        { id: 'e_2', source: 'condition_1', sourceHandle: 'true', target: 'llm_1' },
        { id: 'e_3', source: 'condition_1', sourceHandle: 'false', target: 'llm_2' },
        { id: 'e_4', source: 'llm_1', target: 'agg_1' },
        { id: 'e_5', source: 'llm_2', target: 'agg_1' },
        { id: 'e_6', source: 'agg_1', target: 'end_1' },
      ],
    },
  },
]

async function handleCreate() {
  if (!form.name.trim()) {
    message.warning('请输入工作流名称')
    return
  }
  creating.value = true
  try {
    const wf = await workflowApi.create({
      name: form.name.trim(),
      description: form.description.trim(),
      mode: form.mode,
      icon: form.icon,
      icon_bg: form.icon_bg,
    })
    emit('update:show', false)
    emit('created', wf)
  } finally {
    creating.value = false
  }
}

async function createFromTemplate(tpl: (typeof TEMPLATES)[number]) {
  creating.value = true
  try {
    const wf = await workflowApi.create({
      name: tpl.name,
      description: tpl.description,
      mode: tpl.mode,
      icon: tpl.icon,
      icon_bg: tpl.icon_bg,
      graph: tpl.graph,
      features: tpl.features || {},
    })
    emit('update:show', false)
    emit('created', wf)
  } finally {
    creating.value = false
  }
}

function onKeydown(e: KeyboardEvent) {
  if (!props.show || tab.value !== 'blank') return
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && form.name.trim() && !creating.value) {
    e.preventDefault()
    handleCreate()
  }
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <NModal
    :show="show"
    :mask-closable="true"
    @update:show="(v: boolean) => emit('update:show', v)"
  >
    <div
      class="w-[920px] max-w-[94vw] max-h-[86vh] bg-elevated border border-line rounded-[16px] shadow-modal overflow-hidden flex flex-col"
    >
      <!-- 空白创建：1:1 Dify 左右分栏 -->
      <div v-if="tab === 'blank'" class="flex flex-1 min-h-0 flex-col md:flex-row">
        <!-- 左栏：配置区 -->
        <div class="w-full md:w-[500px] shrink-0 p-7 flex flex-col overflow-y-auto">
          <div class="flex items-center justify-between mb-5">
            <h2 class="text-[20px] font-semibold text-ink tracking-tight m-0">从空白创建</h2>
            <button
              type="button"
              class="w-7 h-7 rounded-md flex items-center justify-center text-muted hover:bg-inset hover:text-ink"
              aria-label="关闭"
              @click="emit('update:show', false)"
            >
              <LaIcon name="close" :size="16" />
            </button>
          </div>

          <div class="text-[13px] font-semibold text-ink-2 mb-2.5">选择工作流类型</div>
          <div class="grid grid-cols-2 gap-3 mb-5">
            <!-- 对话工作流 -->
            <button
              type="button"
              class="text-left rounded-[12px] p-3.5 border transition-[border-color,box-shadow,background-color] duration-150"
              :class="
                form.mode === 'chatflow'
                  ? 'border-primary bg-primary/[0.04] ring-2 ring-primary/20 shadow-sm'
                  : 'border-line bg-elevated hover:border-primary/40 hover:shadow-xs'
              "
              @click="selectMode('chatflow')"
            >
              <div class="flex items-center justify-between mb-2">
                <span class="w-7 h-7 rounded-[7px] flex items-center justify-center text-white" style="background: #2970ff">
                  <LaIcon name="chatSmile" :size="15" />
                </span>
                <span
                  v-if="form.mode === 'chatflow'"
                  class="text-[10.5px] font-semibold px-1.5 py-0.5 rounded-full bg-primary/12 text-primary"
                >
                  已选
                </span>
              </div>
              <div class="text-[13.5px] font-semibold text-ink">对话工作流</div>
              <div class="text-[11.5px] text-muted mt-1 leading-[1.45] line-clamp-2">
                支持多轮记忆、会话变量与流式直接回复 (Chatflow)
              </div>
            </button>

            <!-- 编排工作流 -->
            <button
              type="button"
              class="text-left rounded-[12px] p-3.5 border transition-[border-color,box-shadow,background-color] duration-150"
              :class="
                form.mode === 'workflow'
                  ? 'border-primary bg-primary/[0.04] ring-2 ring-primary/20 shadow-sm'
                  : 'border-line bg-elevated hover:border-primary/40 hover:shadow-xs'
              "
              @click="selectMode('workflow')"
            >
              <div class="flex items-center justify-between mb-2">
                <span class="w-7 h-7 rounded-[7px] flex items-center justify-center text-white" style="background: #6172f3">
                  <LaIcon name="flow" :size="15" />
                </span>
                <span
                  v-if="form.mode === 'workflow'"
                  class="text-[10.5px] font-semibold px-1.5 py-0.5 rounded-full bg-primary/12 text-primary"
                >
                  已选
                </span>
              </div>
              <div class="text-[13.5px] font-semibold text-ink">编排工作流</div>
              <div class="text-[11.5px] text-muted mt-1 leading-[1.45] line-clamp-2">
                面向自动化与批处理任务的数据流编排 (Workflow)
              </div>
            </button>
          </div>

          <div class="h-px bg-line mb-5"></div>

          <!-- 名称与图标 -->
          <div class="text-[13px] font-semibold text-ink-2 mb-2">工作流名称 & 图标</div>
          <div class="flex items-center gap-2.5 mb-4">
            <NPopover v-model:show="iconPopover" trigger="click" placement="bottom-start">
              <template #trigger>
                <button
                  type="button"
                  class="w-10 h-10 rounded-[10px] border border-line flex items-center justify-center text-[20px] shrink-0 hover:scale-105 transition-transform duration-150"
                  :style="{ background: form.icon_bg }"
                  title="选择图标与颜色"
                >
                  {{ form.icon }}
                </button>
              </template>
              <div class="w-[244px] p-2 space-y-2.5">
                <div class="text-[11.5px] font-medium text-muted">选择图标</div>
                <div class="grid grid-cols-8 gap-1">
                  <button
                    v-for="em in EMOJIS"
                    :key="em"
                    type="button"
                    class="w-7 h-7 rounded-md flex items-center justify-center text-[16px] hover:bg-inset"
                    :class="form.icon === em ? 'bg-primary/15 ring-1 ring-primary' : ''"
                    @click="form.icon = em"
                  >
                    {{ em }}
                  </button>
                </div>
                <div class="text-[11.5px] font-medium text-muted pt-1">背景色</div>
                <div class="flex items-center gap-1.5">
                  <button
                    v-for="c in COLORS"
                    :key="c"
                    type="button"
                    class="w-6 h-6 rounded-full border border-black/10"
                    :class="form.icon_bg === c ? 'ring-2 ring-primary ring-offset-1' : ''"
                    :style="{ background: c }"
                    @click="form.icon_bg = c"
                  />
                </div>
              </div>
            </NPopover>
            <NInput
              v-model:value="form.name"
              placeholder="给你的工作流起一个名字，例如：智能客服助手"
              class="flex-1"
              @keyup.enter="handleCreate"
            />
          </div>

          <!-- 描述 -->
          <div class="text-[13px] font-semibold text-ink-2 mb-1.5">
            描述 <span class="font-normal text-[12px] text-muted">(可选)</span>
          </div>
          <NInput
            v-model:value="form.description"
            type="textarea"
            :rows="3"
            placeholder="简要描述该工作流的业务目标和使用场景"
          />

          <div class="flex-1 min-h-4"></div>

          <!-- 底部操作栏 -->
          <div class="flex items-center justify-between pt-5 mt-4 border-t border-line">
            <button
              type="button"
              class="inline-flex items-center gap-1 text-[12.5px] text-muted hover:text-primary"
              @click="tab = 'template'"
            >
              <span>没有灵感？从模板创建</span>
              <LaIcon name="chevronRight" :size="14" />
            </button>
            <div class="flex items-center gap-2">
              <NButton @click="emit('update:show', false)">取消</NButton>
              <NButton type="primary" :loading="creating" :disabled="!form.name.trim()" @click="handleCreate">
                创建
                <span class="ml-1.5 text-[10.5px] opacity-75 hidden sm:inline">Ctrl+↵</span>
              </NButton>
            </div>
          </div>
        </div>

        <!-- 右栏：Dify 风格实时预览区 -->
        <div class="hidden md:flex flex-1 flex-col border-l border-line bg-subtle/60 overflow-hidden">
          <div class="px-6 py-5 border-b border-line bg-elevated/70">
            <div class="text-[11px] font-semibold tracking-wider text-primary mb-1">{{ previewInfo.badge }}</div>
            <div class="text-[15px] font-semibold text-ink">{{ previewInfo.title }}</div>
            <p class="text-[12.5px] text-muted leading-[1.6] mt-1.5 mb-0">
              {{ previewInfo.desc }}
            </p>
          </div>
          <div
            class="flex-1 p-6 flex items-center justify-center relative overflow-hidden"
            style="background-image: repeating-linear-gradient(135deg, transparent, transparent 3px, rgba(15, 23, 42, 0.035) 3px, rgba(15, 23, 42, 0.035) 6px)"
          >
            <!-- Chatflow 架构预览 -->
            <div v-if="form.mode === 'chatflow'" class="w-full space-y-3">
              <div class="bg-elevated border border-line rounded-[14px] p-4 shadow-sm">
                <div class="flex items-center justify-between text-[11px] text-muted mb-3">
                  <span class="font-semibold text-ink">Chatflow 编排画布</span>
                  <span>多轮记忆 · 流式回复</span>
                </div>
                <div class="flex items-center gap-2">
                  <div class="flex-1 rounded-[10px] border border-line bg-subtle p-2.5">
                    <div class="flex items-center gap-1.5 text-[11.5px] font-semibold text-ink">
                      <span class="w-4 h-4 rounded bg-[#2970FF] text-white flex items-center justify-center text-[9px]">▶</span>
                      开始
                    </div>
                    <div class="mt-1.5 text-[10px] font-mono text-primary bg-primary/10 px-1.5 py-0.5 rounded inline-block">sys.query</div>
                  </div>
                  <LaIcon name="chevronRight" :size="14" class="text-muted shrink-0" />
                  <div class="flex-1 rounded-[10px] border border-primary/40 bg-elevated p-2.5 shadow-xs">
                    <div class="flex items-center gap-1.5 text-[11.5px] font-semibold text-ink">
                      <span class="w-4 h-4 rounded bg-[#6172F3] text-white flex items-center justify-center text-[9px]">✦</span>
                      LLM
                    </div>
                    <div class="mt-1.5 text-[10px] text-muted">上下文记忆 + RAG</div>
                  </div>
                  <LaIcon name="chevronRight" :size="14" class="text-muted shrink-0" />
                  <div class="flex-1 rounded-[10px] border border-line bg-subtle p-2.5">
                    <div class="flex items-center gap-1.5 text-[11.5px] font-semibold text-ink">
                      <span class="w-4 h-4 rounded bg-[#F79009] text-white flex items-center justify-center text-[9px]">💬</span>
                      直接回复
                    </div>
                    <div class="mt-1.5 text-[10px] text-muted">实时流式输出</div>
                  </div>
                </div>
              </div>
              <div class="bg-elevated border border-line rounded-[14px] p-3.5 shadow-sm space-y-2">
                <div class="text-[11px] font-semibold text-muted">右侧对话预览窗口</div>
                <div class="flex justify-end">
                  <span class="text-[11.5px] px-2.5 py-1.5 rounded-[10px] bg-primary text-white">帮我查一下退换货政策</span>
                </div>
                <div class="flex justify-start">
                  <div class="text-[11.5px] px-2.5 py-1.5 rounded-[10px] bg-subtle border border-line text-ink-2">
                    <div class="text-[10px] text-primary font-medium mb-0.5">✓ 工作流过程 · 3 节点 · 420ms</div>
                    支持 7 天无理由退换货，请提供订单号继续办理…
                  </div>
                </div>
              </div>
            </div>

            <!-- Workflow 架构预览 -->
            <div v-else class="w-full space-y-3">
              <div class="bg-elevated border border-line rounded-[14px] p-4 shadow-sm">
                <div class="flex items-center justify-between text-[11px] text-muted mb-3">
                  <span class="font-semibold text-ink">Workflow 数据流编排</span>
                  <span>自动化 · 结构化输出</span>
                </div>
                <div class="flex items-center gap-2">
                  <div class="flex-1 rounded-[10px] border border-line bg-subtle p-2.5">
                    <div class="flex items-center gap-1.5 text-[11.5px] font-semibold text-ink">
                      <span class="w-4 h-4 rounded bg-[#2970FF] text-white flex items-center justify-center text-[9px]">▶</span>
                      开始
                    </div>
                    <div class="mt-1.5 text-[10px] font-mono text-muted">输入表单变量</div>
                  </div>
                  <LaIcon name="chevronRight" :size="14" class="text-muted shrink-0" />
                  <div class="flex-1 rounded-[10px] border border-primary/40 bg-elevated p-2.5 shadow-xs">
                    <div class="flex items-center gap-1.5 text-[11.5px] font-semibold text-ink">
                      <span class="w-4 h-4 rounded bg-[#06AED4] text-white flex items-center justify-center text-[9px]">⑂</span>
                      分支 / LLM
                    </div>
                    <div class="mt-1.5 text-[10px] text-muted">IF/ELSE · 代码</div>
                  </div>
                  <LaIcon name="chevronRight" :size="14" class="text-muted shrink-0" />
                  <div class="flex-1 rounded-[10px] border border-line bg-subtle p-2.5">
                    <div class="flex items-center gap-1.5 text-[11.5px] font-semibold text-ink">
                      <span class="w-4 h-4 rounded bg-[#F79009] text-white flex items-center justify-center text-[9px]">⚑</span>
                      结束
                    </div>
                    <div class="mt-1.5 text-[10px] font-mono text-primary">JSON 输出</div>
                  </div>
                </div>
              </div>
              <div class="bg-elevated border border-line rounded-[14px] p-3.5 shadow-sm">
                <div class="flex items-center gap-3 text-[11px] font-semibold text-muted border-b border-line pb-2 mb-2">
                  <span>输入</span>
                  <span class="text-primary">结果</span>
                  <span>详情</span>
                  <span>追踪</span>
                </div>
                <pre class="text-[11px] font-mono text-ink-2 m-0 bg-subtle rounded-lg p-2.5">{
  "summary": "已自动完成数据提取与归类",
  "status": "succeeded"
}</pre>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- 模板创建模式 -->
      <div v-else class="p-6 flex flex-col max-h-[82vh]">
        <div class="flex items-center justify-between mb-4">
          <div class="flex items-center gap-2.5">
            <NButton quaternary @click="tab = 'blank'">
              <template #icon><LaIcon name="chevronLeft" :size="15" /></template>
              返回空白创建
            </NButton>
            <h2 class="text-[17px] font-semibold text-ink m-0">从模板快速创建</h2>
          </div>
          <button
            type="button"
            class="w-7 h-7 rounded-md flex items-center justify-center text-muted hover:bg-inset hover:text-ink"
            @click="emit('update:show', false)"
          >
            <LaIcon name="close" :size="16" />
          </button>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 gap-3 overflow-y-auto py-1">
          <div
            v-for="tpl in TEMPLATES"
            :key="tpl.id"
            class="border border-line rounded-[12px] p-4 bg-elevated hover:border-primary/50 hover:shadow-sm transition-[border-color,box-shadow] duration-150 flex flex-col"
          >
            <div class="flex items-start gap-3">
              <span
                class="w-10 h-10 rounded-[10px] flex items-center justify-center text-[20px] shrink-0"
                :style="{ background: tpl.icon_bg }"
              >
                {{ tpl.icon }}
              </span>
              <div class="min-w-0 flex-1">
                <div class="flex items-center gap-2">
                  <span class="text-[14px] font-semibold text-ink truncate">{{ tpl.name }}</span>
                  <span
                    class="text-[10px] font-semibold px-1.5 py-0.5 rounded shrink-0"
                    :style="
                      tpl.mode === 'chatflow'
                        ? { background: 'var(--la-info-bg)', color: 'var(--la-info-text)' }
                        : { background: 'rgba(97,114,243,0.12)', color: '#6172F3' }
                    "
                  >
                    {{ tpl.mode === 'chatflow' ? '对话工作流' : '编排工作流' }}
                  </span>
                </div>
                <p class="text-[12px] text-muted mt-1 leading-[1.5] mb-0">{{ tpl.description }}</p>
              </div>
            </div>
            <div class="flex items-center justify-between mt-4 pt-3 border-t border-line">
              <span class="text-[11.5px] text-muted">{{ tpl.graph.nodes.length }} 个预设节点</span>
              <NButton type="primary" size="small" :loading="creating" @click="createFromTemplate(tpl)">
                使用此模板
              </NButton>
            </div>
          </div>
        </div>
      </div>
    </div>
  </NModal>
</template>
