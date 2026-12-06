<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import { Handle, Position } from '@vue-flow/core'
import { NPopover } from 'naive-ui'
import BlockIcon from './BlockIcon.vue'
import BlockSelectorPopover from './BlockSelectorPopover.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import type { Dataset, ModelConfig, NodeDefinition, WorkflowMode } from '@/types'

const props = defineProps<{
  id: string
  data: Record<string, any>
  selected?: boolean
  type: string
}>()

const ctx = inject<{
  definitions: { value: NodeDefinition[] }
  models: { value: ModelConfig[] }
  datasets: { value: Dataset[] }
  mode: { value: WorkflowMode }
  appendNodeAfter: (sourceNodeId: string, sourceHandle: string | null, def: NodeDefinition) => void
  duplicateNodeById: (id: string) => void
  removeNodeById: (id: string) => void
  runSingleNodeById: (id: string) => void
}>('la-workflow-ctx')

const nodeType = computed(() => (props.data.__nodeType as string) || props.type)
const status = computed(() => props.data.__status as string | undefined)
const durationMs = computed(() => props.data.__durationMs as number | undefined)
const label = computed(() => props.data.title || props.data.__label || nodeType.value)
const addMenuOpen = ref(false)
const branchAddOpen = ref<Record<string, boolean>>({})

const hasInput = computed(() => nodeType.value !== 'start')
const isEndLike = computed(() => nodeType.value === 'end' || nodeType.value === 'answer')
const isCondition = computed(() => nodeType.value === 'condition')
const isClassifier = computed(() => nodeType.value === 'question_classifier')
const hasMultiBranch = computed(() => isCondition.value || isClassifier.value)

const modelName = computed(() => {
  const id = props.data.model_config_id
  if (!id) return '系统默认模型'
  return ctx?.models.value.find((m) => m.id === id)?.display_name || '已配置模型'
})

const boundDatasets = computed(() => {
  const ids: string[] = props.data.dataset_ids || []
  return ids.map((id) => ctx?.datasets.value.find((d) => d.id === id)?.name || id.slice(0, 8))
})

const conditionBranches = computed(() => {
  const cases = props.data.cases
  if (Array.isArray(cases) && cases.length) {
    return [
      ...cases.map((c: any, idx: number) => ({
        id: String(c.id || (idx === 0 ? 'true' : `case_${idx + 1}`)),
        tag: idx === 0 ? 'IF' : 'ELIF',
        summary: c.conditions?.[0]?.variable
          ? `${c.conditions[0].variable} ${c.conditions[0].operator || 'eq'} ${c.conditions[0].value ?? ''}`
          : `${c.conditions?.length || 0} 条条件`,
      })),
      { id: 'false', tag: 'ELSE', summary: '其余情况' },
    ]
  }
  return [
    {
      id: 'true',
      tag: 'IF',
      summary: props.data.left ? `${props.data.left} ${props.data.operator || 'eq'} ${props.data.right || ''}` : '条件为真',
    },
    { id: 'false', tag: 'ELSE', summary: '条件为假' },
  ]
})

const classifierBranches = computed(() => {
  const list = props.data.classes
  if (Array.isArray(list) && list.length) {
    return list.map((c: any, idx: number) => ({
      id: String(c.id || `class_${idx + 1}`),
      tag: `分类 ${idx + 1}`,
      summary: c.name || `分类 ${idx + 1}`,
    }))
  }
  return [
    { id: 'class_1', tag: '分类 1', summary: '未配置分类' },
    { id: 'class_2', tag: '分类 2', summary: '未配置分类' },
  ]
})

const borderClass = computed(() => {
  if (status.value === 'running') return 'border-[#2970FF] ring-2 ring-[#2970FF]/20'
  if (status.value === 'succeeded') return 'border-[#16B364] ring-2 ring-[#16B364]/15'
  if (status.value === 'failed') return 'border-[#F04438] ring-2 ring-[#F04438]/15'
  if (props.selected) return 'border-[#2970FF] ring-2 ring-[#2970FF]/20 shadow-md'
  return 'border-line hover:border-primary/40 hover:shadow-md'
})

function onAppend(handleId: string | null, def: NodeDefinition) {
  addMenuOpen.value = false
  if (handleId) branchAddOpen.value[handleId] = false
  ctx?.appendNodeAfter(props.id, handleId, def)
}
</script>

<template>
  <div class="group/node relative">
    <!-- 顶部悬停快捷操作栏（参考 Dify NodeControl） -->
    <div
      v-if="nodeType !== 'start'"
      class="nodrag absolute -top-8 right-0 z-20 hidden group-hover/node:flex items-center gap-0.5 px-1 py-0.5 rounded-[8px] bg-elevated border border-line shadow-md"
    >
      <button
        type="button"
        class="w-6 h-6 rounded-[6px] flex items-center justify-center text-muted hover:text-primary hover:bg-inset"
        title="单步运行此节点"
        @click.stop="ctx?.runSingleNodeById(id)"
      >
        <LaIcon name="play" :size="12" />
      </button>
      <button
        type="button"
        class="w-6 h-6 rounded-[6px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
        title="复制节点"
        @click.stop="ctx?.duplicateNodeById(id)"
      >
        <LaIcon name="copy" :size="12" />
      </button>
      <button
        type="button"
        class="w-6 h-6 rounded-[6px] flex items-center justify-center text-muted hover:text-[#F04438] hover:bg-inset"
        title="删除节点"
        @click.stop="ctx?.removeNodeById(id)"
      >
        <LaIcon name="trash" :size="12" />
      </button>
    </div>

    <!-- Dify 240px 圆角节点主体 -->
    <div
      class="relative w-[244px] rounded-[15px] bg-elevated border shadow-xs transition-[border-color,box-shadow] duration-150 pb-2"
      :class="borderClass"
    >
      <!-- 左侧入口 Handle -->
      <Handle
        v-if="hasInput"
        type="target"
        :position="Position.Left"
        class="!top-[22px] !-left-[5px] !w-[10px] !h-[10px] !bg-[#2970FF] !border-2 !border-elevated"
      />

      <!-- 节点头部 -->
      <div class="flex items-center gap-2 px-3 pt-2.5 pb-1.5">
        <BlockIcon :type="nodeType" size="md" />
        <div class="text-[13px] font-semibold text-ink truncate flex-1 tracking-tight">{{ label }}</div>

        <!-- 状态徽标 -->
        <span
          v-if="status === 'running'"
          class="w-2 h-2 rounded-full bg-[#2970FF] shrink-0"
          style="animation: la-pulse-dot 1.1s ease-in-out infinite"
        />
        <span
          v-else-if="status === 'succeeded'"
          class="inline-flex items-center gap-0.5 text-[10.5px] font-medium px-1.5 py-0.5 rounded-full shrink-0"
          style="background: var(--la-success-bg); color: var(--la-success-text)"
        >
          <LaIcon name="check" :size="10" />
          <span v-if="durationMs !== undefined">{{ durationMs }}ms</span>
        </span>
        <span
          v-else-if="status === 'failed'"
          class="w-4 h-4 rounded-full flex items-center justify-center shrink-0"
          style="background: var(--la-error-bg); color: var(--la-error-text)"
        >
          <LaIcon name="close" :size="10" />
        </span>
      </div>

      <!-- 内联内容预览区（1:1 Dify 节点内嵌胶囊） -->
      <div class="px-3 space-y-1.5 text-[11.5px]">
        <!-- START -->
        <template v-if="nodeType === 'start'">
          <div
            v-if="ctx?.mode.value === 'chatflow'"
            class="flex items-center justify-between px-2 py-1 rounded-[6px] bg-subtle border border-line/60"
          >
            <span class="font-mono text-primary text-[11px]">{x} sys.query</span>
            <span class="text-[10px] text-muted">系统</span>
          </div>
          <div
            v-for="(p, idx) in (data.params || []).slice(0, 4)"
            :key="idx"
            class="flex items-center justify-between px-2 py-1 rounded-[6px] bg-subtle border border-line/60"
          >
            <span class="font-mono text-ink-2 text-[11px] truncate">{x} {{ p.name || 'param' }}</span>
            <span class="text-[10px] text-muted shrink-0">{{ p.type }}</span>
          </div>
        </template>

        <!-- LLM -->
        <template v-else-if="nodeType === 'llm'">
          <div class="flex items-center justify-between px-2 py-1 rounded-[6px] bg-subtle border border-line/60">
            <span class="flex items-center gap-1.5 text-ink-2 truncate">
              <LaIcon name="cpu" :size="11" class="text-primary shrink-0" />
              <span class="truncate">{{ modelName }}</span>
            </span>
            <span
              v-if="data.memory_enabled"
              class="text-[10px] px-1 rounded bg-primary/10 text-primary shrink-0"
            >
              记忆
            </span>
          </div>
        </template>

        <!-- KNOWLEDGE -->
        <template v-else-if="nodeType === 'knowledge'">
          <div v-if="boundDatasets.length" class="space-y-1">
            <div
              v-for="(dsName, i) in boundDatasets.slice(0, 3)"
              :key="i"
              class="flex items-center gap-1.5 px-2 py-1 rounded-[6px] bg-subtle border border-line/60 text-ink-2 truncate"
            >
              <LaIcon name="book" :size="11" class="text-[#F79009] shrink-0" />
              <span class="truncate">{{ dsName }}</span>
            </div>
          </div>
          <div v-else class="px-2 py-1 rounded-[6px] bg-subtle text-muted">未绑定知识库</div>
        </template>

        <!-- HTTP -->
        <template v-else-if="nodeType === 'http'">
          <div class="flex items-center gap-1.5 px-2 py-1 rounded-[6px] bg-subtle border border-line/60">
            <span class="text-[10px] font-bold px-1 py-0.5 rounded bg-[#875BF7]/15 text-[#875BF7] shrink-0">
              {{ data.method || 'GET' }}
            </span>
            <span class="font-mono text-[11px] text-ink-2 truncate">{{ data.url || '未填写 URL' }}</span>
          </div>
        </template>

        <!-- CODE / TEMPLATE / VARIABLE / AGGREGATOR / ANSWER / END -->
        <template v-else-if="nodeType === 'code'">
          <div class="px-2 py-1 rounded-[6px] bg-subtle border border-line/60 font-mono text-[11px] text-ink-2 truncate">
            {{ data.expression || '配置表达式...' }}
          </div>
        </template>

        <template v-else-if="nodeType === 'template'">
          <div class="px-2 py-1 rounded-[6px] bg-subtle border border-line/60 text-ink-2 truncate">
            {{ data.template || '配置文本模板...' }}
          </div>
        </template>

        <template v-else-if="nodeType === 'variable_aggregator'">
          <div class="px-2 py-1 rounded-[6px] bg-subtle border border-line/60 text-ink-2">
            聚合 {{ (data.variables || []).length }} 个变量
          </div>
        </template>

        <template v-else-if="nodeType === 'variable'">
          <div class="px-2 py-1 rounded-[6px] bg-subtle border border-line/60 font-mono text-[11px] text-ink-2 truncate">
            {{ data.name || 'var' }} = {{ data.value || '...' }}
          </div>
        </template>

        <template v-else-if="nodeType === 'answer'">
          <div class="px-2 py-1 rounded-[6px] bg-subtle border border-line/60 text-ink-2 line-clamp-2">
            {{ data.answer || '配置回复内容...' }}
          </div>
        </template>

        <template v-else-if="nodeType === 'end'">
          <div v-if="(data.outputs || []).length" class="space-y-1">
            <div
              v-for="(out, i) in (data.outputs || []).slice(0, 3)"
              :key="i"
              class="flex items-center justify-between px-2 py-1 rounded-[6px] bg-subtle border border-line/60"
            >
              <span class="font-mono text-ink text-[11px]">{{ out.name || 'out' }}</span>
              <span class="font-mono text-primary text-[10.5px] truncate max-w-[120px]">{{ out.value_selector }}</span>
            </div>
          </div>
          <div v-else class="px-2 py-1 rounded-[6px] bg-subtle text-muted">输出工作流结果</div>
        </template>

        <!-- CONDITION / QUESTION_CLASSIFIER 多分支行 + 独立 Handle -->
        <template v-if="hasMultiBranch">
          <div class="space-y-1.5 pt-0.5">
            <div
              v-for="b in isCondition ? conditionBranches : classifierBranches"
              :key="b.id"
              class="relative flex items-center justify-between px-2 py-1.5 rounded-[7px] bg-subtle border border-line/70"
            >
              <span class="text-[10.5px] font-semibold text-primary shrink-0 mr-1.5">{{ b.tag }}</span>
              <span class="text-[11px] text-ink-2 truncate flex-1 text-right pr-2">{{ b.summary }}</span>

              <Handle
                :id="b.id"
                type="source"
                :position="Position.Right"
                class="!-right-[17px] !w-[10px] !h-[10px] !bg-[#2970FF] !border-2 !border-elevated"
              />
              <NPopover
                v-model:show="branchAddOpen[b.id]"
                trigger="click"
                placement="right-start"
                :show-arrow="false"
                style="padding: 0"
              >
                <template #trigger>
                  <button
                    type="button"
                    class="nodrag absolute -right-[25px] top-1/2 -translate-y-1/2 z-10 w-[16px] h-[16px] rounded-full bg-[#2970FF] text-white hidden group-hover/node:flex items-center justify-center shadow-sm hover:scale-110 transition-transform duration-150"
                    title="在此分支后添加节点"
                    @click.stop
                  >
                    <LaIcon name="plus" :size="10" />
                  </button>
                </template>
                <BlockSelectorPopover
                  v-if="ctx"
                  :definitions="ctx.definitions.value"
                  :mode="ctx.mode.value"
                  exclude-start
                  @select="(def) => onAppend(b.id, def)"
                />
              </NPopover>
            </div>
          </div>
        </template>

        <!-- 节点描述 -->
        <div v-if="data.desc" class="text-[11px] text-muted line-clamp-2 pt-0.5 leading-[1.4]">
          {{ data.desc }}
        </div>
      </div>

      <!-- 单出口 Handle + 悬停快捷 '+' 添加下游节点 -->
      <template v-if="!hasMultiBranch && !isEndLike">
        <Handle
          type="source"
          :position="Position.Right"
          class="!top-[22px] !-right-[5px] !w-[10px] !h-[10px] !bg-[#2970FF] !border-2 !border-elevated"
        />
        <NPopover
          v-model:show="addMenuOpen"
          trigger="click"
          placement="right-start"
          :show-arrow="false"
          style="padding: 0"
        >
          <template #trigger>
            <button
              type="button"
              class="nodrag absolute top-[14px] -right-[13px] z-10 w-[18px] h-[18px] rounded-full bg-[#2970FF] text-white hidden group-hover/node:flex items-center justify-center shadow-md hover:scale-110 transition-transform duration-150"
              title="添加下游节点"
              @click.stop
            >
              <LaIcon name="plus" :size="11" />
            </button>
          </template>
          <BlockSelectorPopover
            v-if="ctx"
            :definitions="ctx.definitions.value"
            :mode="ctx.mode.value"
            exclude-start
            @select="(def) => onAppend(null, def)"
          />
        </NPopover>
      </template>
    </div>
  </div>
</template>
