<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { NButton, NCheckbox, NInput, NSelect, NSwitch, useMessage } from 'naive-ui'
import VModal from '@/components/common/VModal/index.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import ProviderIcon from './ProviderIcon.vue'
import { modelApi } from '@/api/knowledge'
import type { ModelProvider, ProviderPreset } from '@/types'

const props = defineProps<{
  show: boolean
  presets: ProviderPreset[]
  editingProvider?: ModelProvider | null
  preset?: ProviderPreset | null
  customMode?: boolean
}>()

const emit = defineEmits<{
  'update:show': [value: boolean]
  saved: [provider: ModelProvider]
}>()

const message = useMessage()
const saving = ref(false)
const testing = ref(false)
const testResult = ref<{ ok: boolean; message: string; latencyMs?: number; modelCount?: number } | null>(
  null,
)

const form = reactive({
  provider_type: 'deepseek',
  name: '',
  base_url: '',
  api_key: '',
  description: '',
  enabled: true,
  auto_add_recommended: true,
})

const isEdit = computed(() => Boolean(props.editingProvider))

const currentPreset = computed<ProviderPreset | undefined>(() => {
  return props.presets.find((p) => p.type === form.provider_type) || props.preset || undefined
})

const presetOptions = computed(() =>
  props.presets.map((p) => ({
    label: `${p.name} (${p.type})`,
    value: p.type,
  })),
)

const apiKeyRequired = computed(() => {
  if (props.editingProvider) return props.editingProvider.api_key_required !== false
  return currentPreset.value?.api_key_required !== false
})

const recommendedModels = computed(() => currentPreset.value?.recommended_models || [])
const recommendedPreview = computed(() =>
  recommendedModels.value
    .slice(0, 3)
    .map((m) => m.model_name)
    .join('、') + (recommendedModels.value.length > 3 ? ' 等' : ''),
)

watch(
  () => [props.show, props.editingProvider, props.preset, props.customMode] as const,
  ([visible]) => {
    if (!visible) return
    testResult.value = null
    if (props.editingProvider) {
      form.provider_type = props.editingProvider.provider_type
      form.name = props.editingProvider.name
      form.base_url = props.editingProvider.base_url
      form.api_key = ''
      form.description = props.editingProvider.description || ''
      form.enabled = props.editingProvider.enabled
      form.auto_add_recommended = false
      return
    }
    const targetPreset =
      props.preset ||
      props.presets.find((p) => p.type === (props.customMode ? 'openai_compatible' : 'deepseek')) ||
      props.presets[0]
    form.provider_type = targetPreset?.type || 'openai_compatible'
    form.name = targetPreset?.name || '自定义供应商'
    form.base_url = targetPreset?.base_url || ''
    form.api_key = ''
    form.description = targetPreset?.description || ''
    form.enabled = true
    form.auto_add_recommended = (targetPreset?.recommended_models?.length || 0) > 0
  },
  { immediate: true },
)

function onProviderTypeChange(type: string) {
  form.provider_type = type
  const matched = props.presets.find((p) => p.type === type)
  if (matched) {
    form.name = matched.name
    form.base_url = matched.base_url
    form.description = matched.description
    form.auto_add_recommended = (matched.recommended_models?.length || 0) > 0
  }
  testResult.value = null
}

async function handleTest() {
  if (apiKeyRequired.value && !form.api_key.trim() && !props.editingProvider?.has_api_key) {
    message.warning('请先填写 API Key 再进行测试')
    return
  }
  testing.value = true
  testResult.value = null
  try {
    const res = await modelApi.test({
      provider_id: props.editingProvider?.id,
      provider_type: form.provider_type,
      base_url: form.base_url.trim(),
      api_key: form.api_key.trim() || undefined,
    })
    testResult.value = {
      ok: res.ok,
      message: res.message,
      latencyMs: res.latency_ms,
      modelCount: res.models?.length || 0,
    }
    if (res.ok) message.success('连接测试成功')
    else message.error(res.message)
  } catch (e: any) {
    testResult.value = { ok: false, message: e?.message || '连接测试失败' }
  } finally {
    testing.value = false
  }
}

async function handleSave() {
  if (!form.name.trim()) {
    message.warning('请填写供应商显示名称')
    return
  }
  if (!isEdit.value && apiKeyRequired.value && !form.api_key.trim()) {
    message.warning('请填写 API Key')
    return
  }
  saving.value = true
  try {
    let saved: ModelProvider
    if (props.editingProvider) {
      saved = await modelApi.updateProvider(props.editingProvider.id, {
        name: form.name.trim(),
        base_url: form.base_url.trim(),
        api_key: form.api_key.trim() || undefined,
        description: form.description.trim(),
        enabled: form.enabled,
      })
      message.success('供应商凭据已更新')
    } else {
      saved = await modelApi.createProvider({
        name: form.name.trim(),
        provider_type: form.provider_type,
        base_url: form.base_url.trim(),
        api_key: form.api_key.trim(),
        description: form.description.trim(),
        enabled: form.enabled,
        auto_add_recommended: form.auto_add_recommended,
      })
      message.success(
        form.auto_add_recommended && saved.configs?.length
          ? `已添加「${saved.name}」并导入 ${saved.configs.length} 个推荐模型`
          : `已添加「${saved.name}」`,
      )
    }
    emit('saved', saved)
    emit('update:show', false)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <VModal
    :show="show"
    :title="isEdit ? `配置 ${editingProvider?.name} 凭据` : 'API 密钥授权配置'"
    subtitle="配置凭据后，工作空间中的应用和知识库即可调用该供应商旗下模型"
    :width="540"
    :loading="saving"
    @update:show="emit('update:show', $event)"
  >
    <div class="space-y-3.5">
      <!-- 厂商头部标识卡 -->
      <div
        class="flex items-center gap-3 rounded-[10px] border border-line bg-subtle px-3 py-2.5"
      >
        <ProviderIcon :provider-type="form.provider_type" :size="36" />
        <div class="min-w-0 flex-1">
          <div class="flex items-center gap-2">
            <span class="text-[13.5px] font-semibold text-ink truncate">
              {{ currentPreset?.name || form.name }}
            </span>
            <span class="text-[11px] font-mono text-muted">{{ form.provider_type }}</span>
          </div>
          <p class="text-[11.5px] text-muted line-clamp-1 mt-0.5">
            {{ currentPreset?.description || 'OpenAI 兼容协议接入' }}
          </p>
        </div>
        <a
          v-if="currentPreset?.help_url"
          :href="currentPreset.help_url"
          target="_blank"
          rel="noopener noreferrer"
          class="inline-flex items-center gap-1 text-[11.5px] text-primary hover:underline shrink-0"
        >
          <span>获取 Key</span>
          <LaIcon name="external" :size="12" />
        </a>
      </div>

      <!-- 自定义新建时允许切换预设协议 -->
      <div v-if="!isEdit && customMode">
        <div class="text-[12.5px] font-medium text-ink mb-1">供应商类型</div>
        <NSelect
          :value="form.provider_type"
          :options="presetOptions"
          filterable
          @update:value="onProviderTypeChange"
        />
      </div>

      <div>
        <div class="text-[12.5px] font-medium text-ink mb-1">显示名称</div>
        <NInput v-model:value="form.name" placeholder="例如 DeepSeek 或公司内网网关" />
      </div>

      <div>
        <div class="text-[12.5px] font-medium text-ink mb-1">API Base URL</div>
        <NInput
          v-model:value="form.base_url"
          :placeholder="currentPreset?.base_url || 'https://api.example.com/v1'"
        />
      </div>

      <div>
        <div class="flex items-center justify-between mb-1">
          <span class="text-[12.5px] font-medium text-ink">
            API Key
            <span v-if="apiKeyRequired && !isEdit" class="text-red-500">*</span>
            <span v-else-if="!apiKeyRequired" class="text-[11px] font-normal text-muted ml-1">
              （本地模型服务可留空）
            </span>
          </span>
          <span v-if="isEdit && editingProvider?.has_api_key" class="text-[11px] text-muted font-mono">
            当前：{{ editingProvider.api_key_masked }}
          </span>
        </div>
        <NInput
          v-model:value="form.api_key"
          type="password"
          show-password-on="click"
          :placeholder="
            isEdit
              ? '留空表示保持原有密钥不变'
              : apiKeyRequired
                ? '请输入 sk-... 密钥'
                : '无需密钥可留空'
          "
        />
      </div>

      <div>
        <div class="text-[12.5px] font-medium text-ink mb-1">备注说明（可选）</div>
        <NInput v-model:value="form.description" placeholder="说明该凭据用途或配额来源" />
      </div>

      <div class="flex items-center justify-between pt-0.5">
        <span class="text-[12.5px] text-ink">启用该供应商</span>
        <NSwitch v-model:value="form.enabled" :round="false" />
      </div>

      <!-- 首次配置时自动添加推荐模型 -->
      <div
        v-if="!isEdit && recommendedModels.length"
        class="rounded-[8px] border border-line bg-subtle px-3 py-2.5"
      >
        <NCheckbox v-model:checked="form.auto_add_recommended">
          <span class="text-[12.5px] font-medium text-ink">
            保存后自动导入 {{ recommendedModels.length }} 个常用预设模型
          </span>
        </NCheckbox>
        <div class="text-[11.5px] text-muted pl-6 mt-0.5 truncate">
          包含：{{ recommendedPreview }}
        </div>
      </div>

      <!-- 实时测试反馈条 -->
      <div
        v-if="testResult"
        class="flex items-start gap-2 rounded-[8px] border px-3 py-2 text-[12px]"
        :style="{
          backgroundColor: testResult.ok ? 'var(--la-success-bg)' : 'var(--la-error-bg)',
          borderColor: testResult.ok ? 'rgba(22,163,74,0.28)' : 'var(--la-error-border)',
          color: testResult.ok ? 'var(--la-success-text)' : 'var(--la-error-text)',
        }"
      >
        <LaIcon :name="testResult.ok ? 'checkDouble' : 'alertFill'" :size="15" class="mt-0.5 shrink-0" />
        <div class="min-w-0 flex-1">
          <div class="font-medium">
            {{ testResult.message }}
            <span v-if="testResult.latencyMs !== undefined" class="ml-1 opacity-80 font-mono">
              ({{ testResult.latencyMs }} ms)
            </span>
          </div>
          <div v-if="testResult.ok && testResult.modelCount" class="text-[11.5px] opacity-85 mt-0.5">
            已探测到上游 {{ testResult.modelCount }} 个远端模型，保存后可在卡片中一键同步。
          </div>
        </div>
      </div>

      <!-- Dify EncryptedBottom 安全声明 -->
      <div class="flex items-center justify-center gap-1.5 pt-1 text-[11.5px] text-muted">
        <LaIcon name="shield" :size="13" />
        <span>您的密钥将使用 Fernet 对称加密技术进行加密和存储。</span>
      </div>
    </div>

    <template #footer>
      <div class="flex w-full items-center justify-between gap-2">
        <NButton :loading="testing" :disabled="saving" @click="handleTest">
          <template #icon><LaIcon name="zap" :size="14" /></template>
          测试连接
        </NButton>
        <div class="flex items-center gap-2">
          <NButton :disabled="saving" @click="emit('update:show', false)">取消</NButton>
          <NButton type="primary" :loading="saving" @click="handleSave">保存</NButton>
        </div>
      </div>
    </template>
  </VModal>
</template>
