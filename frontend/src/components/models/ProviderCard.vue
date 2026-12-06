<script setup lang="ts">
import { computed, h, ref, watch } from 'vue'
import { NButton, NDropdown, NSwitch, NTag, NTooltip } from 'naive-ui'
import LaIcon from '@/components/common/LaIcon.vue'
import ProviderIcon from './ProviderIcon.vue'
import ModelBadges from './ModelBadges.vue'
import type { ModelConfig, ModelProvider } from '@/types'

const props = defineProps<{
  provider: ModelProvider
  defaultModelIds: Set<string>
  forceExpanded?: boolean | null
  testing?: boolean
  searchQuery?: string
}>()

const emit = defineEmits<{
  'edit-provider': [provider: ModelProvider]
  'test-provider': [provider: ModelProvider]
  'toggle-provider': [provider: ModelProvider]
  'delete-provider': [provider: ModelProvider]
  'add-model': [provider: ModelProvider]
  'sync-models': [provider: ModelProvider]
  'edit-model': [provider: ModelProvider, model: ModelConfig]
  'toggle-model': [model: ModelConfig]
  'delete-model': [model: ModelConfig]
  'set-default-model': [model: ModelConfig]
}>()

const expanded = ref((props.provider.configs?.length || 0) > 0)

watch(
  () => props.forceExpanded,
  (v) => {
    if (v === true || v === false) expanded.value = v
  },
)

watch(
  () => props.searchQuery,
  (q) => {
    if (q && q.trim()) {
      const hitModel = (props.provider.configs || []).some(
        (c) =>
          c.model_name.toLowerCase().includes(q.toLowerCase()) ||
          c.display_name.toLowerCase().includes(q.toLowerCase()),
      )
      if (hitModel) expanded.value = true
    }
  },
)

const configs = computed(() => props.provider.configs || [])

const credentialState = computed(() => {
  const p = props.provider
  if (!p.enabled) {
    return { dot: 'var(--la-text-3)', text: '已禁用', destructive: false, tip: '该供应商已被手动禁用' }
  }
  if (p.credential_status === 'valid') {
    return {
      dot: '#16a34a',
      text: p.api_key_required === false ? '服务连接正常' : 'API Key 正常',
      destructive: false,
      tip: p.api_key_masked ? `当前密钥：${p.api_key_masked}` : '最近一次连接测试通过',
    }
  }
  if (p.credential_status === 'invalid') {
    return {
      dot: '#ef4444',
      text: '连接测试异常',
      destructive: true,
      tip: p.last_error || '最近一次连通性检测失败，请检查 Base URL 或 API Key',
    }
  }
  if (p.api_key_required !== false && !p.has_api_key) {
    return {
      dot: '#ef4444',
      text: '需要配置 API Key',
      destructive: true,
      tip: '点击设置填入 API Key 后即可调用',
    }
  }
  return {
    dot: '#16a34a',
    text: p.api_key_required === false ? '本地端点就绪' : p.api_key_masked || 'API Key 已配置',
    destructive: false,
    tip: '已配置凭据，可点击「测试连接」验证连通性',
  }
})

const actionOptions = computed(() => [
  {
    label: '测试连接',
    key: 'test',
    icon: () => h(LaIcon, { name: 'zap', size: 14 }),
  },
  {
    label: props.provider.enabled ? '禁用供应商' : '启用供应商',
    key: 'toggle',
    icon: () => h(LaIcon, { name: 'sliders', size: 14 }),
  },
  { type: 'divider', key: 'div-1' },
  {
    label: '删除供应商',
    key: 'delete',
    icon: () => h(LaIcon, { name: 'trash', size: 14 }),
  },
])

function onActionSelect(key: string) {
  if (key === 'test') emit('test-provider', props.provider)
  else if (key === 'toggle') emit('toggle-provider', props.provider)
  else if (key === 'delete') emit('delete-provider', props.provider)
}

function isModelDefault(m: ModelConfig): boolean {
  return props.defaultModelIds.has(m.id) || m.is_default
}
</script>

<template>
  <section
    class="rounded-xl border transition-shadow"
    :class="provider.enabled ? '' : 'opacity-75'"
    style="border-color: var(--la-border); background: var(--la-bg-elevated); box-shadow: var(--la-panel-shadow)"
  >
    <!-- 头部：左侧供应商详情 + 右侧 Dify 网格凭据状态卡 -->
    <div class="flex flex-col sm:flex-row sm:items-stretch justify-between gap-3 py-3 px-3.5">
      <div class="min-w-0 flex-1 flex flex-col justify-between gap-2">
        <div class="flex items-start gap-2.5">
          <ProviderIcon :provider-type="provider.provider_type" :size="32" class="mt-0.5" />
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-1.5">
              <h3 class="text-[14px] font-semibold text-ink truncate">{{ provider.name }}</h3>
              <span
                class="text-[11px] font-mono px-1.5 py-0.5 rounded bg-[var(--la-bg-subtle)] text-muted"
              >
                {{ provider.organization || provider.provider_type }}
              </span>
              <NTag v-if="!provider.enabled" :bordered="false" size="tiny" type="warning">已禁用</NTag>
            </div>
            <p class="text-[12px] text-muted mt-0.5 truncate" :title="provider.base_url || provider.description">
              {{ provider.description || provider.base_url || 'OpenAI 兼容服务节点' }}
            </p>
          </div>
        </div>

        <ModelBadges v-if="provider.supported_model_types?.length" :model-types="provider.supported_model_types" />
      </div>

      <!-- Dify SystemQuotaCard 风格凭据卡 -->
      <div
        class="dify-cred-card shrink-0 w-full sm:w-[168px] rounded-[8px] border p-1.5 flex flex-col justify-between gap-1.5"
        :style="{
          borderColor: credentialState.destructive ? 'var(--la-error-border)' : 'var(--la-border)',
          backgroundColor: credentialState.destructive ? 'var(--la-error-bg)' : 'var(--la-bg-subtle)',
        }"
      >
        <NTooltip placement="top">
          <template #trigger>
            <div class="relative z-[1] flex items-center gap-1.5 px-1 pt-0.5 min-w-0 cursor-default">
              <span
                class="size-2 rounded-full shrink-0"
                :style="{ backgroundColor: credentialState.dot }"
              />
              <span
                class="text-[11.5px] font-medium truncate"
                :style="{ color: credentialState.destructive ? 'var(--la-error-text)' : 'var(--la-text-2)' }"
              >
                {{ credentialState.text }}
              </span>
            </div>
          </template>
          {{ credentialState.tip }}
        </NTooltip>

        <div class="relative z-[1] flex items-center gap-1">
          <NButton
            size="tiny"
            :type="credentialState.destructive ? 'primary' : 'default'"
            class="flex-1"
            @click="emit('edit-provider', provider)"
          >
            <template #icon><LaIcon name="sliders" :size="12" /></template>
            设置
          </NButton>
          <NDropdown :options="actionOptions" trigger="click" placement="bottom-end" @select="onActionSelect">
            <NButton size="tiny" :loading="testing" title="更多操作">
              <template #icon><LaIcon name="more" :size="13" /></template>
            </NButton>
          </NDropdown>
        </div>
      </div>
    </div>

    <!-- 底部折叠模型区 -->
    <div
      v-if="!expanded"
      class="flex items-center justify-between border-t px-3 py-1.5 text-[12px] text-muted"
      style="border-color: var(--la-border-subtle)"
    >
      <button
        type="button"
        class="inline-flex items-center gap-1 rounded-[6px] px-1.5 py-1 hover:bg-[var(--la-bg-hover)] hover:text-ink transition-colors"
        @click="expanded = true"
      >
        <span>{{ configs.length ? `${configs.length} 个模型` : '显示模型' }}</span>
        <LaIcon name="chevronRight" :size="14" />
      </button>

      <div class="flex items-center gap-1">
        <button
          type="button"
          class="inline-flex items-center gap-1 rounded-[6px] px-2 py-1 text-[12px] text-muted hover:text-ink hover:bg-[var(--la-bg-hover)] transition-colors"
          @click="emit('sync-models', provider)"
        >
          <LaIcon name="refresh" :size="12" />
          <span>同步远端</span>
        </button>
        <button
          type="button"
          class="inline-flex items-center gap-1 rounded-[6px] px-2 py-1 text-[12px] text-primary hover:bg-[var(--la-bg-hover)] transition-colors"
          @click="emit('add-model', provider)"
        >
          <LaIcon name="plus" :size="13" />
          <span>添加模型</span>
        </button>
      </div>
    </div>

    <!-- 展开态内嵌面板 -->
    <div v-else class="px-2.5 pb-2.5">
      <div
        class="rounded-[8px] border py-1 px-1.5"
        style="border-color: var(--la-border-subtle); background: var(--la-bg-subtle)"
      >
        <div class="flex items-center justify-between px-1 py-0.5 mb-0.5">
          <button
            type="button"
            class="inline-flex items-center gap-1 rounded-[6px] px-1.5 py-0.5 text-[12px] font-medium text-muted hover:text-ink hover:bg-[var(--la-bg-hover)] transition-colors"
            @click="expanded = false"
          >
            <span>{{ configs.length }} 个模型</span>
            <LaIcon name="chevronDown" :size="14" />
          </button>

          <div class="flex items-center gap-1">
            <button
              type="button"
              class="inline-flex items-center gap-1 rounded-[6px] px-2 py-0.5 text-[11.5px] text-muted hover:text-ink hover:bg-[var(--la-bg-hover)] transition-colors"
              @click="emit('sync-models', provider)"
            >
              <LaIcon name="refresh" :size="12" />
              <span>同步远端</span>
            </button>
            <button
              type="button"
              class="inline-flex items-center gap-1 rounded-[6px] px-2 py-0.5 text-[11.5px] font-medium text-primary hover:bg-[var(--la-bg-hover)] transition-colors"
              @click="emit('add-model', provider)"
            >
              <LaIcon name="plus" :size="12" />
              <span>添加模型</span>
            </button>
          </div>
        </div>

        <div v-if="!configs.length" class="px-2 py-4 text-center text-[12px] text-muted">
          尚未配置模型，可点击右上角「添加模型」或「同步远端」快速导入。
        </div>

        <div v-else class="space-y-0.5">
          <div
            v-for="m in configs"
            :key="m.id"
            class="group flex flex-wrap items-center justify-between gap-2 rounded-[6px] px-2 py-1.5 hover:bg-[var(--la-bg-elevated)] transition-colors"
          >
            <div class="min-w-0 flex-1 flex flex-wrap items-center gap-2">
              <ProviderIcon :provider-type="provider.provider_type" :size="20" />
              <span class="text-[13px] font-medium text-ink truncate" :title="m.display_name">
                {{ m.display_name }}
              </span>
              <span
                v-if="m.display_name !== m.model_name"
                class="text-[11px] font-mono text-muted truncate"
                :title="m.model_name"
              >
                {{ m.model_name }}
              </span>
              <ModelBadges :model="m" />
              <NTag v-if="isModelDefault(m)" :bordered="false" size="tiny" type="success">
                默认
              </NTag>
            </div>

            <div class="flex items-center gap-1 shrink-0">
              <div
                class="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity"
              >
                <NTooltip v-if="!isModelDefault(m)" placement="top">
                  <template #trigger>
                    <NButton size="tiny" quaternary @click="emit('set-default-model', m)">
                      <template #icon><LaIcon name="checkDouble" :size="13" /></template>
                    </NButton>
                  </template>
                  设为该类型默认模型
                </NTooltip>
                <NTooltip placement="top">
                  <template #trigger>
                    <NButton size="tiny" quaternary @click="emit('edit-model', provider, m)">
                      <template #icon><LaIcon name="edit" :size="13" /></template>
                    </NButton>
                  </template>
                  编辑模型配置
                </NTooltip>
                <NTooltip placement="top">
                  <template #trigger>
                    <NButton size="tiny" quaternary @click="emit('delete-model', m)">
                      <template #icon><LaIcon name="trash" :size="13" /></template>
                    </NButton>
                  </template>
                  移除模型
                </NTooltip>
              </div>
              <NSwitch
                :value="m.enabled"
                size="small"
                :round="false"
                class="ml-1"
                @update:value="emit('toggle-model', m)"
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.dify-cred-card {
  position: relative;
  overflow: hidden;
}

.dify-cred-card::before {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: 0.45;
  background-image:
    linear-gradient(to right, var(--la-border-subtle) 1px, transparent 1px),
    linear-gradient(to bottom, var(--la-border-subtle) 1px, transparent 1px);
  background-size: 12px 12px;
}
</style>
