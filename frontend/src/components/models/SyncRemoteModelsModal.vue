<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NButton, NCheckbox, NInput, NSelect, NSpin, NTag, useMessage } from 'naive-ui'
import VModal from '@/components/common/VModal/index.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import { modelApi } from '@/api/knowledge'
import type { ModelProvider, ModelType } from '@/types'

const props = defineProps<{
  show: boolean
  provider: ModelProvider | null
}>()

const emit = defineEmits<{
  'update:show': [value: boolean]
  saved: []
}>()

interface RemoteModelRow {
  model_name: string
  model_type: ModelType
  exists: boolean
  checked: boolean
}

const message = useMessage()
const loading = ref(false)
const saving = ref(false)
const errorMsg = ref('')
const keyword = ref('')
const rows = ref<RemoteModelRow[]>([])

const TYPE_OPTIONS = [
  { label: 'LLM', value: 'llm' },
  { label: 'Embedding', value: 'embedding' },
  { label: 'Rerank', value: 'rerank' },
  { label: 'Speech2Text', value: 'speech2text' },
  { label: 'TTS', value: 'tts' },
]

function inferModelType(name: string): ModelType {
  const n = name.toLowerCase()
  if (n.includes('rerank')) return 'rerank'
  if (n.includes('embed') || n.includes('bge-m3') || n.includes('text-embedding')) return 'embedding'
  if (n.includes('whisper') || n.includes('asr') || n.includes('stt')) return 'speech2text'
  if (n.includes('tts') || n.includes('cosyvoice') || n.includes('fish-speech')) return 'tts'
  return 'llm'
}

async function fetchRemote() {
  if (!props.provider) return
  loading.value = true
  errorMsg.value = ''
  rows.value = []
  try {
    const res = await modelApi.test({ provider_id: props.provider.id })
    if (!res.ok) {
      errorMsg.value = res.message || '连接上游模型接口失败'
      return
    }
    const existing = new Set((props.provider.configs || []).map((c) => c.model_name))
    rows.value = (res.models || []).map((id) => ({
      model_name: id,
      model_type: inferModelType(id),
      exists: existing.has(id),
      checked: false,
    }))
    if (!rows.value.length) {
      errorMsg.value = '上游接口连接成功，但 /models 未返回模型列表，请使用「添加模型」手动录入。'
    }
  } catch (e: any) {
    errorMsg.value = e?.message || '拉取远端模型列表失败'
  } finally {
    loading.value = false
  }
}

watch(
  () => [props.show, props.provider?.id] as const,
  ([visible]) => {
    if (visible) {
      keyword.value = ''
      fetchRemote()
    }
  },
)

const filteredRows = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  if (!q) return rows.value
  return rows.value.filter((r) => r.model_name.toLowerCase().includes(q))
})

const selectableVisible = computed(() => filteredRows.value.filter((r) => !r.exists))
const selectedRows = computed(() => rows.value.filter((r) => !r.exists && r.checked))
const allVisibleSelected = computed(
  () =>
    selectableVisible.value.length > 0 &&
    selectableVisible.value.every((r) => r.checked),
)

function toggleAllVisible(checked: boolean) {
  for (const r of selectableVisible.value) {
    r.checked = checked
  }
}

async function handleImport() {
  if (!props.provider || !selectedRows.value.length) return
  saving.value = true
  try {
    const res = await modelApi.batchCreateConfigs(
      props.provider.id,
      selectedRows.value.map((r) => ({
        model_name: r.model_name,
        display_name: r.model_name,
        model_type: r.model_type,
        mode: r.model_type === 'llm' ? 'chat' : '',
        context_window: r.model_type === 'llm' ? 32768 : 8192,
        max_tokens: 4096,
        supports_streaming: r.model_type === 'llm',
        supports_tool_call: r.model_type === 'llm',
        features: r.model_type === 'llm' ? ['tool-call'] : [],
      })),
    )
    message.success(`成功导入 ${res.created.length} 个模型`)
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
    title="同步远端模型"
    :subtitle="provider ? `从 ${provider.name} (/models) 批量导入` : undefined"
    :width="620"
    :loading="saving"
    @update:show="emit('update:show', $event)"
  >
    <div v-if="loading" class="py-12 flex flex-col items-center gap-3">
      <NSpin />
      <span class="text-[12.5px] text-muted">正在连接上游获取模型目录…</span>
    </div>

    <div v-else-if="errorMsg" class="py-6 text-center space-y-3">
      <div
        class="inline-flex items-center gap-2 rounded-[8px] border px-3 py-2 text-[12.5px]"
        style="background: var(--la-warning-bg); border-color: var(--la-warning-border); color: var(--la-warning-text)"
      >
        <LaIcon name="alertFill" :size="15" />
        <span>{{ errorMsg }}</span>
      </div>
      <div>
        <NButton size="small" @click="fetchRemote">重新拉取</NButton>
      </div>
    </div>

    <div v-else class="space-y-3">
      <div class="flex items-center gap-2">
        <NInput v-model:value="keyword" placeholder="搜索远端模型名称…" clearable class="flex-1">
          <template #prefix><LaIcon name="search" :size="14" class="text-muted" /></template>
        </NInput>
        <NButton size="small" :disabled="!selectableVisible.length" @click="toggleAllVisible(!allVisibleSelected)">
          {{ allVisibleSelected ? '取消全选' : '全选可用' }}
        </NButton>
        <NButton size="small" @click="fetchRemote">
          <template #icon><LaIcon name="refresh" :size="13" /></template>
        </NButton>
      </div>

      <div class="max-h-[340px] overflow-y-auto rounded-[8px] border border-line divide-y divide-[var(--la-border-subtle)]">
        <div
          v-if="!filteredRows.length"
          class="py-8 text-center text-[12.5px] text-muted"
        >
          没有匹配的模型
        </div>
        <div
          v-for="row in filteredRows"
          :key="row.model_name"
          class="flex items-center gap-2.5 px-3 py-2 text-[12.5px] transition-colors"
          :class="row.exists ? 'opacity-60' : 'hover:bg-[var(--la-row-hover)]'"
        >
          <NCheckbox
            :checked="row.exists || row.checked"
            :disabled="row.exists"
            @update:checked="(v) => (row.checked = v)"
          />
          <span class="min-w-0 flex-1 font-mono text-ink truncate" :title="row.model_name">
            {{ row.model_name }}
          </span>
          <NTag v-if="row.exists" :bordered="false" size="small">已添加</NTag>
          <NSelect
            v-else
            v-model:value="row.model_type"
            :options="TYPE_OPTIONS"
            size="tiny"
            class="w-[126px] shrink-0"
          />
        </div>
      </div>

      <div class="flex items-center justify-between text-[12px] text-muted">
        <span>共发现 {{ rows.length }} 个模型，已选 {{ selectedRows.length }} 个待导入</span>
        <span>已根据模型名称自动推断类型，可按需调整</span>
      </div>
    </div>

    <template #footer>
      <NButton :disabled="saving" @click="emit('update:show', false)">取消</NButton>
      <NButton
        type="primary"
        :disabled="!selectedRows.length"
        :loading="saving"
        @click="handleImport"
      >
        导入所选 ({{ selectedRows.length }})
      </NButton>
    </template>
  </VModal>
</template>
