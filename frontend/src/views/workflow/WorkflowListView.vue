<script setup lang="ts">
import { computed, h, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NButton, NDropdown, NInput, NSpin, useDialog, useMessage } from 'naive-ui'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import CreateWorkflowModal from '@/components/workflow/CreateWorkflowModal.vue'
import { workflowApi } from '@/api/workflows'
import type { Workflow, WorkflowMode } from '@/types'
import { formatDate } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const message = useMessage()
const dialog = useDialog()

const loading = ref(true)
const rows = ref<Workflow[]>([])
const keyword = ref('')
const modeFilter = ref<'all' | WorkflowMode>('all')
const showCreate = ref(false)
const createDefaultMode = ref<WorkflowMode>('chatflow')
const dslInput = ref<HTMLInputElement | null>(null)

const filteredRows = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return rows.value.filter((w) => {
    const m = w.mode || 'workflow'
    if (modeFilter.value !== 'all' && m !== modeFilter.value) return false
    if (kw && !w.name.toLowerCase().includes(kw) && !(w.description || '').toLowerCase().includes(kw)) return false
    return true
  })
})

async function load() {
  loading.value = true
  try {
    const res = await workflowApi.list({ page: 1, page_size: 100 })
    rows.value = res.items
  } finally {
    loading.value = false
  }
}

function openCreate(mode: WorkflowMode = 'chatflow') {
  createDefaultMode.value = mode
  showCreate.value = true
}

function onCreated(wf: Workflow) {
  message.success('工作流已创建')
  router.push(`/workflows/${wf.id}`)
}

async function duplicate(wf: Workflow) {
  const copy = await workflowApi.duplicate(wf.id)
  message.success('已复制工作流')
  rows.value.unshift(copy)
}

async function exportDsl(wf: Workflow) {
  const detail = await workflowApi.detail(wf.id)
  const blob = new Blob([JSON.stringify(detail, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${wf.name || 'workflow'}.dsl.json`
  a.click()
  URL.revokeObjectURL(url)
  message.success('已导出 DSL 文件')
}

async function onImportDsl(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (!file) return
  try {
    const text = await file.text()
    const parsed = JSON.parse(text)
    if (!parsed.graph || !Array.isArray(parsed.graph.nodes)) {
      message.error('DSL 文件格式无效，缺少 graph.nodes')
      return
    }
    const wf = await workflowApi.create({
      name: `${parsed.name || file.name.replace(/\.json$/i, '')} (导入)`,
      description: parsed.description || '',
      mode: parsed.mode === 'chatflow' ? 'chatflow' : 'workflow',
      icon: parsed.icon || '⚡',
      icon_bg: parsed.icon_bg || '#EEF2FF',
      graph: parsed.graph,
      features: parsed.features || {},
      environment_variables: parsed.environment_variables || [],
      conversation_variables: parsed.conversation_variables || [],
    })
    message.success('DSL 导入成功')
    router.push(`/workflows/${wf.id}`)
  } catch {
    message.error('解析 DSL 文件失败，请确认是有效的 JSON 文件')
  } finally {
    if (dslInput.value) dslInput.value.value = ''
  }
}

function remove(wf: Workflow) {
  dialog.warning({
    title: '删除工作流',
    content: `确认删除「${wf.name}」？运行记录与版本历史将一并删除。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      await workflowApi.remove(wf.id)
      message.success('已删除')
      load()
    },
  })
}

function cardOptions(wf: Workflow) {
  const items: any[] = [
    { label: '编辑工作流', key: 'edit', icon: () => h(LaIcon, { name: 'edit', size: 14 }) },
  ]
  if (wf.status === 'published' && wf.webapp_path && wf.site_enabled !== false) {
    items.push({
      label: '打开 Web 应用',
      key: 'webapp',
      icon: () => h(LaIcon, { name: 'shareBox', size: 14 }),
    })
  }
  items.push(
    { label: '复制', key: 'duplicate', icon: () => h(LaIcon, { name: 'copy', size: 14 }) },
    { label: '导出 DSL', key: 'export', icon: () => h(LaIcon, { name: 'download', size: 14 }) },
    { type: 'divider', key: 'd1' },
    { label: '删除', key: 'delete', icon: () => h(LaIcon, { name: 'trash', size: 14 }) },
  )
  return items
}

function onCardAction(key: string, wf: Workflow) {
  if (key === 'edit') router.push(`/workflows/${wf.id}`)
  else if (key === 'webapp' && wf.webapp_path) window.open(`${window.location.origin}${wf.webapp_path}`, '_blank', 'noopener,noreferrer')
  else if (key === 'duplicate') duplicate(wf)
  else if (key === 'export') exportDsl(wf)
  else if (key === 'delete') remove(wf)
}

onMounted(async () => {
  await load()
  const q = route.query.create as string | undefined
  if (q) {
    openCreate(q === 'workflow' ? 'workflow' : 'chatflow')
    router.replace({ path: '/workflows' })
  }
})
</script>

<template>
  <div class="la-page">
    <PageHeader title="工作流" subtitle="可视化编排对话工作流 (Chatflow) 与编排工作流 (Workflow)">
      <template #actions>
        <NButton @click="dslInput?.click()">
          <template #icon><LaIcon name="upload" :size="14" /></template>
          导入 DSL
        </NButton>
        <input ref="dslInput" type="file" accept=".json" class="hidden" @change="onImportDsl" />
        <NButton type="primary" @click="openCreate('chatflow')">
          <template #icon><LaIcon name="plus" :size="14" /></template>
          创建工作流
        </NButton>
      </template>
    </PageHeader>

    <!-- Dify 风格筛选栏 -->
    <div class="flex flex-wrap items-center justify-between gap-3 mb-4">
      <div class="inline-flex items-center p-1 rounded-[8px] bg-inset border border-line">
        <button
          v-for="item in [
            { value: 'all', label: '全部' },
            { value: 'chatflow', label: '对话工作流' },
            { value: 'workflow', label: '编排工作流' },
          ]"
          :key="item.value"
          type="button"
          class="px-3 py-1 rounded-[6px] text-[12.5px] font-medium transition-[background-color,color] duration-150"
          :class="
            modeFilter === item.value
              ? 'bg-elevated text-ink shadow-xs'
              : 'text-muted hover:text-ink'
          "
          @click="modeFilter = item.value as any"
        >
          {{ item.label }}
        </button>
      </div>

      <NInput
        v-model:value="keyword"
        placeholder="搜索工作流名称或描述"
        clearable
        class="la-search !w-[240px]"
      >
        <template #prefix><LaIcon name="search" :size="14" class="text-muted" /></template>
      </NInput>
    </div>

    <div v-if="loading" class="la-card p-12 flex justify-center"><NSpin /></div>

    <div v-else class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3.5">
      <!-- Dify 首格：快速创建卡片 -->
      <div class="la-card p-4 flex flex-col justify-between min-h-[156px] bg-subtle/40 border-dashed">
        <div>
          <div class="text-[12.5px] font-semibold text-ink-2 mb-2.5">创建工作流</div>
          <div class="space-y-1.5">
            <button
              type="button"
              class="w-full flex items-center gap-2 px-2.5 py-2 rounded-[8px] text-[13px] text-ink hover:bg-elevated border border-transparent hover:border-line transition-[background-color,border-color] duration-150"
              @click="openCreate('chatflow')"
            >
              <LaIcon name="chatSmile" :size="15" class="text-primary" />
              <span>新建对话工作流 (Chatflow)</span>
            </button>
            <button
              type="button"
              class="w-full flex items-center gap-2 px-2.5 py-2 rounded-[8px] text-[13px] text-ink hover:bg-elevated border border-transparent hover:border-line transition-[background-color,border-color] duration-150"
              @click="openCreate('workflow')"
            >
              <LaIcon name="flow" :size="15" style="color: #6172f3" />
              <span>新建编排工作流 (Workflow)</span>
            </button>
          </div>
        </div>
        <div class="pt-2.5 mt-2 border-t border-line">
          <button
            type="button"
            class="inline-flex items-center gap-1.5 text-[12px] text-muted hover:text-primary"
            @click="dslInput?.click()"
          >
            <LaIcon name="upload" :size="13" />
            导入 DSL 文件
          </button>
        </div>
      </div>

      <!-- 工作流卡片 -->
      <div
        v-for="wf in filteredRows"
        :key="wf.id"
        class="la-card p-4 min-h-[156px] flex flex-col justify-between hover:border-primary/45 hover:shadow-card transition-[border-color,box-shadow] duration-150 cursor-pointer group"
        @click="router.push(`/workflows/${wf.id}`)"
      >
        <div>
          <div class="flex items-start gap-3">
            <span
              class="w-10 h-10 rounded-[10px] shrink-0 flex items-center justify-center text-[19px] border border-black/5"
              :style="{ background: wf.icon_bg || (wf.mode === 'chatflow' ? '#E0F2FE' : '#EEF2FF') }"
            >
              {{ wf.icon || (wf.mode === 'chatflow' ? '💬' : '⚡') }}
            </span>
            <div class="min-w-0 flex-1">
              <div class="text-[14px] font-semibold text-ink truncate">{{ wf.name }}</div>
              <div class="flex items-center gap-1.5 mt-0.5">
                <span
                  class="text-[10.5px] font-medium px-1.5 py-0.5 rounded"
                  :style="
                    wf.mode === 'chatflow'
                      ? { background: 'var(--la-info-bg)', color: 'var(--la-info-text)' }
                      : { background: 'rgba(97,114,243,0.12)', color: '#6172F3' }
                  "
                >
                  {{ wf.mode === 'chatflow' ? '对话工作流' : '编排工作流' }}
                </span>
                <StatusTag :status="wf.status" />
              </div>
            </div>
            <div @click.stop>
              <NDropdown :options="cardOptions(wf)" trigger="click" @select="(k: string) => onCardAction(k, wf)">
                <button
                  type="button"
                  class="w-7 h-7 rounded-md flex items-center justify-center text-muted hover:bg-inset hover:text-ink"
                  aria-label="更多操作"
                >
                  <LaIcon name="more" :size="15" />
                </button>
              </NDropdown>
            </div>
          </div>

          <div class="text-[12.5px] text-muted line-clamp-2 mt-3 leading-[1.5]">
            {{ wf.description || '点击进入画布可视化编排节点、调试预览与发布版本' }}
          </div>
        </div>

        <div class="flex items-center justify-between mt-3 pt-3 border-t border-line text-[11.5px] text-muted">
          <span>{{ wf.graph?.node_count ?? wf.graph?.nodes?.length ?? 0 }} 节点 · v{{ wf.version }}</span>
          <span>运行 {{ wf.run_count || 0 }} 次</span>
          <span>{{ formatDate(wf.updated_at, false) }}</span>
        </div>
      </div>
    </div>

    <EmptyState
      v-if="!loading && !filteredRows.length && rows.length > 0"
      class="la-card mt-3"
      compact
      icon="search"
      title="没有匹配的工作流"
      description="尝试切换类型筛选或修改搜索关键词"
    />

    <CreateWorkflowModal
      v-model:show="showCreate"
      :default-mode="createDefaultMode"
      @created="onCreated"
    />
  </div>
</template>
