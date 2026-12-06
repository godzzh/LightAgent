<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { NButton, NCheckbox, NInput, NInputNumber, NSelect, NSwitch, useMessage } from 'naive-ui'
import VModal from '@/components/common/VModal/index.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import ProviderIcon from './ProviderIcon.vue'
import { modelApi } from '@/api/knowledge'
import type { ModelConfig, ModelProvider, ModelType, ProviderPreset, RecommendedModel } from '@/types'

const props = defineProps<{
  show: boolean
  provider: ModelProvider | null
  preset?: ProviderPreset | null
  editingModel?: ModelConfig | null
}>()

const emit = defineEmits<{
  'update:show': [value: boolean]
  saved: []
}>()

const message = useMessage()
const saving = ref(false)

const MODEL_TYPES: { value: ModelType; label: string }[] = [
  { value: 'llm', label: 'LLM' },
  { value: 'embedding', label: 'Embedding' },
  { value: 'rerank', label: 'Rerank' },
  { value: 'speech2text', label: 'Speech2Text' },
  { value: 'tts', label: 'TTS' },
]

const MODE_OPTIONS = [
  { label: '对话模式 (Chat)', value: 'chat' },
  { label: '文本补全 (Completion)', value: 'completion' },
]

const FEATURE_OPTIONS = [
  { label: 'Tool Call（函数调用）', value: 'tool-call' },
  { label: 'Vision（图像视觉）', value: 'vision' },
  { label: 'Reasoning（深度推理）', value: 'reasoning' },
  { label: 'Structured Output（结构化输出）', value: 'structured-output' },
]

const isEdit = computed(() => Boolean(props.editingModel))
const recommended = computed(() => props.preset?.recommended_models || [])
const existingModelNames = computed(
  () => new Set((props.provider?.configs || []).map((c) => c.model_name)),
)

const form = reactive({
  model_type: 'llm' as ModelType,
  model_name: '',
  display_name: '',
  mode: 'chat',
  context_window: 32768,
  max_tokens: 4096,
  temperature: 0.7,
  top_p: 1.0,
  features: ['tool-call'] as string[],
  supports_streaming: true,
  is_default: false,
  enabled: true,
  remark: '',
})

watch(
  () => [props.show, props.editingModel, props.provider] as const,
  ([visible]) => {
    if (!visible) return
    if (props.editingModel) {
      form.model_type = props.editingModel.model_type
      form.model_name = props.editingModel.model_name
      form.display_name = props.editingModel.display_name
      form.mode = props.editingModel.mode || (props.editingModel.model_type === 'llm' ? 'chat' : '')
      form.context_window = props.editingModel.context_window
      form.max_tokens = props.editingModel.max_tokens
      form.temperature = props.editingModel.temperature
      form.top_p = props.editingModel.top_p
      form.features = [...(props.editingModel.features || [])]
      if (
        props.editingModel.model_type === 'llm' &&
        props.editingModel.supports_tool_call &&
        !form.features.includes('tool-call')
      ) {
        form.features.push('tool-call')
      }
      form.supports_streaming = props.editingModel.supports_streaming
      form.is_default = props.editingModel.is_default
      form.enabled = props.editingModel.enabled
      form.remark = props.editingModel.remark || ''
      return
    }
    const firstRec = recommended.value.find((r) => !existingModelNames.value.has(r.model_name))
    if (firstRec) {
      applyPreset(firstRec)
    } else {
      form.model_type = 'llm'
      form.model_name = ''
      form.display_name = ''
      form.mode = 'chat'
      form.context_window = 32768
      form.max_tokens = 4096
      form.temperature = 0.7
      form.top_p = 1.0
      form.features = ['tool-call']
      form.supports_streaming = true
      form.is_default = false
      form.enabled = true
      form.remark = ''
    }
  },
  { immediate: true },
)

function applyPreset(rec: RecommendedModel) {
  form.model_type = rec.model_type
  form.model_name = rec.model_name
  form.display_name = rec.display_name
  form.mode = rec.mode || (rec.model_type === 'llm' ? 'chat' : '')
  form.context_window = rec.context_window
  form.max_tokens = rec.max_tokens
  form.features = [...(rec.features || [])]
  form.supports_streaming = rec.supports_streaming ?? rec.model_type === 'llm'
}

function selectType(type: ModelType) {
  form.model_type = type
  if (type === 'llm') {
    if (!form.mode) form.mode = 'chat'
  } else {
    form.mode = ''
    form.features = []
    form.supports_streaming = false
  }
}

function toggleFeature(val: string, checked: boolean) {
  if (checked) {
    if (!form.features.includes(val)) form.features.push(val)
  } else {
    form.features = form.features.filter((f) => f !== val)
  }
}

async function handleSave() {
  if (!props.provider) return
  const modelName = form.model_name.trim()
  const displayName = (form.display_name || modelName).trim()
  if (!modelName) {
    message.warning('请填写模型标识（Model Name）')
    return
  }

  saving.value = true
  try {
    const payload = {
      display_name: displayName,
      model_name: modelName,
      model_type: form.model_type,
      mode: form.model_type === 'llm' ? form.mode || 'chat' : '',
      context_window: form.context_window,
      max_tokens: form.max_tokens,
      temperature: form.temperature,
      top_p: form.top_p,
      features: form.model_type === 'llm' ? [...form.features] : [],
      supports_streaming: form.model_type === 'llm' ? form.supports_streaming : false,
      supports_tool_call: form.model_type === 'llm' && form.features.includes('tool-call'),
      is_default: form.is_default,
      enabled: form.enabled,
      remark: form.remark.trim(),
    }

    if (props.editingModel) {
      await modelApi.updateConfig(props.editingModel.id, payload)
      message.success('模型配置已更新')
    } else {
      await modelApi.createConfig({ provider_id: props.provider.id, ...payload })
      message.success(`模型「${displayName}」已添加`)
    }
    emit('saved')
    emit('update:show', false)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <VModal
    :show="show"
    :title="isEdit ? '编辑模型配置' : '添加模型'"
    :subtitle="provider ? `所属供应商：${provider.name}` : undefined"
    :width="560"
    :loading="saving"
    @update:show="emit('update:show', $event)"
  >
    <div class="space-y-4">
      <!-- 新建且有推荐预设时，展示快速填充条 -->
      <div
        v-if="!isEdit && recommended.length"
        class="rounded-[8px] border border-line bg-subtle p-2.5 space-y-1.5"
      >
        <div class="flex items-center gap-1.5 text-[11.5px] font-medium text-muted">
          <ProviderIcon :provider-type="provider?.provider_type" :size="16" />
          <span>快捷填充 {{ provider?.name }} 预设模型：</span>
        </div>
        <div class="flex flex-wrap gap-1.5">
          <button
            v-for="rec in recommended"
            :key="rec.model_name"
            type="button"
            class="inline-flex items-center gap-1 rounded-[6px] border px-2 py-0.5 text-[11.5px] transition-colors"
            :class="
              form.model_name === rec.model_name
                ? 'border-[var(--la-primary)] bg-[var(--la-info-bg)] text-primary font-medium'
                : 'border-line bg-elevated text-ink hover:border-[var(--la-primary)]'
            "
            @click="applyPreset(rec)"
          >
            <span>{{ rec.model_name }}</span>
            <span v-if="existingModelNames.has(rec.model_name)" class="text-[10px] text-muted">
              (已添)
            </span>
          </button>
        </div>
      </div>

      <!-- 模型类型分段选择 -->
      <div>
        <div class="text-[12.5px] font-medium text-ink mb-1.5">模型类型</div>
        <div class="grid grid-cols-5 gap-1.5">
          <button
            v-for="t in MODEL_TYPES"
            :key="t.value"
            type="button"
            class="h-8 rounded-[6px] border text-[12px] font-medium transition-colors"
            :class="
              form.model_type === t.value
                ? 'border-[var(--la-primary)] bg-[var(--la-info-bg)] text-primary'
                : 'border-line bg-elevated text-muted hover:text-ink'
            "
            @click="selectType(t.value)"
          >
            {{ t.label }}
          </button>
        </div>
      </div>

      <div class="grid grid-cols-2 gap-3">
        <div>
          <div class="text-[12.5px] font-medium text-ink mb-1">
            模型名称 (Model ID) <span class="text-red-500">*</span>
          </div>
          <NInput
            v-model:value="form.model_name"
            placeholder="例如 deepseek-chat / gpt-4o"
            @update:value="(v) => !isEdit && !form.display_name && (form.display_name = v)"
          />
        </div>
        <div>
          <div class="text-[12.5px] font-medium text-ink mb-1">显示名称</div>
          <NInput v-model:value="form.display_name" placeholder="例如 DeepSeek-V3" />
        </div>
      </div>

      <!-- 上下文与对话模式 -->
      <div class="grid grid-cols-2 gap-3">
        <div>
          <div class="text-[12.5px] font-medium text-ink mb-1">模型上下文长度</div>
          <NInputNumber v-model:value="form.context_window" :min="512" :step="4096" class="w-full" />
        </div>
        <div v-if="form.model_type === 'llm'">
          <div class="text-[12.5px] font-medium text-ink mb-1">最大输出 Token</div>
          <NInputNumber v-model:value="form.max_tokens" :min="1" :max="262144" :step="1024" class="w-full" />
        </div>
      </div>

      <template v-if="form.model_type === 'llm'">
        <div class="grid grid-cols-3 gap-3">
          <div>
            <div class="text-[12.5px] font-medium text-ink mb-1">模型模式</div>
            <NSelect v-model:value="form.mode" :options="MODE_OPTIONS" />
          </div>
          <div>
            <div class="text-[12.5px] font-medium text-ink mb-1">默认温度 (Temperature)</div>
            <NInputNumber v-model:value="form.temperature" :min="0" :max="2" :step="0.1" class="w-full" />
          </div>
          <div>
            <div class="text-[12.5px] font-medium text-ink mb-1">默认 Top P</div>
            <NInputNumber v-model:value="form.top_p" :min="0" :max="1" :step="0.05" class="w-full" />
          </div>
        </div>

        <div>
          <div class="text-[12.5px] font-medium text-ink mb-1.5">模型能力标签</div>
          <div class="grid grid-cols-2 gap-2 rounded-[8px] border border-line bg-subtle p-2.5">
            <NCheckbox
              v-for="feat in FEATURE_OPTIONS"
              :key="feat.value"
              :checked="form.features.includes(feat.value)"
              @update:checked="(c) => toggleFeature(feat.value, c)"
            >
              <span class="text-[12px] text-ink">{{ feat.label }}</span>
            </NCheckbox>
          </div>
        </div>
      </template>

      <div class="flex items-center justify-between gap-6 pt-1 border-t border-line">
        <div v-if="form.model_type === 'llm'" class="flex items-center gap-2">
          <NSwitch v-model:value="form.supports_streaming" :round="false" size="small" />
          <span class="text-[12.5px] text-ink">支持流式输出</span>
        </div>
        <div class="flex items-center gap-2">
          <NSwitch v-model:value="form.is_default" :round="false" size="small" />
          <span class="text-[12.5px] text-ink">设为该类型默认模型</span>
        </div>
        <div class="flex items-center gap-2 ml-auto">
          <NSwitch v-model:value="form.enabled" :round="false" size="small" />
          <span class="text-[12.5px] text-ink">启用</span>
        </div>
      </div>
    </div>

    <template #footer>
      <NButton :disabled="saving" @click="emit('update:show', false)">取消</NButton>
      <NButton type="primary" :loading="saving" @click="handleSave">保存</NButton>
    </template>
  </VModal>
</template>
