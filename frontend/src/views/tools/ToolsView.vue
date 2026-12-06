<script setup lang="ts">
import { computed, h, onMounted, reactive, ref } from 'vue'
import {
  NButton,
  NDrawer,
  NDrawerContent,
  NDropdown,
  NInput,
  NSelect,
  NSpin,
  NSwitch,
  useDialog,
  useMessage,
} from 'naive-ui'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import { toolApi } from '@/api/knowledge'
import type { Tool, ToolParam } from '@/types'
import VModal from '@/components/common/VModal/index.vue'

const message = useMessage()
const dialog = useDialog()

const loading = ref(true)
const builtin = ref<any[]>([])
const custom = ref<Tool[]>([])
const tab = ref<'all' | 'builtin' | 'custom'>('all')
const keyword = ref('')

const showForm = ref(false)
const saving = ref(false)
const editing = ref<Tool | null>(null)
const form = reactive({
  name: '',
  tool_key: '',
  description: '',
  enabled: true,
  config: {
    url: '',
    method: 'GET',
    headers: '{}',
    query: '{}',
    body: '',
    timeout: 20,
  } as Record<string, any>,
  parameters: [] as ToolParam[],
})

const showTest = ref(false)
const testTarget = ref<{ key: string; id?: string; params: ToolParam[] } | null>(null)
const testArgs = ref<Record<string, any>>({})
const testResult = ref<any>(null)
const testing = ref(false)

const customTotal = computed(() => custom.value.length)
const totalCount = computed(() => builtin.value.length + custom.value.length)

const filteredBuiltin = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) return builtin.value
  return builtin.value.filter(
    (t) =>
      t.name?.toLowerCase().includes(kw) ||
      t.tool_key?.toLowerCase().includes(kw) ||
      (t.description || '').toLowerCase().includes(kw),
  )
})

const filteredCustom = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) return custom.value
  return custom.value.filter(
    (t) =>
      t.name?.toLowerCase().includes(kw) ||
      t.tool_key?.toLowerCase().includes(kw) ||
      (t.description || '').toLowerCase().includes(kw) ||
      (t.config?.url || '').toLowerCase().includes(kw),
  )
})

const hasVisibleItems = computed(() => {
  if (tab.value === 'builtin') return filteredBuiltin.value.length > 0
  if (tab.value === 'custom') return filteredCustom.value.length > 0
  return filteredBuiltin.value.length > 0 || filteredCustom.value.length > 0
})

function builtinMeta(toolKey: string) {
  const map: Record<string, { icon: string; cls: string }> = {
    current_time: { icon: 'clock', cls: 'la-tool-icon--blue' },
    date_calc: { icon: 'history', cls: 'la-tool-icon--indigo' },
    math_calc: { icon: 'function', cls: 'la-tool-icon--violet' },
    http_request: { icon: 'globe', cls: 'la-tool-icon--cyan' },
    json_query: { icon: 'variable', cls: 'la-tool-icon--amber' },
    text_process: { icon: 'fileText', cls: 'la-tool-icon--emerald' },
  }
  return map[toolKey] || { icon: 'tool', cls: 'la-tool-icon--blue' }
}

function httpMethodClass(method?: string) {
  const m = (method || 'GET').toLowerCase()
  if (m === 'post') return 'la-http-method--post'
  if (m === 'put') return 'la-http-method--put'
  if (m === 'delete') return 'la-http-method--delete'
  return 'la-http-method--get'
}

async function toggleEnabled(t: Tool) {
  const next = !t.enabled
  await toolApi.update(t.id, { enabled: next })
  t.enabled = next
  message.success(next ? '已启用工具' : '已禁用工具')
}

function customCardOptions(t: Tool) {
  return [
    { label: '测试工具', key: 'test', icon: () => h(LaIcon, { name: 'play', size: 14 }) },
    { label: '编辑配置', key: 'edit', icon: () => h(LaIcon, { name: 'edit', size: 14 }) },
    {
      label: t.enabled ? '禁用工具' : '启用工具',
      key: 'toggle',
      icon: () => h(LaIcon, { name: t.enabled ? 'stop' : 'check', size: 14 }),
    },
    { type: 'divider', key: 'd1' },
    { label: '删除', key: 'delete', icon: () => h(LaIcon, { name: 'trash', size: 14 }) },
  ]
}

function onCustomCardAction(key: string, t: Tool) {
  if (key === 'test') openTest(t.tool_key, t.parameters, t.id)
  else if (key === 'edit') openEdit(t)
  else if (key === 'toggle') toggleEnabled(t)
  else if (key === 'delete') removeTool(t)
}

async function load() {
  loading.value = true
  try {
    const [b, c] = await Promise.all([toolApi.builtin(), toolApi.list({ page: 1, page_size: 100 })])
    builtin.value = b
    custom.value = c.items.filter((t) => !t.is_builtin)
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = null
  form.name = ''
  form.tool_key = ''
  form.description = ''
  form.enabled = true
  form.config = { url: '', method: 'GET', headers: '{}', query: '{}', body: '', timeout: 20 }
  form.parameters = [{ name: 'keyword', type: 'string', description: '查询关键词', required: true, location: 'query' }]
  showForm.value = true
}

function openEdit(t: Tool) {
  editing.value = t
  form.name = t.name
  form.tool_key = t.tool_key
  form.description = t.description
  form.enabled = t.enabled
  form.config = {
    url: t.config?.url || '',
    method: t.config?.method || 'GET',
    headers: JSON.stringify(t.config?.headers || {}, null, 2),
    query: JSON.stringify(t.config?.query || {}, null, 2),
    body: t.config?.body ? JSON.stringify(t.config.body, null, 2) : '',
    timeout: t.config?.timeout || 20,
  }
  form.parameters = [...(t.parameters || [])]
  showForm.value = true
}

function addParam() {
  form.parameters.push({ name: '', type: 'string', description: '', required: false, location: 'query' })
}

function parseJsonSafe(text: string, label: string) {
  if (!text?.trim()) return {}
  try {
    return JSON.parse(text)
  } catch {
    throw new Error(`${label} 不是合法 JSON`)
  }
}

async function save() {
  if (!form.name.trim() || !form.tool_key.trim()) {
    message.warning('请填写工具名称与标识')
    return
  }
  if (!/^[a-zA-Z_][a-zA-Z0-9_]*$/.test(form.tool_key)) {
    message.warning('工具标识只能包含字母、数字、下划线，且不能以数字开头')
    return
  }
  if (!form.config.url.trim()) {
    message.warning('请填写请求地址')
    return
  }
  let config: Record<string, any>
  try {
    config = {
      url: form.config.url,
      method: form.config.method,
      headers: parseJsonSafe(form.config.headers, 'Headers'),
      query: parseJsonSafe(form.config.query, 'Query 参数'),
      body: form.config.body?.trim() ? parseJsonSafe(form.config.body, 'Body') : null,
      timeout: Number(form.config.timeout) || 20,
    }
  } catch (e: any) {
    message.error(e.message)
    return
  }
  saving.value = true
  try {
    const payload = {
      name: form.name.trim(),
      tool_key: form.tool_key.trim(),
      description: form.description,
      enabled: form.enabled,
      config,
      parameters: form.parameters.filter((p) => p.name),
    }
    if (editing.value) {
      await toolApi.update(editing.value.id, payload as any)
      message.success('已保存')
    } else {
      await toolApi.create(payload as any)
      message.success('工具已创建')
    }
    showForm.value = false
    load()
  } finally {
    saving.value = false
  }
}

function removeTool(t: Tool) {
  dialog.warning({
    title: '删除工具',
    content: `确认删除「${t.name}」？引用它的 Agent 将无法再调用该工具。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      await toolApi.remove(t.id)
      message.success('已删除')
      load()
    },
  })
}

function openTest(key: string, params: ToolParam[], id?: string) {
  testTarget.value = { key, id, params: params || [] }
  testArgs.value = {}
  for (const p of params || []) testArgs.value[p.name] = p.default ?? ''
  testResult.value = null
  showTest.value = true
}

async function runTest() {
  if (!testTarget.value) return
  testing.value = true
  testResult.value = null
  try {
    const args = { ...testArgs.value }
    if (testTarget.value.id) testResult.value = await toolApi.test(testTarget.value.id, args)
    else testResult.value = await toolApi.testBuiltin(testTarget.value.key, args)
  } catch (e: any) {
    testResult.value = { error: e.message }
  } finally {
    testing.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="la-page">
    <PageHeader title="工具管理" subtitle="内置工具与自定义 HTTP API 工具，统一注册到 Tool Registry">
      <template #actions>
        <NButton type="primary" @click="openCreate">
          <template #icon><LaIcon name="plus" :size="14" /></template>
          新建 HTTP 工具
        </NButton>
      </template>
    </PageHeader>

    <!-- 筛选栏 -->
    <div class="flex flex-wrap items-center justify-between gap-3 mb-4">
      <div class="inline-flex items-center p-1 rounded-[8px] bg-inset border border-line">
        <button
          v-for="item in [
            { value: 'all', label: `全部 (${totalCount})` },
            { value: 'builtin', label: `内置工具 (${builtin.length})` },
            { value: 'custom', label: `自定义工具 (${customTotal})` },
          ]"
          :key="item.value"
          type="button"
          class="px-3 py-1 rounded-[6px] text-[12.5px] font-medium transition-[background-color,color] duration-150"
          :class="
            tab === item.value
              ? 'bg-elevated text-ink shadow-xs'
              : 'text-muted hover:text-ink'
          "
          @click="tab = item.value as 'all' | 'builtin' | 'custom'"
        >
          {{ item.label }}
        </button>
      </div>

      <NInput
        v-model:value="keyword"
        placeholder="搜索工具名称、标识或描述"
        clearable
        class="la-search !w-[240px]"
      >
        <template #prefix><LaIcon name="search" :size="14" class="text-muted" /></template>
      </NInput>
    </div>

    <div v-if="loading" class="la-card p-12 flex justify-center"><NSpin /></div>

    <div v-else-if="tab === 'custom' && !custom.length && !keyword.trim()" class="la-card">
      <EmptyState
        icon="globe"
        title="还没有自定义 HTTP 工具"
        description="把任意公网 API 配置成工具，Agent 即可通过 Function Calling 调用（内置 SSRF 防护）"
      >
        <NButton type="primary" @click="openCreate">新建 HTTP 工具</NButton>
      </EmptyState>
    </div>

    <EmptyState
      v-else-if="!hasVisibleItems"
      class="la-card"
      compact
      icon="search"
      title="没有匹配的工具"
      description="尝试切换分类筛选或修改搜索关键词"
    />

    <div v-else class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
      <!-- 内置工具卡片 -->
      <template v-if="tab !== 'custom'">
        <div
          v-for="t in filteredBuiltin"
          :key="`builtin-${t.tool_key}`"
          tabindex="0"
          role="button"
          class="la-resource-card group"
          @click="openTest(t.tool_key, t.parameters)"
          @keydown.enter.self="openTest(t.tool_key, t.parameters)"
          @keydown.space.self.prevent="openTest(t.tool_key, t.parameters)"
        >
          <div class="la-resource-card__body p-5 pb-4 flex-1 flex flex-col">
            <div class="flex items-start gap-3.5">
              <span class="la-resource-card__icon" :class="builtinMeta(t.tool_key).cls">
                <LaIcon :name="builtinMeta(t.tool_key).icon" :size="20" />
              </span>
              <div class="min-w-0 flex-1">
                <div
                  class="text-[15px] font-semibold text-ink tracking-tight leading-[1.35] truncate group-hover:text-primary transition-colors duration-150"
                  :title="t.name"
                >
                  {{ t.name }}
                </div>
                <div class="flex items-center gap-1.5 mt-1 text-[12px] min-w-0">
                  <span class="text-primary font-medium shrink-0">内置</span>
                  <span class="text-muted/50">·</span>
                  <span class="font-mono text-muted truncate" :title="t.tool_key">{{ t.tool_key }}</span>
                </div>
              </div>
            </div>

            <div class="mt-3.5 text-[13px] leading-[1.6] text-ink-2 line-clamp-2 min-h-[41px]">
              {{ t.description }}
            </div>

            <div class="mt-3 flex flex-wrap items-center gap-1.5 min-h-[24px]">
              <template v-if="(t.parameters || []).length">
                <span v-for="p in t.parameters.slice(0, 4)" :key="p.name" class="la-tool-param">
                  <span>{{ p.name }}</span>
                  <span v-if="p.required" class="la-tool-param__req">*</span>
                </span>
                <span v-if="t.parameters.length > 4" class="text-[11px] text-muted">
                  +{{ t.parameters.length - 4 }}
                </span>
              </template>
              <span v-else class="text-[11.5px] text-muted">无需参数</span>
            </div>
          </div>

          <div class="la-resource-card__footer">
            <span class="inline-flex items-center gap-1">
              <LaIcon name="variable" :size="13" class="opacity-75" />
              <span>{{ (t.parameters || []).length }} 参数</span>
            </span>
            <button
              type="button"
              class="la-resource-card__action ml-auto"
              @click.stop="openTest(t.tool_key, t.parameters)"
              @keydown.stop
            >
              <LaIcon name="play" :size="12.5" />
              <span>测试</span>
            </button>
          </div>
        </div>
      </template>

      <!-- 自定义 HTTP 工具卡片 -->
      <template v-if="tab !== 'builtin'">
        <div
          v-for="t in filteredCustom"
          :key="`custom-${t.id}`"
          tabindex="0"
          role="button"
          class="la-resource-card group"
          :class="{ 'la-resource-card--muted': !t.enabled }"
          @click="openEdit(t)"
          @keydown.enter.self="openEdit(t)"
          @keydown.space.self.prevent="openEdit(t)"
        >
          <div class="la-resource-card__body p-5 pb-4 flex-1 flex flex-col">
            <div class="flex items-start gap-3.5">
              <span
                class="la-resource-card__icon"
                :class="t.enabled ? 'la-tool-icon--amber' : 'la-tool-icon--muted'"
              >
                <LaIcon name="globe" :size="20" />
              </span>
              <div class="min-w-0 flex-1">
                <div
                  class="text-[15px] font-semibold text-ink tracking-tight leading-[1.35] truncate group-hover:text-primary transition-colors duration-150"
                  :title="t.name"
                >
                  {{ t.name }}
                </div>
                <div class="flex items-center gap-1.5 mt-1 text-[12px] min-w-0">
                  <span class="text-ink-2 font-medium shrink-0">HTTP</span>
                  <span class="text-muted/50">·</span>
                  <span class="font-mono text-muted truncate" :title="t.tool_key">{{ t.tool_key }}</span>
                  <span class="text-muted/50">·</span>
                  <span
                    class="inline-flex items-center gap-1.5 shrink-0"
                    :style="{ color: t.enabled ? 'var(--la-success-text)' : 'var(--la-text-3)' }"
                  >
                    <span
                      class="w-1.5 h-1.5 rounded-full"
                      :style="{ background: t.enabled ? 'var(--la-success-text)' : 'var(--la-text-3)' }"
                    />
                    <span>{{ t.enabled ? '已启用' : '已禁用' }}</span>
                  </span>
                </div>
              </div>
              <div @click.stop @keydown.stop>
                <NDropdown :options="customCardOptions(t)" trigger="click" @select="(k: string) => onCustomCardAction(k, t)">
                  <button
                    type="button"
                    class="w-7 h-7 rounded-[7px] flex items-center justify-center text-muted opacity-75 group-hover:opacity-100 focus-within:opacity-100 hover:bg-inset hover:text-ink"
                    aria-label="更多操作"
                  >
                    <LaIcon name="more" :size="15" />
                  </button>
                </NDropdown>
              </div>
            </div>

            <div
              class="mt-3.5 text-[13px] leading-[1.6] line-clamp-2 min-h-[41px]"
              :class="t.description ? 'text-ink-2' : 'text-muted/75'"
            >
              {{ t.description || '自定义 HTTP API 工具，可供 Agent 通过 Function Calling 调用' }}
            </div>

            <div
              class="mt-3 la-tool-endpoint"
              :title="`${t.config?.method || 'GET'} ${t.config?.url || ''}`"
            >
              <span class="la-http-method" :class="httpMethodClass(t.config?.method)">
                {{ (t.config?.method || 'GET').toUpperCase() }}
              </span>
              <span class="truncate">{{ t.config?.url || '未配置请求地址' }}</span>
            </div>
          </div>

          <div class="la-resource-card__footer">
            <span class="inline-flex items-center gap-1">
              <LaIcon name="variable" :size="13" class="opacity-75" />
              <span>{{ (t.parameters || []).length }} 参数</span>
            </span>
            <span class="inline-flex items-center gap-1">
              <LaIcon name="clock" :size="13" class="opacity-75" />
              <span>{{ t.config?.timeout || 20 }}s</span>
            </span>
            <button
              type="button"
              class="la-resource-card__action ml-auto"
              @click.stop="openTest(t.tool_key, t.parameters, t.id)"
              @keydown.stop
            >
              <LaIcon name="play" :size="12.5" />
              <span>测试</span>
            </button>
          </div>
        </div>
      </template>
    </div>

    <!-- 工具表单 -->
    <NDrawer v-model:show="showForm" :width="620" placement="right">
      <NDrawerContent :title="editing ? '编辑工具' : '新建 HTTP 工具'" closable>
        <div class="space-y-3">
          <div class="grid grid-cols-2 gap-3">
            <div>
              <div class="text-[12.5px] text-muted mb-1">工具名称</div>
              <NInput v-model:value="form.name" placeholder="例如：天气查询" />
            </div>
            <div>
              <div class="text-[12.5px] text-muted mb-1">工具标识（函数名）</div>
              <NInput v-model:value="form.tool_key" placeholder="get_weather" :disabled="!!editing" />
            </div>
          </div>
          <div>
            <div class="text-[12.5px] text-muted mb-1">工具描述（模型据此决定何时调用）</div>
            <NInput v-model:value="form.description" type="textarea" :rows="2" placeholder="查询指定城市的实时天气" />
          </div>
          <div class="grid grid-cols-[1fr_120px] gap-3">
            <div>
              <div class="text-[12.5px] text-muted mb-1">请求地址（支持变量占位）</div>
              <NInput v-model:value="form.config.url" placeholder="https://api.example.com/weather?city={{city}}" />
            </div>
            <div>
              <div class="text-[12.5px] text-muted mb-1">Method</div>
              <NSelect
                v-model:value="form.config.method"
                :options="['GET', 'POST', 'PUT', 'DELETE'].map((m) => ({ label: m, value: m }))"
              />
            </div>
          </div>
          <div>
            <div class="text-[12.5px] text-muted mb-1">Headers（JSON）</div>
            <NInput v-model:value="form.config.headers" type="textarea" :rows="2" class="font-mono" />
          </div>
          <div>
            <div class="text-[12.5px] text-muted mb-1">Query 参数（JSON，支持变量占位）</div>
            <NInput v-model:value="form.config.query" type="textarea" :rows="2" class="font-mono" />
          </div>
          <div>
            <div class="text-[12.5px] text-muted mb-1">Body（JSON，POST/PUT 使用）</div>
            <NInput v-model:value="form.config.body" type="textarea" :rows="3" class="font-mono" />
          </div>

          <div>
            <div class="flex items-center justify-between mb-1">
              <span class="text-[12.5px] text-muted">参数定义（自动转换为 Function Calling Schema）</span>
              <NButton quaternary @click="addParam">
                <template #icon><LaIcon name="plus" :size="12" /></template>
                添加参数
              </NButton>
            </div>
            <div class="space-y-2">
              <div v-for="(p, i) in form.parameters" :key="i" class="flex items-center gap-1.5">
                <NInput v-model:value="p.name" placeholder="参数名" class="!w-[110px]" />
                <NSelect
                  v-model:value="p.type"
                  class="!w-[92px]"
                  :options="['string', 'number', 'integer', 'boolean'].map((t) => ({ label: t, value: t }))"
                />
                <NInput v-model:value="p.description" placeholder="描述" />
                <NSwitch v-model:value="p.required" :round="false" />
                <NButton quaternary @click="form.parameters.splice(i, 1)">
                  <template #icon><LaIcon name="close" :size="12" /></template>
                </NButton>
              </div>
            </div>
          </div>

          <div class="flex items-center justify-between">
            <span class="text-[12.5px] text-ink">启用该工具</span>
            <NSwitch v-model:value="form.enabled" :round="false" />
          </div>
        </div>
        <template #footer>
          <div class="flex justify-end gap-2">
            <NButton @click="showForm = false">取消</NButton>
            <NButton type="primary" :loading="saving" @click="save">保存</NButton>
          </div>
        </template>
      </NDrawerContent>
    </NDrawer>

    <!-- 测试 -->
    <VModal v-model:show="showTest" :title="`测试工具：${testTarget?.key || ''}`" :width="560">
      <div class="space-y-2.5">
        <div v-for="p in testTarget?.params || []" :key="p.name">
          <div class="text-[12.5px] text-muted mb-1">{{ p.name }}（{{ p.type }}{{ p.required ? '，必填' : '' }}）</div>
          <NInput v-model:value="testArgs[p.name]" :placeholder="p.description" />
        </div>
        <div v-if="!(testTarget?.params || []).length" class="text-[12.5px] text-muted">该工具无需参数</div>
        <NButton type="primary" :loading="testing" @click="runTest">执行测试</NButton>
        <div v-if="testResult" class="bg-[#1C1C1E] text-[#E2E8F0] rounded-[8px] p-3 text-[11.5px] font-mono max-h-[260px] overflow-auto whitespace-pre-wrap">
{{ JSON.stringify(testResult, null, 2) }}
        </div>
      </div>
    </VModal>
  </div>
</template>
