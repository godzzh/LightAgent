<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { NButton, NInput, NSpin, NTooltip, useDialog, useMessage } from 'naive-ui'
import PageHeader from '@/components/common/PageHeader.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import ProviderIcon from '@/components/models/ProviderIcon.vue'
import ModelBadges from '@/components/models/ModelBadges.vue'
import ProviderCard from '@/components/models/ProviderCard.vue'
import SystemModelModal from '@/components/models/SystemModelModal.vue'
import ProviderCredentialModal from '@/components/models/ProviderCredentialModal.vue'
import ModelConfigModal from '@/components/models/ModelConfigModal.vue'
import SyncRemoteModelsModal from '@/components/models/SyncRemoteModelsModal.vue'
import { modelApi } from '@/api/knowledge'
import type {
  DefaultModelsMap,
  ModelConfig,
  ModelProvider,
  ModelType,
  ProviderPreset,
} from '@/types'

const message = useMessage()
const dialog = useDialog()

const loading = ref(true)
const providers = ref<ModelProvider[]>([])
const presets = ref<ProviderPreset[]>([])
const defaultModels = ref<DefaultModelsMap>({
  llm: null,
  embedding: null,
  rerank: null,
  speech2text: null,
  tts: null,
})

const searchText = ref('')
const typeFilter = ref<'all' | ModelType>('all')
const forceExpanded = ref<boolean | null>(null)
const testingProviderId = ref<string | null>(null)

// 弹窗状态
const showSystemModal = ref(false)
const showCredModal = ref(false)
const credModalProvider = ref<ModelProvider | null>(null)
const credModalPreset = ref<ProviderPreset | null>(null)
const credCustomMode = ref(false)

const showModelModal = ref(false)
const modelModalProvider = ref<ModelProvider | null>(null)
const editingModel = ref<ModelConfig | null>(null)

const showSyncModal = ref(false)
const syncProvider = ref<ModelProvider | null>(null)

const TYPE_FILTERS: { value: 'all' | ModelType; label: string }[] = [
  { value: 'all', label: '全部' },
  { value: 'llm', label: 'LLM' },
  { value: 'embedding', label: 'Embedding' },
  { value: 'rerank', label: 'Rerank' },
  { value: 'speech2text', label: 'Speech2Text' },
  { value: 'tts', label: 'TTS' },
]

const defaultModelIds = computed(() => {
  const ids = new Set<string>()
  Object.values(defaultModels.value).forEach((entry) => {
    if (entry?.id) ids.add(entry.id)
  })
  return ids
})

const configuredDefaultCount = computed(
  () => Object.values(defaultModels.value).filter(Boolean).length,
)
const showSystemWarning = computed(
  () => !loading.value && !defaultModels.value.llm && !defaultModels.value.embedding,
)

const filteredProviders = computed(() => {
  const q = searchText.value.trim().toLowerCase()
  const tf = typeFilter.value
  return providers.value.filter((p) => {
    const typeOk =
      tf === 'all' ||
      (p.supported_model_types || []).includes(tf) ||
      (p.configs || []).some((c) => c.model_type === tf)
    if (!typeOk) return false
    if (!q) return true
    if (
      p.name.toLowerCase().includes(q) ||
      p.provider_type.toLowerCase().includes(q) ||
      (p.description || '').toLowerCase().includes(q)
    ) {
      return true
    }
    return (p.configs || []).some(
      (c) => c.model_name.toLowerCase().includes(q) || c.display_name.toLowerCase().includes(q),
    )
  })
})

const unconfiguredPresets = computed(() => {
  const configuredTypes = new Set(providers.value.map((p) => p.provider_type))
  const q = searchText.value.trim().toLowerCase()
  const tf = typeFilter.value
  return presets.value.filter((preset) => {
    if (!preset.allow_multiple && configuredTypes.has(preset.type)) return false
    if (tf !== 'all' && !preset.supported_model_types.includes(tf)) return false
    if (!q) return true
    return (
      preset.name.toLowerCase().includes(q) ||
      preset.type.toLowerCase().includes(q) ||
      preset.description.toLowerCase().includes(q)
    )
  })
})

const presetForProvider = computed(() => {
  if (!modelModalProvider.value) return null
  return presets.value.find((p) => p.type === modelModalProvider.value?.provider_type) || null
})

async function refreshAll() {
  loading.value = providers.value.length === 0
  try {
    const [pList, presetList, dm] = await Promise.all([
      modelApi.providers(),
      presets.value.length ? Promise.resolve(presets.value) : modelApi.presets(),
      modelApi.defaultModels(),
    ])
    providers.value = pList
    presets.value = presetList
    defaultModels.value = dm
  } finally {
    loading.value = false
  }
}

function openPresetConfig(preset: ProviderPreset) {
  credModalProvider.value = null
  credModalPreset.value = preset
  credCustomMode.value = false
  showCredModal.value = true
}

function openCustomProvider() {
  credModalProvider.value = null
  credModalPreset.value = null
  credCustomMode.value = true
  showCredModal.value = true
}

function openEditProvider(p: ModelProvider) {
  credModalProvider.value = p
  credModalPreset.value = presets.value.find((item) => item.type === p.provider_type) || null
  credCustomMode.value = false
  showCredModal.value = true
}

async function handleTestProvider(p: ModelProvider) {
  testingProviderId.value = p.id
  try {
    const res = await modelApi.test({ provider_id: p.id })
    if (res.ok) {
      message.success(
        `${p.name} 连接正常${res.latency_ms !== undefined ? ` (${res.latency_ms}ms)` : ''}`,
      )
    } else {
      message.error(res.message || '连接测试失败')
    }
    await refreshAll()
  } catch (e: any) {
    message.error(e?.message || '连接测试失败')
    await refreshAll()
  } finally {
    testingProviderId.value = null
  }
}

async function handleToggleProvider(p: ModelProvider) {
  await modelApi.updateProvider(p.id, { enabled: !p.enabled })
  message.success(p.enabled ? `已禁用「${p.name}」` : `已启用「${p.name}」`)
  await refreshAll()
}

function handleDeleteProvider(p: ModelProvider) {
  dialog.warning({
    title: '删除模型供应商',
    content: `确认删除「${p.name}」？其下 ${p.configs?.length || 0} 个模型配置将一并移除，依赖该模型的工作流或知识库将无法继续调用。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      await modelApi.deleteProvider(p.id)
      message.success('供应商已移除')
      await refreshAll()
    },
  })
}

function openAddModel(p: ModelProvider) {
  modelModalProvider.value = p
  editingModel.value = null
  showModelModal.value = true
}

function openEditModel(p: ModelProvider, m: ModelConfig) {
  modelModalProvider.value = p
  editingModel.value = m
  showModelModal.value = true
}

function openSyncModels(p: ModelProvider) {
  syncProvider.value = p
  showSyncModal.value = true
}

async function handleToggleModel(m: ModelConfig) {
  await modelApi.updateConfig(m.id, { enabled: !m.enabled })
  await refreshAll()
}

async function handleSetDefaultModel(m: ModelConfig) {
  if (!m.enabled) {
    await modelApi.updateConfig(m.id, { enabled: true, is_default: true })
  } else {
    await modelApi.updateConfig(m.id, { is_default: true })
  }
  message.success(`已将「${m.display_name}」设为默认 ${m.model_type.toUpperCase()} 模型`)
  await refreshAll()
}

function handleDeleteModel(m: ModelConfig) {
  dialog.warning({
    title: '移除模型',
    content: `确认从列表中移除模型「${m.display_name} (${m.model_name})」？`,
    positiveText: '移除',
    negativeText: '取消',
    onPositiveClick: async () => {
      await modelApi.deleteConfig(m.id)
      message.success('模型已移除')
      await refreshAll()
    },
  })
}

function toggleExpandAll(next: boolean) {
  forceExpanded.value = null
  requestAnimationFrame(() => {
    forceExpanded.value = next
  })
}

onMounted(refreshAll)
</script>

<template>
  <div class="la-page space-y-4">
    <PageHeader
      title="模型管理"
      subtitle="选择一个为应用提供能力的语言模型。在工作流与知识库中开始构建前，至少需要配置一个。"
    >
      <template #actions>
        <NButton @click="openCustomProvider">
          <template #icon><LaIcon name="plus" :size="14" /></template>
          添加自定义供应商
        </NButton>
      </template>
    </PageHeader>

    <!-- Dify 吸顶工具栏：搜索 + 类型筛选 + 默认模型配置胶囊 -->
    <div
      class="sticky top-0 z-10 -mx-1 px-1 py-2 backdrop-blur-md flex flex-wrap items-center justify-between gap-2.5 border-b"
      style="background: color-mix(in srgb, var(--la-bg) 88%, transparent); border-color: var(--la-border-subtle)"
    >
      <div class="flex flex-wrap items-center gap-2 min-w-0">
        <NInput
          v-model:value="searchText"
          placeholder="搜索模型或供应商…"
          clearable
          class="w-[220px]"
          size="small"
        >
          <template #prefix><LaIcon name="search" :size="14" class="text-muted" /></template>
        </NInput>

        <div
          class="inline-flex items-center gap-0.5 rounded-[8px] border p-0.5"
          style="border-color: var(--la-border); background: var(--la-bg-elevated)"
        >
          <button
            v-for="item in TYPE_FILTERS"
            :key="item.value"
            type="button"
            class="h-6 px-2 rounded-[6px] text-[11.5px] font-medium transition-colors"
            :class="
              typeFilter === item.value
                ? 'bg-[var(--la-info-bg)] text-primary'
                : 'text-muted hover:text-ink'
            "
            @click="typeFilter = item.value"
          >
            {{ item.label }}
          </button>
        </div>
      </div>

      <!-- 系统默认模型设置按钮 / 琥珀色警示胶囊 -->
      <div
        class="inline-flex items-center gap-2"
        :class="
          showSystemWarning
            ? 'rounded-[9px] border pl-2.5 pr-1 py-1'
            : ''
        "
        :style="
          showSystemWarning
            ? 'border-color: var(--la-warning-border); background: var(--la-warning-bg)'
            : undefined
        "
      >
        <div
          v-if="showSystemWarning"
          class="flex items-center gap-1.5 text-[12px] font-medium whitespace-nowrap"
          style="color: var(--la-warning-text)"
        >
          <LaIcon name="alertFill" :size="14" />
          <span>配置默认系统模型以运行应用</span>
        </div>

        <NTooltip placement="bottom">
          <template #trigger>
            <NButton
              size="small"
              :type="showSystemWarning ? 'primary' : 'default'"
              @click="showSystemModal = true"
            >
              <template #icon><LaIcon name="brain" :size="14" /></template>
              默认模型设置
              <span v-if="configuredDefaultCount" class="ml-1 text-[11px] opacity-75">
                ({{ configuredDefaultCount }}/5)
              </span>
            </NButton>
          </template>
          设置全局默认推理、Embedding、Rerank 与语音模型
        </NTooltip>
      </div>
    </div>

    <div v-if="loading" class="la-card p-12 flex justify-center"><NSpin /></div>

    <template v-else>
      <!-- 已配置供应商区 -->
      <section class="space-y-2.5">
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2">
            <h2 class="text-[13.5px] font-semibold text-ink">已配置</h2>
            <span
              class="inline-flex items-center justify-center min-w-[20px] h-5 px-1.5 rounded-full text-[11px] font-medium bg-[var(--la-bg-subtle)] text-muted"
            >
              {{ filteredProviders.length }}
            </span>
          </div>
          <div v-if="filteredProviders.length" class="flex items-center gap-2 text-[12px]">
            <button
              type="button"
              class="text-muted hover:text-ink transition-colors"
              @click="toggleExpandAll(true)"
            >
              全部展开
            </button>
            <span class="text-muted opacity-40">/</span>
            <button
              type="button"
              class="text-muted hover:text-ink transition-colors"
              @click="toggleExpandAll(false)"
            >
              全部收起
            </button>
          </div>
        </div>

        <!-- Dify EmptyProviderState -->
        <div
          v-if="!providers.length"
          class="rounded-xl border p-5 flex items-start gap-3.5"
          style="border-color: var(--la-border); background: var(--la-bg-elevated)"
        >
          <div
            class="size-10 rounded-[10px] border flex items-center justify-center shrink-0"
            style="border-color: var(--la-border); background: var(--la-bg-subtle)"
          >
            <LaIcon name="brain" :size="20" class="text-ink" />
          </div>
          <div>
            <div class="text-[13.5px] font-medium text-ink">尚未配置模型供应商</div>
            <p class="text-[12px] text-muted mt-1">
              可从下方「待配置」目录中选择 DeepSeek、OpenAI、通义千问或本地 Ollama 快速填入凭据，或点击右上角接入自定义 OpenAI 兼容接口。
            </p>
          </div>
        </div>

        <div
          v-else-if="!filteredProviders.length"
          class="rounded-xl border p-6 text-center text-[12.5px] text-muted"
          style="border-color: var(--la-border); background: var(--la-bg-elevated)"
        >
          未找到符合当前搜索或类型筛选条件的已配置供应商。
        </div>

        <div v-else class="space-y-2.5">
          <ProviderCard
            v-for="p in filteredProviders"
            :key="p.id"
            :provider="p"
            :default-model-ids="defaultModelIds"
            :force-expanded="forceExpanded"
            :testing="testingProviderId === p.id"
            :search-query="searchText"
            @edit-provider="openEditProvider"
            @test-provider="handleTestProvider"
            @toggle-provider="handleToggleProvider"
            @delete-provider="handleDeleteProvider"
            @add-model="openAddModel"
            @sync-models="openSyncModels"
            @edit-model="openEditModel"
            @toggle-model="handleToggleModel"
            @delete-model="handleDeleteModel"
            @set-default-model="handleSetDefaultModel"
          />
        </div>
      </section>

      <!-- 待配置供应商网格（Dify To Be Configured Grid） -->
      <section v-if="unconfiguredPresets.length" class="space-y-2.5 pt-2">
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2">
            <h2 class="text-[13.5px] font-semibold text-ink">待配置</h2>
            <span
              class="inline-flex items-center justify-center min-w-[20px] h-5 px-1.5 rounded-full text-[11px] font-medium bg-[var(--la-bg-subtle)] text-muted"
            >
              {{ unconfiguredPresets.length }}
            </span>
          </div>
          <span class="text-[11.5px] text-muted">点击卡片「设置」快速完成授权与模型导入</span>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          <div
            v-for="preset in unconfiguredPresets"
            :key="preset.type"
            class="group relative flex flex-col justify-between rounded-xl border p-4 transition-all hover:border-[var(--la-primary)]"
            style="border-color: var(--la-border); background: var(--la-bg-elevated); box-shadow: var(--la-panel-shadow)"
          >
            <div>
              <div class="flex items-start gap-3">
                <ProviderIcon :provider-type="preset.type" :size="40" />
                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-1.5">
                    <span class="text-[13.5px] font-semibold text-ink truncate">
                      {{ preset.name }}
                    </span>
                  </div>
                  <div class="text-[11.5px] text-muted font-mono mt-0.5 truncate">
                    {{ preset.organization }}
                  </div>
                </div>
              </div>

              <p class="mt-2.5 text-[12px] text-muted line-clamp-2 min-h-[34px]">
                {{ preset.description }}
              </p>

              <div class="mt-2.5">
                <ModelBadges :model-types="preset.supported_model_types" />
              </div>
            </div>

            <div
              class="mt-3.5 pt-2.5 border-t flex items-center justify-between gap-2"
              style="border-color: var(--la-border-subtle)"
            >
              <div class="flex items-center gap-1.5 min-w-0 text-[11.5px] text-muted">
                <LaIcon name="info" :size="14" class="text-primary shrink-0" />
                <span class="truncate">
                  {{ preset.api_key_required ? '请配置 API 密钥，添加模型' : '连接本地服务，添加模型' }}
                </span>
              </div>
              <NButton size="tiny" type="primary" secondary @click="openPresetConfig(preset)">
                <template #icon><LaIcon name="sliders" :size="12" /></template>
                设置
              </NButton>
            </div>
          </div>
        </div>
      </section>
    </template>

    <!-- 弹窗组件 -->
    <SystemModelModal
      v-model:show="showSystemModal"
      :providers="providers"
      :default-models="defaultModels"
      @saved="(dm) => { defaultModels = dm; refreshAll() }"
    />

    <ProviderCredentialModal
      v-model:show="showCredModal"
      :presets="presets"
      :editing-provider="credModalProvider"
      :preset="credModalPreset"
      :custom-mode="credCustomMode"
      @saved="refreshAll"
    />

    <ModelConfigModal
      v-model:show="showModelModal"
      :provider="modelModalProvider"
      :preset="presetForProvider"
      :editing-model="editingModel"
      @saved="refreshAll"
    />

    <SyncRemoteModelsModal
      v-model:show="showSyncModal"
      :provider="syncProvider"
      @saved="refreshAll"
    />
  </div>
</template>
