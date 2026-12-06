<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  NButton,
  NDropdown,
  NInput,
  NInputNumber,
  NPopover,
  NSelect,
  NSlider,
  NSwitch,
  useMessage,
} from 'naive-ui'
import BlockIcon from './BlockIcon.vue'
import BlockSelectorPopover from './BlockSelectorPopover.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import type { Dataset, ModelConfig, NodeDefinition, WorkflowMode } from '@/types'

const props = defineProps<{
  nodeId: string
  nodeType: string
  mode: WorkflowMode
  data: Record<string, any>
  upstreamVars: { label: string; value: string; group?: string }[]
  models: ModelConfig[]
  datasets: Dataset[]
  definitions: NodeDefinition[]
  nextNodes: { id: string; title: string; type: string; handle?: string | null }[]
  lastRun?: { status: string; inputs?: any; outputs?: any; error?: string; duration_ms?: number } | null
  singleRunning?: boolean
}>()

const emit = defineEmits<{
  (e: 'update', data: Record<string, any>): void
  (e: 'close'): void
  (e: 'delete'): void
  (e: 'duplicate'): void
  (e: 'run-single'): void
  (e: 'append-next', def: NodeDefinition): void
  (e: 'select-node', id: string): void
}>()

const message = useMessage()
const activeTab = ref<'settings' | 'lastRun'>('settings')
const nextAddOpen = ref(false)

function patch(partial: Record<string, any>) {
  emit('update', { ...props.data, ...partial })
}

const llmOptions = computed(() =>
  props.models.filter((m) => m.model_type === 'llm').map((m) => ({ label: m.display_name, value: m.id })),
)
const datasetOptions = computed(() => props.datasets.map((d) => ({ label: d.name, value: d.id })))
const varOptions = computed(() =>
  props.upstreamVars.length
    ? props.upstreamVars.map((v) => ({ label: v.label, key: v.value }))
    : [{ label: '暂无上游变量', key: '', disabled: true }],
)

const opOptions = [
  { label: '等于', value: 'eq' },
  { label: '不等于', value: 'ne' },
  { label: '包含', value: 'contains' },
  { label: '不包含', value: 'not_contains' },
  { label: '大于', value: 'gt' },
  { label: '大于等于', value: 'gte' },
  { label: '小于', value: 'lt' },
  { label: '小于等于', value: 'lte' },
  { label: '为空', value: 'empty' },
  { label: '不为空', value: 'not_empty' },
]

function appendVar(field: string, value: string) {
  if (!value) return
  patch({ [field]: `${props.data[field] || ''}{{${value}}}` })
  message.success(`已插入 {{${value}}}`)
}

function addStartParam() {
  patch({
    params: [
      ...(props.data.params || []),
      { name: '', type: 'string', required: true, default: '', description: '' },
    ],
  })
}

function updateStartParam(idx: number, partial: Record<string, any>) {
  const list = [...(props.data.params || [])]
  list[idx] = { ...list[idx], ...partial }
  patch({ params: list })
}

function removeStartParam(idx: number) {
  patch({ params: (props.data.params || []).filter((_: any, i: number) => i !== idx) })
}

/** 条件分支多 Case（IF / ELIF / ELSE） */
const casesList = computed<any[]>(() => {
  if (Array.isArray(props.data.cases) && props.data.cases.length) return props.data.cases
  return [
    {
      id: 'true',
      logical_operator: 'and',
      conditions: [
        {
          variable: (props.data.left || '').replace(/^\{\{|\}\}$/g, ''),
          operator: props.data.operator || 'contains',
          value: props.data.right || '',
        },
      ],
    },
  ]
})

function updateCases(next: any[]) {
  patch({ cases: next })
}

function addCase() {
  const idx = casesList.value.length + 1
  updateCases([
    ...casesList.value,
    {
      id: `case_${idx}`,
      logical_operator: 'and',
      conditions: [{ variable: '', operator: 'contains', value: '' }],
    },
  ])
}

function addConditionToCase(ci: number) {
  const next = casesList.value.map((c, idx) =>
    idx === ci ? { ...c, conditions: [...(c.conditions || []), { variable: '', operator: 'eq', value: '' }] } : c,
  )
  updateCases(next)
}

/** 问题分类器分类列表 */
const classList = computed<any[]>(() => {
  if (Array.isArray(props.data.classes) && props.data.classes.length) return props.data.classes
  return [
    { id: 'class_1', name: '分类 1' },
    { id: 'class_2', name: '分类 2' },
  ]
})

function updateClasses(next: any[]) {
  patch({ classes: next })
}

function addClass() {
  const n = classList.value.length + 1
  updateClasses([...classList.value, { id: `class_${Date.now().toString(36).slice(-4)}`, name: `分类 ${n}` }])
}

/** 结束节点输出映射 */
function addEndOutput() {
  patch({ outputs: [...(props.data.outputs || []), { name: 'output', value_selector: '' }] })
}

function updateEndOutput(idx: number, partial: Record<string, any>) {
  const list = [...(props.data.outputs || [])]
  list[idx] = { ...list[idx], ...partial }
  patch({ outputs: list })
}

/** 变量聚合器 */
function addAggVar() {
  patch({ variables: [...(props.data.variables || []), ''] })
}

function parseJson(text: string, field: string) {
  try {
    patch({ [field]: text ? JSON.parse(text) : {} })
  } catch {
    // 允许输入过程临时非法 JSON
  }
}

const headersText = computed(() => JSON.stringify(props.data.headers || {}, null, 0))
const paramsText = computed(() => JSON.stringify(props.data.params_obj || {}, null, 0))
</script>

<template>
  <div class="w-[400px] max-w-[92vw] h-full flex flex-col bg-elevated border border-line rounded-[16px] shadow-xl overflow-hidden">
    <!-- 顶部标题栏（1:1 Dify BasePanel Header） -->
    <div class="px-4 pt-3.5 pb-2.5 border-b border-line shrink-0">
      <div class="flex items-center gap-2">
        <BlockIcon :type="nodeType" size="md" />
        <input
          :value="data.title || ''"
          type="text"
          class="flex-1 min-w-0 bg-transparent border border-transparent hover:border-line focus:border-primary rounded-[6px] px-1.5 py-0.5 text-[14.5px] font-semibold text-ink outline-none"
          placeholder="节点名称"
          @input="(e) => patch({ title: (e.target as HTMLInputElement).value })"
        />
        <div class="flex items-center gap-0.5 shrink-0">
          <button
            v-if="nodeType !== 'start'"
            type="button"
            class="w-7 h-7 rounded-[6px] flex items-center justify-center text-muted hover:text-primary hover:bg-inset"
            :disabled="singleRunning"
            title="运行此节点"
            @click="emit('run-single')"
          >
            <LaIcon name="play" :size="14" />
          </button>
          <button
            v-if="nodeType !== 'start'"
            type="button"
            class="w-7 h-7 rounded-[6px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
            title="复制节点"
            @click="emit('duplicate')"
          >
            <LaIcon name="copy" :size="14" />
          </button>
          <button
            v-if="nodeType !== 'start'"
            type="button"
            class="w-7 h-7 rounded-[6px] flex items-center justify-center text-muted hover:text-[#F04438] hover:bg-inset"
            title="删除节点"
            @click="emit('delete')"
          >
            <LaIcon name="trash" :size="14" />
          </button>
          <div class="w-px h-3.5 bg-line mx-1" />
          <button
            type="button"
            class="w-7 h-7 rounded-[6px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
            title="关闭面板"
            @click="emit('close')"
          >
            <LaIcon name="close" :size="15" />
          </button>
        </div>
      </div>

      <!-- 节点描述行 -->
      <input
        :value="data.desc || ''"
        type="text"
        class="mt-1.5 w-full bg-transparent border-0 outline-none text-[12px] text-muted placeholder:text-muted/60 px-1"
        placeholder="添加描述..."
        @input="(e) => patch({ desc: (e.target as HTMLInputElement).value })"
      />

      <!-- 设置 / 上次运行 双 Tab -->
      <div class="flex items-center gap-4 mt-2.5 -mb-2.5">
        <button
          type="button"
          class="pb-2 text-[12.5px] font-semibold border-b-2 transition-colors duration-150"
          :class="activeTab === 'settings' ? 'border-primary text-ink' : 'border-transparent text-muted hover:text-ink'"
          @click="activeTab = 'settings'"
        >
          设置
        </button>
        <button
          type="button"
          class="pb-2 text-[12.5px] font-semibold border-b-2 transition-colors duration-150 flex items-center gap-1.5"
          :class="activeTab === 'lastRun' ? 'border-primary text-ink' : 'border-transparent text-muted hover:text-ink'"
          @click="activeTab = 'lastRun'"
        >
          <span>上次运行</span>
          <span
            v-if="lastRun"
            class="w-1.5 h-1.5 rounded-full"
            :style="{ background: lastRun.status === 'failed' ? '#F04438' : '#16B364' }"
          />
        </button>
      </div>
    </div>

    <!-- 主体内容区 -->
    <div v-if="activeTab === 'settings'" class="flex-1 overflow-y-auto p-4 space-y-4 text-[12.5px]">
      <!-- START -->
      <template v-if="nodeType === 'start'">
        <div v-if="mode === 'chatflow'" class="rounded-[10px] bg-subtle border border-line p-3 space-y-1.5">
          <div class="text-[11.5px] font-semibold text-ink-2">内置系统变量 (Chatflow)</div>
          <div class="flex flex-wrap gap-1.5">
            <span class="px-2 py-0.5 rounded bg-primary/10 text-primary font-mono text-[11px]">sys.query</span>
            <span class="px-2 py-0.5 rounded bg-primary/10 text-primary font-mono text-[11px]">sys.dialogue_count</span>
            <span class="px-2 py-0.5 rounded bg-primary/10 text-primary font-mono text-[11px]">sys.conversation_id</span>
          </div>
        </div>

        <div class="flex items-center justify-between">
          <span class="font-semibold text-ink-2">输入字段</span>
          <NButton size="tiny" quaternary @click="addStartParam">
            <template #icon><LaIcon name="plus" :size="12" /></template>
            添加变量
          </NButton>
        </div>

        <div v-if="!(data.params || []).length" class="text-[12px] text-muted bg-subtle rounded-[8px] p-3 text-center">
          暂无自定义输入变量，点击右上角「添加变量」定义表单字段
        </div>

        <div v-for="(p, i) in data.params || []" :key="i" class="border border-line rounded-[10px] p-2.5 bg-subtle/40 space-y-2">
          <div class="flex items-center gap-1.5">
            <NInput
              :value="p.name"
              size="small"
              placeholder="变量名（如 query）"
              @update:value="(v: string) => updateStartParam(i, { name: v })"
            />
            <NSelect
              :value="p.type"
              size="small"
              class="!w-[96px]"
              :options="['string', 'number', 'boolean'].map((t) => ({ label: t, value: t }))"
              @update:value="(v: string) => updateStartParam(i, { type: v })"
            />
            <button
              type="button"
              class="w-7 h-7 rounded flex items-center justify-center text-muted hover:text-[#F04438]"
              @click="removeStartParam(i)"
            >
              <LaIcon name="trash" :size="13" />
            </button>
          </div>
          <div class="grid grid-cols-2 gap-1.5">
            <NInput
              :value="String(p.default ?? '')"
              size="small"
              placeholder="默认值"
              @update:value="(v: string) => updateStartParam(i, { default: v })"
            />
            <NInput
              :value="p.description || ''"
              size="small"
              placeholder="字段说明"
              @update:value="(v: string) => updateStartParam(i, { description: v })"
            />
          </div>
        </div>
      </template>

      <!-- LLM -->
      <template v-else-if="nodeType === 'llm'">
        <div>
          <div class="font-semibold text-ink-2 mb-1.5">模型</div>
          <NSelect
            :value="data.model_config_id"
            :options="llmOptions"
            placeholder="选择模型（留空使用默认 LLM）"
            clearable
            @update:value="(v: string) => patch({ model_config_id: v })"
          />
        </div>

        <div>
          <div class="font-semibold text-ink-2 mb-1.5">上下文（可选知识检索输出）</div>
          <NSelect
            :value="data.context_variable || null"
            :options="upstreamVars.map((v) => ({ label: v.label, value: v.value }))"
            placeholder="选择知识检索结果变量"
            clearable
            @update:value="(v: string) => patch({ context_variable: v || '' })"
          />
        </div>

        <div>
          <div class="flex items-center justify-between mb-1.5">
            <span class="font-semibold text-ink-2">SYSTEM 提示词</span>
            <NDropdown :options="varOptions" trigger="click" @select="(v: string) => appendVar('system_prompt', v)">
              <NButton size="tiny" quaternary>
                <template #icon><LaIcon name="variable" :size="12" /></template>
                插入变量
              </NButton>
            </NDropdown>
          </div>
          <NInput
            :value="data.system_prompt"
            type="textarea"
            :rows="3"
            placeholder="设定模型角色、输出格式与约束..."
            @update:value="(v: string) => patch({ system_prompt: v })"
          />
        </div>

        <div>
          <div class="flex items-center justify-between mb-1.5">
            <span class="font-semibold text-ink-2">USER 提示词</span>
            <NDropdown :options="varOptions" trigger="click" @select="(v: string) => appendVar('user_prompt', v)">
              <NButton size="tiny" quaternary>
                <template #icon><LaIcon name="variable" :size="12" /></template>
                插入变量
              </NButton>
            </NDropdown>
          </div>
          <NInput
            :value="data.user_prompt"
            type="textarea"
            :rows="4"
            :placeholder="mode === 'chatflow' ? '{{sys.query}}' : '{{start.query}}'"
            @update:value="(v: string) => patch({ user_prompt: v })"
          />
        </div>

        <div v-if="mode === 'chatflow'" class="flex items-center justify-between p-3 rounded-[10px] bg-subtle border border-line">
          <div>
            <div class="font-semibold text-ink">记忆 (Memory)</div>
            <div class="text-[11px] text-muted">自动携带多轮历史对话上下文</div>
          </div>
          <NSwitch
            :value="data.memory_enabled !== false"
            :round="false"
            @update:value="(v: boolean) => patch({ memory_enabled: v })"
          />
        </div>

        <div class="grid grid-cols-2 gap-3 pt-1">
          <div>
            <div class="flex items-center justify-between text-ink-2 mb-1">
              <span>Temperature</span>
              <span class="font-mono text-[11px] text-muted">{{ data.temperature ?? 0.7 }}</span>
            </div>
            <NSlider :value="data.temperature ?? 0.7" :min="0" :max="2" :step="0.1" @update:value="(v: number) => patch({ temperature: v })" />
          </div>
          <div>
            <div class="text-ink-2 mb-1">Max Tokens</div>
            <NInputNumber
              :value="data.max_tokens ?? 2048"
              size="small"
              :min="1"
              :max="32768"
              class="!w-full"
              @update:value="(v: number | null) => patch({ max_tokens: v || 2048 })"
            />
          </div>
        </div>
      </template>

      <!-- KNOWLEDGE -->
      <template v-else-if="nodeType === 'knowledge'">
        <div>
          <div class="font-semibold text-ink-2 mb-1.5">知识库</div>
          <NSelect
            :value="data.dataset_ids || []"
            multiple
            :options="datasetOptions"
            placeholder="选择要检索的知识库"
            @update:value="(v: string[]) => patch({ dataset_ids: v })"
          />
        </div>
        <div>
          <div class="flex items-center justify-between mb-1.5">
            <span class="font-semibold text-ink-2">查询变量</span>
            <NDropdown :options="varOptions" trigger="click" @select="(v: string) => appendVar('query', v)">
              <NButton size="tiny" quaternary>
                <template #icon><LaIcon name="variable" :size="12" /></template>
                变量
              </NButton>
            </NDropdown>
          </div>
          <NInput
            :value="data.query"
            type="textarea"
            :rows="2"
            :placeholder="mode === 'chatflow' ? '{{sys.query}}' : '{{start.query}}'"
            @update:value="(v: string) => patch({ query: v })"
          />
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <div class="text-ink-2 mb-1">Top K</div>
            <NInputNumber :value="data.top_k ?? 4" size="small" :min="1" :max="20" class="!w-full" @update:value="(v: number | null) => patch({ top_k: v || 4 })" />
          </div>
          <div>
            <div class="text-ink-2 mb-1">Score 阈值</div>
            <NInputNumber :value="data.threshold ?? 0.3" size="small" :min="0" :max="1" :step="0.05" class="!w-full" @update:value="(v: number | null) => patch({ threshold: v ?? 0.3 })" />
          </div>
        </div>
      </template>

      <!-- QUESTION CLASSIFIER -->
      <template v-else-if="nodeType === 'question_classifier'">
        <div>
          <div class="font-semibold text-ink-2 mb-1.5">分类模型</div>
          <NSelect
            :value="data.model_config_id"
            :options="llmOptions"
            placeholder="选择模型（默认 LLM）"
            clearable
            @update:value="(v: string) => patch({ model_config_id: v })"
          />
        </div>
        <div>
          <div class="flex items-center justify-between mb-1.5">
            <span class="font-semibold text-ink-2">输入变量</span>
            <NDropdown :options="varOptions" trigger="click" @select="(v: string) => patch({ query: `{{${v}}}` })">
              <NButton size="tiny" quaternary>选择变量</NButton>
            </NDropdown>
          </div>
          <NInput :value="data.query || '{{sys.query}}'" @update:value="(v: string) => patch({ query: v })" />
        </div>
        <div class="space-y-2">
          <div class="flex items-center justify-between">
            <span class="font-semibold text-ink-2">分类列表</span>
            <NButton size="tiny" quaternary @click="addClass">
              <template #icon><LaIcon name="plus" :size="12" /></template>
              添加分类
            </NButton>
          </div>
          <div v-for="(cls, idx) in classList" :key="cls.id" class="flex items-center gap-2">
            <span class="text-[11px] font-semibold text-primary w-10 shrink-0">分类 {{ idx + 1 }}</span>
            <NInput
              :value="cls.name"
              size="small"
              placeholder="输入分类意图名称"
              @update:value="(v: string) => updateClasses(classList.map((c, i) => (i === idx ? { ...c, name: v } : c)))"
            />
            <button
              v-if="classList.length > 1"
              type="button"
              class="text-muted hover:text-[#F04438]"
              @click="updateClasses(classList.filter((_, i) => i !== idx))"
            >
              <LaIcon name="trash" :size="13" />
            </button>
          </div>
        </div>
        <div>
          <div class="font-semibold text-ink-2 mb-1">附加分类指令（可选）</div>
          <NInput :value="data.instruction" type="textarea" :rows="2" placeholder="补充分类判断标准..." @update:value="(v: string) => patch({ instruction: v })" />
        </div>
      </template>

      <!-- CONDITION (IF / ELIF / ELSE) -->
      <template v-else-if="nodeType === 'condition'">
        <div class="space-y-3">
          <div
            v-for="(c, ci) in casesList"
            :key="c.id"
            class="border border-line rounded-[10px] p-3 bg-subtle/40 space-y-2"
          >
            <div class="flex items-center justify-between">
              <span class="text-[12px] font-bold text-primary">{{ ci === 0 ? 'IF' : 'ELIF' }}</span>
              <div class="flex items-center gap-2">
                <NSelect
                  :value="c.logical_operator || 'and'"
                  size="tiny"
                  class="!w-[72px]"
                  :options="[{ label: 'AND', value: 'and' }, { label: 'OR', value: 'or' }]"
                  @update:value="(v: string) => updateCases(casesList.map((item, idx) => (idx === ci ? { ...item, logical_operator: v } : item)))"
                />
                <button
                  v-if="ci > 0"
                  type="button"
                  class="text-muted hover:text-[#F04438]"
                  @click="updateCases(casesList.filter((_, idx) => idx !== ci))"
                >
                  <LaIcon name="trash" :size="13" />
                </button>
              </div>
            </div>

            <div v-for="(cond, k) in c.conditions || []" :key="k" class="space-y-1.5 pt-1 border-t border-line/60 first:border-0 first:pt-0">
              <div class="flex items-center gap-1.5">
                <NSelect
                  :value="cond.variable"
                  size="small"
                  filterable
                  tag
                  placeholder="选择或输入变量"
                  :options="upstreamVars.map((v) => ({ label: v.label, value: v.value }))"
                  @update:value="(v: string) => {
                    const next = casesList.map((item, idx) => idx !== ci ? item : {
                      ...item,
                      conditions: item.conditions.map((x: any, j: number) => j === k ? { ...x, variable: v } : x),
                    })
                    updateCases(next)
                  }"
                />
                <NSelect
                  :value="cond.operator || 'eq'"
                  size="small"
                  class="!w-[105px] shrink-0"
                  :options="opOptions"
                  @update:value="(v: string) => {
                    const next = casesList.map((item, idx) => idx !== ci ? item : {
                      ...item,
                      conditions: item.conditions.map((x: any, j: number) => j === k ? { ...x, operator: v } : x),
                    })
                    updateCases(next)
                  }"
                />
              </div>
              <NInput
                v-if="cond.operator !== 'empty' && cond.operator !== 'not_empty'"
                :value="cond.value"
                size="small"
                placeholder="比较目标值"
                @update:value="(v: string) => {
                  const next = casesList.map((item, idx) => idx !== ci ? item : {
                    ...item,
                    conditions: item.conditions.map((x: any, j: number) => j === k ? { ...x, value: v } : x),
                  })
                  updateCases(next)
                }"
              />
            </div>

            <NButton size="tiny" dashed block @click="addConditionToCase(ci)">+ 添加条件</NButton>
          </div>

          <NButton size="small" dashed block @click="addCase">+ 添加 ELIF 分支</NButton>

          <div class="rounded-[10px] bg-subtle border border-line px-3 py-2 text-[11.5px] text-muted">
            <strong class="text-ink">ELSE</strong>：当以上所有条件均不满足时，自动走 ELSE 分支。
          </div>
        </div>
      </template>

      <!-- HTTP -->
      <template v-else-if="nodeType === 'http'">
        <div class="grid grid-cols-[96px_1fr] gap-2">
          <div>
            <div class="font-semibold text-ink-2 mb-1">Method</div>
            <NSelect
              :value="data.method || 'GET'"
              :options="['GET', 'POST', 'PUT', 'DELETE'].map((m) => ({ label: m, value: m }))"
              @update:value="(v: string) => patch({ method: v })"
            />
          </div>
          <div>
            <div class="font-semibold text-ink-2 mb-1">URL</div>
            <NInput :value="data.url" placeholder="https://api.example.com/v1" @update:value="(v: string) => patch({ url: v })" />
          </div>
        </div>
        <div>
          <div class="font-semibold text-ink-2 mb-1">Headers (JSON)</div>
          <NInput :value="headersText" type="textarea" :rows="2" class="font-mono" @update:value="(v: string) => parseJson(v, 'headers')" />
        </div>
        <div>
          <div class="font-semibold text-ink-2 mb-1">Query 参数 (JSON)</div>
          <NInput :value="paramsText" type="textarea" :rows="2" class="font-mono" @update:value="(v: string) => parseJson(v, 'params_obj')" />
        </div>
        <div>
          <div class="font-semibold text-ink-2 mb-1">Body (JSON)</div>
          <NInput
            :value="typeof data.body === 'string' ? data.body : JSON.stringify(data.body || '', null, 2)"
            type="textarea"
            :rows="3"
            class="font-mono"
            @update:value="(v: string) => parseJson(v, 'body')"
          />
        </div>
        <div>
          <div class="font-semibold text-ink-2 mb-1">超时时间（秒）</div>
          <NInputNumber :value="data.timeout ?? 20" size="small" :min="1" :max="120" class="!w-full" @update:value="(v: number | null) => patch({ timeout: v || 20 })" />
        </div>
      </template>

      <!-- CODE -->
      <template v-else-if="nodeType === 'code'">
        <div class="rounded-[8px] bg-subtle border border-line p-2.5 text-[11.5px] text-muted leading-5">
          安全沙箱表达式求值，支持算术、切片、比较与 <code class="font-mono">len/str/int/join</code>。例：<code class="font-mono">llm_1.text[:200]</code>
        </div>
        <div>
          <div class="flex items-center justify-between mb-1">
            <span class="font-semibold text-ink-2">表达式</span>
            <NDropdown :options="varOptions" trigger="click" @select="(v: string) => appendVar('expression', v)">
              <NButton size="tiny" quaternary>插入变量</NButton>
            </NDropdown>
          </div>
          <NInput :value="data.expression" type="textarea" :rows="5" class="font-mono" @update:value="(v: string) => patch({ expression: v })" />
        </div>
        <div>
          <div class="font-semibold text-ink-2 mb-1">输出变量名</div>
          <NInput :value="data.output_key || 'result'" @update:value="(v: string) => patch({ output_key: v })" />
        </div>
      </template>

      <!-- TEMPLATE -->
      <template v-else-if="nodeType === 'template'">
        <div>
          <div class="flex items-center justify-between mb-1.5">
            <span class="font-semibold text-ink-2">模板内容</span>
            <NDropdown :options="varOptions" trigger="click" @select="(v: string) => appendVar('template', v)">
              <NButton size="tiny" quaternary>插入变量</NButton>
            </NDropdown>
          </div>
          <NInput
            :value="data.template"
            type="textarea"
            :rows="6"
            placeholder="使用 {{node.field}} 拼装结构化文本..."
            @update:value="(v: string) => patch({ template: v })"
          />
        </div>
      </template>

      <!-- VARIABLE AGGREGATOR -->
      <template v-else-if="nodeType === 'variable_aggregator'">
        <div class="text-[12px] text-muted">按顺序选取多路分支中首个非空上游变量作为统一输出 <code class="font-mono">output</code>。</div>
        <div class="space-y-2">
          <div v-for="(v, idx) in data.variables || []" :key="idx" class="flex items-center gap-1.5">
            <NSelect
              :value="v"
              size="small"
              filterable
              tag
              placeholder="选择上游变量"
              :options="upstreamVars.map((u) => ({ label: u.label, value: u.value }))"
              @update:value="(val: string) => {
                const list = [...(data.variables || [])]
                list[idx] = val
                patch({ variables: list })
              }"
            />
            <button
              type="button"
              class="text-muted hover:text-[#F04438]"
              @click="patch({ variables: (data.variables || []).filter((_: any, i: number) => i !== idx) })"
            >
              <LaIcon name="trash" :size="13" />
            </button>
          </div>
          <NButton size="small" dashed block @click="addAggVar">+ 添加聚合变量</NButton>
        </div>
      </template>

      <!-- VARIABLE -->
      <template v-else-if="nodeType === 'variable'">
        <div>
          <div class="font-semibold text-ink-2 mb-1">目标变量名</div>
          <NInput :value="data.name" placeholder="例如：user_intent" @update:value="(v: string) => patch({ name: v })" />
        </div>
        <div>
          <div class="flex items-center justify-between mb-1">
            <span class="font-semibold text-ink-2">赋值表达式</span>
            <NDropdown :options="varOptions" trigger="click" @select="(v: string) => appendVar('value', v)">
              <NButton size="tiny" quaternary>变量</NButton>
            </NDropdown>
          </div>
          <NInput :value="data.value" type="textarea" :rows="3" @update:value="(v: string) => patch({ value: v })" />
        </div>
      </template>

      <!-- ANSWER -->
      <template v-else-if="nodeType === 'answer'">
        <div>
          <div class="flex items-center justify-between mb-1.5">
            <span class="font-semibold text-ink-2">回复内容</span>
            <NDropdown :options="varOptions" trigger="click" @select="(v: string) => appendVar('answer', v)">
              <NButton size="tiny" quaternary>
                <template #icon><LaIcon name="variable" :size="12" /></template>
                插入变量
              </NButton>
            </NDropdown>
          </div>
          <NInput
            :value="data.answer"
            type="textarea"
            :rows="6"
            placeholder="例如：{{llm_1.text}}"
            @update:value="(v: string) => patch({ answer: v })"
          />
        </div>
      </template>

      <!-- END -->
      <template v-else-if="nodeType === 'end'">
        <div class="flex items-center justify-between">
          <span class="font-semibold text-ink-2">输出变量</span>
          <NButton size="tiny" quaternary @click="addEndOutput">
            <template #icon><LaIcon name="plus" :size="12" /></template>
            添加输出
          </NButton>
        </div>
        <div v-if="!(data.outputs || []).length" class="text-[12px] text-muted bg-subtle rounded-[8px] p-3">
          未定义结构化输出变量时，默认返回上游回答文本。
        </div>
        <div v-for="(out, i) in data.outputs || []" :key="i" class="flex items-center gap-1.5">
          <NInput
            :value="out.name"
            size="small"
            class="!w-[110px]"
            placeholder="字段名"
            @update:value="(v: string) => updateEndOutput(i, { name: v })"
          />
          <NSelect
            :value="out.value_selector"
            size="small"
            filterable
            tag
            placeholder="选择变量"
            :options="upstreamVars.map((u) => ({ label: u.label, value: u.value }))"
            @update:value="(v: string) => updateEndOutput(i, { value_selector: v })"
          />
          <button
            type="button"
            class="text-muted hover:text-[#F04438]"
            @click="patch({ outputs: (data.outputs || []).filter((_: any, j: number) => j !== i) })"
          >
            <LaIcon name="trash" :size="13" />
          </button>
        </div>
      </template>

      <!-- Dify 风格底部：下一步 (Next Step) -->
      <div v-if="nodeType !== 'end' && nodeType !== 'answer'" class="pt-4 border-t border-line">
        <div class="text-[11.5px] font-semibold text-muted mb-2">下一步</div>
        <div class="space-y-1.5">
          <button
            v-for="nxt in nextNodes"
            :key="nxt.id"
            type="button"
            class="w-full flex items-center gap-2 px-2.5 py-2 rounded-[8px] border border-line bg-subtle/50 hover:border-primary/40 text-left"
            @click="emit('select-node', nxt.id)"
          >
            <BlockIcon :type="nxt.type" size="sm" />
            <span class="text-[12.5px] font-medium text-ink truncate flex-1">{{ nxt.title }}</span>
            <span v-if="nxt.handle" class="text-[10px] px-1.5 py-0.5 rounded bg-inset text-muted">{{ nxt.handle }}</span>
          </button>

          <NPopover v-model:show="nextAddOpen" trigger="click" placement="top-start" :show-arrow="false" style="padding: 0">
            <template #trigger>
              <NButton size="small" dashed block>
                <template #icon><LaIcon name="plus" :size="12" /></template>
                选择下一个节点
              </NButton>
            </template>
            <BlockSelectorPopover
              :definitions="definitions"
              :mode="mode"
              exclude-start
              @select="(def) => { nextAddOpen = false; emit('append-next', def) }"
            />
          </NPopover>
        </div>
      </div>
    </div>

    <!-- 上次运行 Tab -->
    <div v-else class="flex-1 overflow-y-auto p-4 space-y-3 text-[12px]">
      <div v-if="!lastRun" class="py-12 text-center text-muted">
        暂无运行记录，请点击右上角「运行此节点」或运行完整工作流。
      </div>
      <template v-else>
        <div class="flex items-center justify-between p-3 rounded-[10px] bg-subtle border border-line">
          <span
            class="text-[12px] font-semibold"
            :style="{ color: lastRun.status === 'failed' ? 'var(--la-error-text)' : 'var(--la-success-text)' }"
          >
            {{ lastRun.status === 'failed' ? '执行失败' : '执行成功' }}
          </span>
          <span class="text-muted font-mono">{{ lastRun.duration_ms ?? 0 }} ms</span>
        </div>
        <div v-if="lastRun.error" class="p-3 rounded-[10px] text-[12px]" style="background: var(--la-error-bg); color: var(--la-error-text)">
          {{ lastRun.error }}
        </div>
        <div v-if="lastRun.inputs">
          <div class="text-[11.5px] font-semibold text-muted mb-1">输入 (INPUT)</div>
          <pre class="p-3 rounded-[10px] bg-subtle border border-line font-mono text-[11.5px] text-ink overflow-x-auto m-0">{{ JSON.stringify(lastRun.inputs, null, 2) }}</pre>
        </div>
        <div>
          <div class="text-[11.5px] font-semibold text-muted mb-1">输出 (OUTPUT)</div>
          <pre class="p-3 rounded-[10px] bg-subtle border border-line font-mono text-[11.5px] text-ink overflow-x-auto m-0">{{ JSON.stringify(lastRun.outputs || {}, null, 2) }}</pre>
        </div>
      </template>
    </div>
  </div>
</template>
