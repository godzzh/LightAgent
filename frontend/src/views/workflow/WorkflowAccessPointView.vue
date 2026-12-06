<script setup lang="ts">
import { computed, inject, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  NButton,
  NInput,
  NSpin,
  NSwitch,
  NTabPane,
  NTabs,
  NTag,
  useDialog,
  useMessage,
} from 'naive-ui'
import LaIcon from '@/components/common/LaIcon.vue'
import VModal from '@/components/common/VModal/index.vue'
import { workflowApi } from '@/api/workflows'
import type { WorkflowApiKeyItem } from '@/types'
import { formatDate } from '@/utils/format'
import { WORKFLOW_DETAIL_KEY } from './workflowContext'

const route = useRoute()
const router = useRouter()
const message = useMessage()
const dialog = useDialog()
const detailCtx = inject(WORKFLOW_DETAIL_KEY, null)

const workflowId = computed(() => route.params.id as string)
const workflow = computed(() => detailCtx?.workflow.value || null)
const isPublished = computed(() => workflow.value?.status === 'published')
const siteRunning = computed(() => isPublished.value && workflow.value?.site_enabled !== false)
const apiRunning = computed(() => isPublished.value && workflow.value?.api_enabled !== false)

const webAppUrl = computed(() => {
  if (!workflow.value?.webapp_path) return ''
  return `${window.location.origin}${workflow.value.webapp_path}`
})

const apiEndpoint = computed(() => `${window.location.origin}/api/v1/open/workflows/${workflowId.value}/run`)

const togglingSite = ref(false)
const togglingApi = ref(false)
const resettingToken = ref(false)

// 站点设置弹窗
const siteModalOpen = ref(false)
const savingSite = ref(false)
const siteForm = reactive({
  title: '',
  description: '',
  copyright: '',
  show_workflow_steps: true,
})

// 嵌入网站弹窗
const embedModalOpen = ref(false)
const embedCode = computed(
  () =>
    `<iframe\n  src="${webAppUrl.value}"\n  style="width: 100%; height: 100%; min-height: 700px; border: 0; border-radius: 12px;"\n  allow="microphone"\n></iframe>`,
)

// API 密钥弹窗
const keysModalOpen = ref(false)
const keysLoading = ref(false)
const keys = ref<WorkflowApiKeyItem[]>([])
const creatingKey = ref(false)
const newKeyName = ref('default')
const latestRawKey = ref('')

// 调用示例弹窗
const curlModalOpen = ref(false)
const curlTab = ref<'sync' | 'stream'>('sync')

const curlSyncExample = computed(() => {
  const key = latestRawKey.value || 'YOUR_API_KEY'
  if (workflow.value?.mode === 'chatflow') {
    return `curl -X POST '${apiEndpoint.value}' \\\n  -H 'Authorization: Bearer ${key}' \\\n  -H 'Content-Type: application/json' \\\n  -d '{\n    "query": "你好，介绍一下这个工作流",\n    "inputs": {},\n    "user": "user-001",\n    "stream": false\n  }'`
  }
  return `curl -X POST '${apiEndpoint.value}' \\\n  -H 'Authorization: Bearer ${key}' \\\n  -H 'Content-Type: application/json' \\\n  -d '{\n    "inputs": { "query": "你好" },\n    "user": "user-001",\n    "stream": false\n  }'`
})

const curlStreamExample = computed(() => {
  const key = latestRawKey.value || 'YOUR_API_KEY'
  if (workflow.value?.mode === 'chatflow') {
    return `curl -N -X POST '${apiEndpoint.value}' \\\n  -H 'Authorization: Bearer ${key}' \\\n  -H 'Content-Type: application/json' \\\n  -d '{\n    "query": "你好，请流式回答",\n    "inputs": {},\n    "user": "user-001",\n    "stream": true\n  }'`
  }
  return `curl -N -X POST '${apiEndpoint.value}' \\\n  -H 'Authorization: Bearer ${key}' \\\n  -H 'Content-Type: application/json' \\\n  -d '{\n    "inputs": { "query": "你好" },\n    "user": "user-001",\n    "stream": true\n  }'`
})

async function copyText(text: string, tip = '已复制到剪贴板') {
  if (!text) return
  await navigator.clipboard.writeText(text)
  message.success(tip)
}

async function onToggleSite(val: boolean) {
  if (!workflow.value) return
  togglingSite.value = true
  try {
    const wf = await workflowApi.updateSite(workflowId.value, { site_enabled: val })
    detailCtx?.updateLocalWorkflow(wf)
    message.success(val ? 'Web 应用已启用' : 'Web 应用已停用')
  } finally {
    togglingSite.value = false
  }
}

function openSiteSettings() {
  if (!workflow.value) return
  const cfg = workflow.value.site_config || {}
  siteForm.title = cfg.title || workflow.value.name || ''
  siteForm.description = cfg.description || workflow.value.description || ''
  siteForm.copyright = cfg.copyright || ''
  siteForm.show_workflow_steps = cfg.show_workflow_steps !== false
  siteModalOpen.value = true
}

async function saveSiteSettings() {
  savingSite.value = true
  try {
    const wf = await workflowApi.updateSite(workflowId.value, {
      site_config: {
        title: siteForm.title.trim(),
        description: siteForm.description.trim(),
        copyright: siteForm.copyright.trim(),
        show_workflow_steps: siteForm.show_workflow_steps,
      },
    })
    detailCtx?.updateLocalWorkflow(wf)
    siteModalOpen.value = false
    message.success('Web 应用设置已保存')
  } finally {
    savingSite.value = false
  }
}

function confirmResetToken() {
  dialog.warning({
    title: '重新生成访问链接',
    content: '重新生成后，原 Web 应用 URL 将立即失效，外部用户需使用新链接访问。确认继续吗？',
    positiveText: '重新生成',
    negativeText: '取消',
    onPositiveClick: async () => {
      resettingToken.value = true
      try {
        const wf = await workflowApi.resetSiteToken(workflowId.value)
        detailCtx?.updateLocalWorkflow(wf)
        message.success('已生成新的访问链接')
      } finally {
        resettingToken.value = false
      }
    },
  })
}

function openWebApp() {
  if (!siteRunning.value || !webAppUrl.value) return
  window.open(webAppUrl.value, '_blank', 'noopener,noreferrer')
}

async function onToggleApi(val: boolean) {
  if (!workflow.value) return
  togglingApi.value = true
  try {
    const wf = await workflowApi.toggleApi(workflowId.value, val)
    detailCtx?.updateLocalWorkflow(wf)
    message.success(val ? '服务 API 已启用' : '服务 API 已停用')
  } finally {
    togglingApi.value = false
  }
}

async function loadKeys() {
  keysLoading.value = true
  try {
    keys.value = await workflowApi.apiKeys(workflowId.value)
  } finally {
    keysLoading.value = false
  }
}

function openKeysModal() {
  keysModalOpen.value = true
  loadKeys()
}

async function createKey() {
  creatingKey.value = true
  try {
    const created = await workflowApi.createApiKey(workflowId.value, newKeyName.value.trim() || 'default')
    newKeyName.value = 'default'
    if (created.api_key) {
      latestRawKey.value = created.api_key
      dialog.success({
        title: 'API 密钥已创建（请立即保存）',
        content: `明文密钥仅展示一次：\n${created.api_key}`,
        positiveText: '复制并关闭',
        onPositiveClick: () => copyText(created.api_key || '', '密钥已复制'),
      })
    }
    await loadKeys()
  } finally {
    creatingKey.value = false
  }
}

async function deleteKey(keyId: string) {
  await workflowApi.deleteApiKey(workflowId.value, keyId)
  keys.value = keys.value.filter((k) => k.id !== keyId)
  message.success('密钥已删除')
}

watch(workflowId, () => {
  if (keysModalOpen.value) loadKeys()
})

onMounted(() => {
  loadKeys()
})
</script>

<template>
  <div class="h-full overflow-y-auto px-6 py-5 bg-canvas">
    <div class="max-w-[1160px] mx-auto space-y-4">
      <!-- 页面标题（1:1 Dify AccessPoint） -->
      <div>
        <h1 class="text-[19px] font-semibold text-ink m-0">访问入口</h1>
        <p class="text-[12.5px] text-muted mt-1 mb-0">
          通过公开 Web 应用链接、iframe 嵌入或服务端 API 将当前工作流提供给终端用户与业务系统调用。
        </p>
      </div>

      <!-- 未发布引导横幅 -->
      <div
        v-if="workflow && !isPublished"
        class="rounded-[12px] border border-line bg-subtle/80 p-4 flex flex-wrap items-center justify-between gap-3"
      >
        <div>
          <div class="text-[14px] font-semibold text-ink">当前工作流尚未发布</div>
          <div class="text-[12.5px] text-muted mt-0.5">
            工作流必须至少发布一次后，才可通过 Web 应用链接或服务 API 对外提供访问。
          </div>
        </div>
        <NButton type="primary" @click="router.push(`/workflows/${workflowId}/workflow`)">
          前往编排并发布
          <template #icon><LaIcon name="arrowUpRight" :size="14" /></template>
        </NButton>
      </div>

      <!-- 双卡片网格 -->
      <div v-if="workflow" class="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <!-- 卡片 1：Web 应用 -->
        <section class="la-card p-5 flex flex-col justify-between gap-4">
          <div class="space-y-4">
            <div class="flex items-start justify-between gap-3">
              <div class="flex items-center gap-3 min-w-0">
                <span
                  class="w-11 h-11 rounded-[11px] shrink-0 flex items-center justify-center text-[21px] border border-black/5"
                  :style="{
                    background: workflow.icon_bg || (workflow.mode === 'chatflow' ? '#E0F2FE' : '#EEF2FF'),
                  }"
                >
                  {{ workflow.icon || (workflow.mode === 'chatflow' ? '💬' : '⚡') }}
                </span>
                <div class="min-w-0">
                  <div class="flex items-center gap-2">
                    <h2 class="text-[15px] font-semibold text-ink m-0">Web 应用</h2>
                    <span
                      class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium"
                      :style="
                        siteRunning
                          ? { background: 'var(--la-success-bg)', color: 'var(--la-success-text)' }
                          : { background: 'var(--la-bg-inset)', color: 'var(--la-text-3)' }
                      "
                    >
                      <span
                        class="w-1.5 h-1.5 rounded-full"
                        :style="{ background: siteRunning ? 'var(--la-success-text)' : 'var(--la-text-3)' }"
                      />
                      {{ !isPublished ? '未发布' : siteRunning ? '运行中' : '已停用' }}
                    </span>
                  </div>
                  <p class="text-[12px] text-muted mt-0.5 mb-0">
                    开箱即用的独立公开网页应用，支持浏览器直接分享访问。
                  </p>
                </div>
              </div>
              <NSwitch
                :value="workflow.site_enabled !== false"
                :disabled="!isPublished || togglingSite"
                :loading="togglingSite"
                :round="false"
                @update:value="onToggleSite"
              />
            </div>

            <!-- 公开访问链接 -->
            <div class="rounded-[10px] bg-subtle border border-line p-3 space-y-2">
              <div class="flex items-center justify-between text-[11.5px] text-muted">
                <span>公开访问 URL</span>
                <span v-if="workflow.published_at">最近发布：{{ formatDate(workflow.published_at) }}</span>
              </div>
              <div class="flex items-center gap-1.5 bg-elevated border border-line rounded-[8px] px-2.5 py-1.5">
                <code class="text-[12px] text-ink flex-1 truncate font-mono">
                  {{ isPublished && webAppUrl ? webAppUrl : '发布工作流后自动生成访问链接' }}
                </code>
                <button
                  type="button"
                  class="w-7 h-7 rounded-[6px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset disabled:opacity-40"
                  title="复制链接"
                  :disabled="!isPublished || !webAppUrl"
                  @click="copyText(webAppUrl, '访问链接已复制')"
                >
                  <LaIcon name="copy" :size="14" />
                </button>
                <button
                  type="button"
                  class="w-7 h-7 rounded-[6px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset disabled:opacity-40"
                  title="重新生成链接"
                  :disabled="!isPublished || resettingToken"
                  @click="confirmResetToken"
                >
                  <LaIcon name="refresh" :size="14" />
                </button>
              </div>
            </div>
          </div>

          <div class="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-line">
            <div class="flex flex-wrap items-center gap-2">
              <NButton size="small" :disabled="!isPublished" @click="openSiteSettings">
                <template #icon><LaIcon name="settings" :size="14" /></template>
                站点设置
              </NButton>
              <NButton size="small" :disabled="!siteRunning" @click="embedModalOpen = true">
                <template #icon><LaIcon name="window" :size="14" /></template>
                嵌入网站
              </NButton>
            </div>
            <NButton type="primary" size="small" :disabled="!siteRunning" @click="openWebApp">
              打开 Web 应用
              <template #icon><LaIcon name="shareBox" :size="14" /></template>
            </NButton>
          </div>
        </section>

        <!-- 卡片 2：后端服务 API -->
        <section class="la-card p-5 flex flex-col justify-between gap-4">
          <div class="space-y-4">
            <div class="flex items-start justify-between gap-3">
              <div class="flex items-center gap-3 min-w-0">
                <span class="w-11 h-11 rounded-[11px] shrink-0 flex items-center justify-center bg-primary/10 text-primary border border-primary/15">
                  <LaIcon name="code" :size="20" />
                </span>
                <div class="min-w-0">
                  <div class="flex items-center gap-2">
                    <h2 class="text-[15px] font-semibold text-ink m-0">后端服务 API</h2>
                    <span
                      class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium"
                      :style="
                        apiRunning
                          ? { background: 'var(--la-success-bg)', color: 'var(--la-success-text)' }
                          : { background: 'var(--la-bg-inset)', color: 'var(--la-text-3)' }
                      "
                    >
                      <span
                        class="w-1.5 h-1.5 rounded-full"
                        :style="{ background: apiRunning ? 'var(--la-success-text)' : 'var(--la-text-3)' }"
                      />
                      {{ !isPublished ? '未发布' : apiRunning ? '运行中' : '已停用' }}
                    </span>
                  </div>
                  <p class="text-[12px] text-muted mt-0.5 mb-0">
                    通过标准 RESTful / SSE 接口与 API 密钥集成至业务系统或自动化流程。
                  </p>
                </div>
              </div>
              <NSwitch
                :value="workflow.api_enabled !== false"
                :disabled="!isPublished || togglingApi"
                :loading="togglingApi"
                :round="false"
                @update:value="onToggleApi"
              />
            </div>

            <!-- API 端点 -->
            <div class="rounded-[10px] bg-subtle border border-line p-3 space-y-2">
              <div class="flex items-center justify-between text-[11.5px] text-muted">
                <span>API 服务器端点</span>
                <span>已配置 {{ keys.length }} 个密钥</span>
              </div>
              <div class="flex items-center gap-1.5 bg-elevated border border-line rounded-[8px] px-2.5 py-1.5">
                <NTag :bordered="false" type="info" size="small">POST</NTag>
                <code class="text-[12px] text-ink flex-1 truncate font-mono">{{ apiEndpoint }}</code>
                <button
                  type="button"
                  class="w-7 h-7 rounded-[6px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
                  title="复制端点"
                  @click="copyText(apiEndpoint, 'API 端点已复制')"
                >
                  <LaIcon name="copy" :size="14" />
                </button>
              </div>
            </div>
          </div>

          <div class="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-line">
            <div class="flex flex-wrap items-center gap-2">
              <NButton size="small" @click="openKeysModal">
                <template #icon><LaIcon name="key" :size="14" /></template>
                API 密钥 ({{ keys.length }})
              </NButton>
              <NButton size="small" @click="curlModalOpen = true">
                <template #icon><LaIcon name="terminal" :size="14" /></template>
                调用示例
              </NButton>
            </div>
            <span class="text-[11.5px] text-muted">Bearer Token 鉴权</span>
          </div>
        </section>
      </div>
    </div>

    <!-- 站点设置弹窗 -->
    <VModal v-model:show="siteModalOpen" title="Web 应用站点设置" subtitle="自定义独立网页端展示的信息" :width="480">
      <div class="space-y-3.5">
        <div>
          <label class="block text-[12.5px] font-medium text-ink mb-1">应用标题</label>
          <NInput v-model:value="siteForm.title" placeholder="留空则默认使用工作流名称" />
        </div>
        <div>
          <label class="block text-[12.5px] font-medium text-ink mb-1">应用描述</label>
          <NInput
            v-model:value="siteForm.description"
            type="textarea"
            :rows="3"
            placeholder="展示在 Web 应用头部的应用说明"
          />
        </div>
        <div>
          <label class="block text-[12.5px] font-medium text-ink mb-1">页脚版权信息</label>
          <NInput v-model:value="siteForm.copyright" placeholder="例如：Powered by LightAgent" />
        </div>
        <div class="flex items-center justify-between p-3 rounded-[8px] bg-subtle border border-line">
          <div>
            <div class="text-[13px] font-medium text-ink">展示工作流执行过程</div>
            <div class="text-[11.5px] text-muted mt-0.5">关闭后，Web 应用用户将只看到最终结果而不显示节点明细</div>
          </div>
          <NSwitch v-model:value="siteForm.show_workflow_steps" :round="false" />
        </div>
      </div>
      <template #footer>
        <NButton @click="siteModalOpen = false">取消</NButton>
        <NButton type="primary" :loading="savingSite" @click="saveSiteSettings">保存设置</NButton>
      </template>
    </VModal>

    <!-- 嵌入网站弹窗 -->
    <VModal v-model:show="embedModalOpen" title="嵌入到网站" subtitle="将以下代码复制到您的网页 HTML 中" :width="560">
      <div class="space-y-3">
        <p class="text-[12.5px] text-muted m-0">
          使用 iframe 方式即可将当前工作流 Web 应用直接嵌入内部系统或第三方门户页面。
        </p>
        <pre class="bg-[#1C1C1E] text-[#E2E8F0] rounded-[10px] p-3.5 text-[12px] overflow-x-auto font-mono m-0">{{ embedCode }}</pre>
      </div>
      <template #footer>
        <NButton @click="embedModalOpen = false">关闭</NButton>
        <NButton type="primary" @click="copyText(embedCode, '嵌入代码已复制')">
          <template #icon><LaIcon name="copy" :size="14" /></template>
          复制代码
        </NButton>
      </template>
    </VModal>

    <!-- API 密钥管理弹窗 -->
    <VModal v-model:show="keysModalOpen" title="API 访问密钥" subtitle="用于调用工作流对外接口的独立密钥" :width="560">
      <div class="space-y-4">
        <div class="flex items-center gap-2">
          <NInput v-model:value="newKeyName" placeholder="密钥名称，如 production" />
          <NButton type="primary" :loading="creatingKey" @click="createKey">
            <template #icon><LaIcon name="plus" :size="14" /></template>
            创建密钥
          </NButton>
        </div>

        <div v-if="keysLoading" class="py-8 flex justify-center"><NSpin /></div>
        <div v-else-if="!keys.length" class="py-6 text-center text-[12.5px] text-muted bg-subtle rounded-[10px] border border-line">
          暂无 API 密钥，点击上方「创建密钥」立即生成。
        </div>
        <div v-else class="divide-y divide-line border border-line rounded-[10px] overflow-hidden">
          <div v-for="k in keys" :key="k.id" class="flex items-center justify-between gap-3 px-3.5 py-2.5 bg-elevated">
            <div class="min-w-0">
              <div class="flex items-center gap-2">
                <LaIcon name="key" :size="14" class="text-primary shrink-0" />
                <span class="text-[13px] font-medium text-ink truncate">{{ k.name }}</span>
                <code class="text-[11.5px] text-muted font-mono">{{ k.key_prefix }}••••••</code>
              </div>
              <div class="text-[11px] text-muted mt-0.5">
                创建于 {{ formatDate(k.created_at) }}
                <span v-if="k.last_used_at"> · 最近使用 {{ formatDate(k.last_used_at) }}</span>
              </div>
            </div>
            <NButton quaternary size="small" @click="deleteKey(k.id)">
              <template #icon><LaIcon name="trash" :size="14" /></template>
            </NButton>
          </div>
        </div>
      </div>
      <template #footer>
        <NButton @click="keysModalOpen = false">关闭</NButton>
      </template>
    </VModal>

    <!-- cURL 调用示例弹窗 -->
    <VModal v-model:show="curlModalOpen" title="API 调用示例" subtitle="仅对已发布快照生效，请替换为有效密钥" :width="620">
      <div class="space-y-3">
        <NTabs v-model:value="curlTab" type="segment" size="small">
          <NTabPane name="sync" tab="阻塞模式 (JSON)" />
          <NTabPane name="stream" tab="流式模式 (SSE)" />
        </NTabs>
        <pre class="bg-[#1C1C1E] text-[#E2E8F0] rounded-[10px] p-3.5 text-[12px] overflow-x-auto font-mono m-0">{{ curlTab === 'sync' ? curlSyncExample : curlStreamExample }}</pre>
        <div class="text-[11.5px] text-muted">
          鉴权请求头支持 <code>Authorization: Bearer &lt;API_KEY&gt;</code> 或 <code>X-API-Key: &lt;API_KEY&gt;</code>。
        </div>
      </div>
      <template #footer>
        <NButton @click="curlModalOpen = false">关闭</NButton>
        <NButton
          type="primary"
          @click="copyText(curlTab === 'sync' ? curlSyncExample : curlStreamExample, '示例代码已复制')"
        >
          <template #icon><LaIcon name="copy" :size="14" /></template>
          复制示例
        </NButton>
      </template>
    </VModal>
  </div>
</template>
