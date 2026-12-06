<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { NButton, NSelect, NTooltip, useDialog, useMessage, type SelectGroupOption, type SelectOption } from 'naive-ui'
import VModal from '@/components/common/VModal/index.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import { modelApi } from '@/api/knowledge'
import type { DefaultModelsMap, ModelProvider, ModelType } from '@/types'

const props = defineProps<{
  show: boolean
  providers: ModelProvider[]
  defaultModels: DefaultModelsMap
}>()

const emit = defineEmits<{
  'update:show': [value: boolean]
  saved: [data: DefaultModelsMap]
}>()

const message = useMessage()
const dialog = useDialog()
const saving = ref(false)

interface SlotMeta {
  type: ModelType
  label: string
  tip: string
  placeholder: string
}

const SLOTS: SlotMeta[] = [
  {
    type: 'llm',
    label: '系统推理模型',
    tip: '设置创建工作流和应用时默认选用的推理模型；当节点未单独指定模型时将自动回退至该模型。',
    placeholder: '选择默认推理模型 (LLM)',
  },
  {
    type: 'embedding',
    label: 'Embedding 模型',
    tip: '设置知识库文档向量化与语义检索的默认 Embedding 模型。切换已有知识库的模型可能导致向量维度不一致。',
    placeholder: '选择默认 Embedding 模型',
  },
  {
    type: 'rerank',
    label: 'Rerank 模型',
    tip: '重排序模型将根据候选片段与用户问题的语义匹配度二次精排，显著提升混合检索召回质量。',
    placeholder: '选择默认 Rerank 模型（可选）',
  },
  {
    type: 'speech2text',
    label: '语音转文本模型',
    tip: '设置语音输入转写为文本时默认使用的模型（如 whisper-1）。',
    placeholder: '选择默认语音转文本模型（可选）',
  },
  {
    type: 'tts',
    label: '文本转语音模型',
    tip: '设置将文本回复合成为语音输出时默认使用的 TTS 模型（如 tts-1）。',
    placeholder: '选择默认 TTS 模型（可选）',
  },
]

const draft = reactive<Record<ModelType, string | null>>({
  llm: null,
  embedding: null,
  rerank: null,
  speech2text: null,
  tts: null,
})

watch(
  () => [props.show, props.defaultModels] as const,
  ([visible]) => {
    if (!visible) return
    for (const s of SLOTS) {
      draft[s.type] = props.defaultModels[s.type]?.id ?? null
    }
  },
  { immediate: true },
)

function buildOptionsForType(modelType: ModelType): (SelectGroupOption | SelectOption)[] {
  const groups: SelectGroupOption[] = []
  for (const p of props.providers) {
    if (!p.enabled) continue
    const matched = (p.configs || []).filter((c) => c.enabled && c.model_type === modelType)
    if (!matched.length) continue
    groups.push({
      type: 'group',
      key: p.id,
      label: p.name,
      children: matched.map((c) => ({
        value: c.id,
        label:
          c.display_name && c.display_name !== c.model_name
            ? `${c.display_name} (${c.model_name})`
            : c.model_name,
      })),
    })
  }
  return groups
}

const optionsByType = computed<Record<ModelType, (SelectGroupOption | SelectOption)[]>>(() => ({
  llm: buildOptionsForType('llm'),
  embedding: buildOptionsForType('embedding'),
  rerank: buildOptionsForType('rerank'),
  speech2text: buildOptionsForType('speech2text'),
  tts: buildOptionsForType('tts'),
}))

function onSlotChange(slot: SlotMeta, nextVal: string | null) {
  const prevSaved = props.defaultModels[slot.type]?.id ?? null
  const currentVal = draft[slot.type]

  // 若用户将已配置的默认模型清空，按 Dify 习惯弹出二次确认
  if (nextVal === null && prevSaved !== null && currentVal !== null) {
    dialog.warning({
      title: `清空${slot.label}？`,
      content: '此更改将在点击「保存」后生效。清空后，依赖默认模型的工作流节点或知识库任务可能无法正常运行。',
      positiveText: '确认清空',
      negativeText: '取消',
      onPositiveClick: () => {
        draft[slot.type] = null
      },
      onNegativeClick: () => {
        draft[slot.type] = currentVal
      },
    })
    return
  }
  draft[slot.type] = nextVal
}

async function handleSave() {
  saving.value = true
  try {
    const res = await modelApi.saveDefaultModels(
      SLOTS.map((s) => ({ model_type: s.type, model_config_id: draft[s.type] })),
    )
    message.success('默认模型设置已保存')
    emit('saved', res)
    emit('update:show', false)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <VModal
    :show="show"
    title="默认模型设置"
    subtitle="当未配置特定模型时，设置整个工作空间默认使用的模型"
    :width="540"
    :loading="saving"
    @update:show="emit('update:show', $event)"
  >
    <div class="space-y-4">
      <div v-for="slot in SLOTS" :key="slot.type" class="space-y-1.5">
        <div class="flex items-center gap-1.5">
          <span class="text-[13px] font-medium text-ink">{{ slot.label }}</span>
          <NTooltip placement="top" :style="{ maxWidth: '300px' }">
            <template #trigger>
              <span class="inline-flex items-center text-muted cursor-help hover:text-ink transition-colors">
                <LaIcon name="help" :size="14" />
              </span>
            </template>
            {{ slot.tip }}
          </NTooltip>
        </div>

        <NSelect
          :value="draft[slot.type]"
          :options="optionsByType[slot.type]"
          :placeholder="optionsByType[slot.type].length ? slot.placeholder : `暂无已启用的 ${slot.type.toUpperCase()} 模型`"
          filterable
          clearable
          @update:value="(v) => onSlotChange(slot, v)"
        />
      </div>
    </div>

    <template #footer>
      <NButton :disabled="saving" @click="emit('update:show', false)">取消</NButton>
      <NButton type="primary" :loading="saving" @click="handleSave">保存</NButton>
    </template>
  </VModal>
</template>
