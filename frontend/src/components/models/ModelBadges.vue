<script setup lang="ts">
import { computed } from 'vue'
import { NTooltip } from 'naive-ui'
import LaIcon from '@/components/common/LaIcon.vue'
import type { ModelConfig, ModelType } from '@/types'

const props = withDefaults(
  defineProps<{
    model?: ModelConfig
    modelTypes?: ModelType[]
    showModelType?: boolean
    showMode?: boolean
    showContext?: boolean
    showFeatures?: boolean
  }>(),
  {
    showModelType: true,
    showMode: true,
    showContext: true,
    showFeatures: true,
  },
)

const TYPE_LABEL_MAP: Record<string, string> = {
  llm: 'LLM',
  embedding: 'TEXT EMBEDDING',
  rerank: 'RERANK',
  speech2text: 'SPEECH2TEXT',
  tts: 'TTS',
}

const FEATURE_META: Record<string, { label: string; icon: string; tip: string }> = {
  'tool-call': { label: 'Tool Call', icon: 'tool', tip: '支持 Tool Call 函数调用' },
  vision: { label: 'Vision', icon: 'vision', tip: '支持 Vision 图像多模态输入' },
  reasoning: { label: 'Reasoning', icon: 'brain', tip: '支持深度推理思维链' },
  'structured-output': { label: 'JSON', icon: 'structured', tip: '支持结构化 JSON 输出' },
  streaming: { label: 'Stream', icon: 'zap', tip: '支持流式响应输出' },
}

function formatContext(tokens?: number): string {
  if (!tokens || tokens <= 0) return ''
  const exactMap: Record<number, string> = {
    32768: '32K',
    65536: '64K',
    131072: '128K',
    262144: '256K',
    524288: '512K',
    1048576: '1M',
    2097152: '2M',
  }
  if (exactMap[tokens]) return exactMap[tokens]
  if (tokens >= 1000000) return `${Math.round(tokens / 1000000)}M`
  if (tokens >= 1000) return `${Math.round(tokens / 1000)}K`
  return `${tokens}`
}

const resolvedFeatures = computed(() => {
  if (!props.model) return []
  const base = Array.isArray(props.model.features) ? [...props.model.features] : []
  if (props.model.model_type === 'llm' && props.model.supports_tool_call && !base.includes('tool-call')) {
    base.unshift('tool-call')
  }
  return base.filter((f) => Boolean(FEATURE_META[f]))
})
</script>

<template>
  <div class="inline-flex flex-wrap items-center gap-1">
    <!-- 仅渲染一组模型类型微章（用于供应商卡片头部） -->
    <template v-if="modelTypes?.length">
      <span v-for="t in modelTypes" :key="t" class="dify-model-badge">
        {{ TYPE_LABEL_MAP[t] || t.toUpperCase() }}
      </span>
    </template>

    <!-- 渲染单个模型行微章 -->
    <template v-else-if="model">
      <span v-if="showModelType && model.model_type" class="dify-model-badge">
        {{ TYPE_LABEL_MAP[model.model_type] || model.model_type.toUpperCase() }}
      </span>
      <span v-if="showMode && model.mode" class="dify-model-badge">
        {{ model.mode.toUpperCase() }}
      </span>
      <span v-if="showContext && model.context_window" class="dify-model-badge">
        {{ formatContext(model.context_window) }}
      </span>
      <template v-if="showFeatures">
        <NTooltip v-for="feat in resolvedFeatures" :key="feat" placement="top">
          <template #trigger>
            <span class="dify-model-badge dify-model-badge--feature">
              <LaIcon :name="FEATURE_META[feat].icon" :size="11" />
              <span>{{ FEATURE_META[feat].label }}</span>
            </span>
          </template>
          {{ FEATURE_META[feat].tip }}
        </NTooltip>
      </template>
    </template>
  </div>
</template>

<style scoped>
.dify-model-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 18px;
  padding: 0 5px;
  border-radius: 5px;
  border: 1px solid var(--la-border);
  background: var(--la-bg-subtle);
  color: var(--la-text-3);
  font-size: 10px;
  font-weight: 500;
  line-height: 1;
  letter-spacing: 0.02em;
  white-space: nowrap;
  user-select: none;
}

.dify-model-badge--feature {
  gap: 3px;
  cursor: help;
}
</style>
