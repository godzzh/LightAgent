<script setup lang="ts">
import { computed, h, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  NButton,
  NDrawer,
  NDrawerContent,
  NDropdown,
  NInput,
  NInputNumber,
  NPagination,
  NSelect,
  NSlider,
  NSpin,
  NSwitch,
  useDialog,
  useMessage,
} from 'naive-ui'
import StatusTag from '@/components/common/StatusTag.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import VModal from '@/components/common/VModal/index.vue'
import { knowledgeApi, modelApi } from '@/api/knowledge'
import type { Dataset, DatasetQueryItem, KDocument, ModelConfig, RetrieveHit, Segment } from '@/types'
import { formatDate, formatSize } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const message = useMessage()
const dialog = useDialog()

const datasetId = computed(() => route.params.id as string)
const sidebarCollapsed = ref(localStorage.getItem('la-kb-sidebar-collapsed') === 'yes')

function toggleSidebar() {
  sidebarCollapsed.value = !sidebarCollapsed.value
  localStorage.setItem('la-kb-sidebar-collapsed', sidebarCollapsed.value ? 'yes' : 'no')
}
const activeSection = ref<'documents' | 'hitTesting' | 'settings'>(
  (route.query.tab as any) === 'settings'
    ? 'settings'
    : (route.query.tab as any) === 'hitTesting'
      ? 'hitTesting'
      : 'documents',
)

const dataset = ref<Dataset | null>(null)
const embedModels = ref<ModelConfig[]>([])

// ==================== 1. 文档列表 & 分段详情 ====================
const documents = ref<KDocument[]>([])
const docsLoading = ref(true)
const docKeyword = ref('')
const docStatusFilter = ref('')
const docSort = ref('-created_at')
let pollTimer: number | null = null

// 重命名文档弹窗
const renameDocModal = ref(false)
const renameDocTarget = ref<KDocument | null>(null)
const renameDocName = ref('')

// 文档分段详情视图（1:1 Dify Document Detail）
const activeDoc = ref<KDocument | null>(null)
const segments = ref<Segment[]>([])
const segTotal = ref(0)
const segPage = ref(1)
const segKeyword = ref('')
const segEnabledFilter = ref<string>('all')
const segLoading = ref(false)
const showDocMeta = ref(true)

// 新增/编辑分段抽屉
const segDrawerOpen = ref(false)
const segEditingId = ref<string | null>(null)
const segSaving = ref(false)
const segForm = reactive({ content: '', keywordsText: '' })

// ==================== 2. 召回测试 (Hit Testing) ====================
const retrieveQuery = ref('')
const retrieving = ref(false)
const hits = ref<RetrieveHit[]>([])
const retrieveMsg = ref('')
const queryHistory = ref<DatasetQueryItem[]>([])
const hitConfigModal = ref(false)
const hitDetailModal = ref(false)
const activeHit = ref<RetrieveHit | null>(null)
const hitConfig = reactive({
  search_method: 'hybrid_search' as 'semantic_search' | 'full_text_search' | 'hybrid_search',
  top_k: 4,
  score_threshold_enabled: true,
  score_threshold: 0.3,
  weights: 0.7,
})

// ==================== 3. 设置表单 ====================
const savingSettings = ref(false)
const settingsForm = reactive({
  name: '',
  description: '',
  icon: '📙',
  icon_bg: '#FFF4ED',
  indexing_technique: 'high_quality' as 'high_quality' | 'economy',
  embedding_model_id: null as string | null,
  split_strategy: 'paragraph' as 'fixed' | 'paragraph' | 'heading' | 'separator',
  chunk_size: 500,
  chunk_overlap: 50,
  search_method: 'hybrid_search' as 'semantic_search' | 'full_text_search' | 'hybrid_search',
  top_k: 4,
  score_threshold_enabled: true,
  score_threshold: 0.3,
  weights: 0.7,
})

const embedOptions = computed(() =>
  embedModels.value.map((m) => ({ label: `${m.display_name} · ${m.model_name}`, value: m.id })),
)

const searchMethodLabel: Record<string, string> = {
  semantic_search: '向量检索',
  full_text_search: '全文检索',
  hybrid_search: '混合检索',
}

async function loadDataset() {
  const ds = await knowledgeApi.dataset(datasetId.value)
  dataset.value = ds
  const rm = ds.retrieval_model || ({} as any)
  hitConfig.search_method =
    ds.indexing_technique === 'economy' ? 'full_text_search' : rm.search_method || 'hybrid_search'
  hitConfig.top_k = rm.top_k ?? 4
  hitConfig.score_threshold_enabled = rm.score_threshold_enabled !== false
  hitConfig.score_threshold = rm.score_threshold ?? 0.3
  hitConfig.weights = rm.weights ?? 0.7

  settingsForm.name = ds.name
  settingsForm.description = ds.description || ''
  settingsForm.icon = ds.icon || '📙'
  settingsForm.icon_bg = ds.icon_bg || '#FFF4ED'
  settingsForm.indexing_technique = ds.indexing_technique || 'high_quality'
  settingsForm.embedding_model_id = ds.embedding_model_id || null
  settingsForm.split_strategy = ds.split_strategy || 'paragraph'
  settingsForm.chunk_size = ds.chunk_size || 500
  settingsForm.chunk_overlap = ds.chunk_overlap || 50
  settingsForm.search_method = hitConfig.search_method
  settingsForm.top_k = hitConfig.top_k
  settingsForm.score_threshold_enabled = hitConfig.score_threshold_enabled
  settingsForm.score_threshold = hitConfig.score_threshold
  settingsForm.weights = hitConfig.weights
}

async function loadDocs(silent = false) {
  if (!silent) docsLoading.value = true
  try {
    const res = await knowledgeApi.documents(datasetId.value, {
      page: 1,
      page_size: 100,
      keyword: docKeyword.value || undefined,
      status: docStatusFilter.value || undefined,
      sort: docSort.value,
    })
    documents.value = res.items
  } finally {
    docsLoading.value = false
  }
}

async function loadQueries() {
  const res = await knowledgeApi.queries(datasetId.value, { page: 1, page_size: 20 })
  queryHistory.value = res.items
}

async function toggleDocEnabled(doc: KDocument, val: boolean) {
  await knowledgeApi.updateDocument(doc.id, { enabled: val })
  doc.enabled = val
  message.success(val ? '文档已启用' : '文档已禁用')
}

function openRenameDoc(doc: KDocument) {
  renameDocTarget.value = doc
  renameDocName.value = doc.name
  renameDocModal.value = true
}

async function saveRenameDoc() {
  if (!renameDocTarget.value || !renameDocName.value.trim()) return
  await knowledgeApi.updateDocument(renameDocTarget.value.id, { name: renameDocName.value.trim() })
  renameDocModal.value = false
  message.success('已重命名')
  loadDocs(true)
}

async function reindexDoc(doc: KDocument) {
  await knowledgeApi.reindex(doc.id)
  message.success('已重新加入索引队列')
  loadDocs(true)
}

function removeDoc(doc: KDocument) {
  dialog.warning({
    title: '删除文档',
    content: `确认删除「${doc.name}」及其所有分段？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      await knowledgeApi.deleteDocument(doc.id)
      message.success('已删除')
      if (activeDoc.value?.id === doc.id) activeDoc.value = null
      await Promise.all([loadDocs(true), loadDataset()])
    },
  })
}

function docActionOptions() {
  return [
    { label: '重命名', key: 'rename', icon: () => h(LaIcon, { name: 'edit', size: 13 }) },
    { label: '重新索引', key: 'reindex', icon: () => h(LaIcon, { name: 'refresh', size: 13 }) },
    { type: 'divider', key: 'd1' },
    { label: '删除', key: 'delete', icon: () => h(LaIcon, { name: 'trash', size: 13 }) },
  ]
}

function onDocAction(key: string, doc: KDocument) {
  if (key === 'rename') openRenameDoc(doc)
  else if (key === 'reindex') reindexDoc(doc)
  else if (key === 'delete') removeDoc(doc)
}

async function openDocDetail(doc: KDocument) {
  activeDoc.value = doc
  segPage.value = 1
  segKeyword.value = ''
  segEnabledFilter.value = 'all'
  await loadSegments()
}

async function loadSegments() {
  if (!activeDoc.value) return
  segLoading.value = true
  try {
    const res = await knowledgeApi.segments(activeDoc.value.id, {
      page: segPage.value,
      page_size: 20,
      keyword: segKeyword.value || undefined,
      enabled: segEnabledFilter.value === 'all' ? undefined : segEnabledFilter.value === 'enabled',
    })
    segments.value = res.items
    segTotal.value = res.total
  } finally {
    segLoading.value = false
  }
}

function openCreateSegment() {
  segEditingId.value = null
  segForm.content = ''
  segForm.keywordsText = ''
  segDrawerOpen.value = true
}

function openEditSegment(seg: Segment) {
  segEditingId.value = seg.id
  segForm.content = seg.content
  segForm.keywordsText = (seg.keywords || []).join(', ')
  segDrawerOpen.value = true
}

async function saveSegment() {
  if (!activeDoc.value || !segForm.content.trim()) {
    message.warning('分段内容不能为空')
    return
  }
  const keywords = segForm.keywordsText
    .split(/[,，\n]/)
    .map((s) => s.trim())
    .filter(Boolean)
  segSaving.value = true
  try {
    if (segEditingId.value) {
      await knowledgeApi.updateSegment(segEditingId.value, { content: segForm.content.trim(), keywords })
      message.success('分段已更新')
    } else {
      await knowledgeApi.createSegment(activeDoc.value.id, { content: segForm.content.trim(), keywords })
      message.success('分段已添加')
    }
    segDrawerOpen.value = false
    await Promise.all([loadSegments(), loadDataset()])
  } finally {
    segSaving.value = false
  }
}

async function toggleSegmentEnabled(seg: Segment, val: boolean) {
  await knowledgeApi.updateSegment(seg.id, { enabled: val })
  seg.enabled = val
}

function removeSegment(seg: Segment) {
  dialog.warning({
    title: '删除分段',
    content: `确认删除 #Chunk-${seg.position + 1}？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      await knowledgeApi.deleteSegment(seg.id)
      message.success('已删除分段')
      await Promise.all([loadSegments(), loadDataset()])
    },
  })
}

async function runHitTesting() {
  if (!retrieveQuery.value.trim()) {
    message.warning('请输入测试文本')
    return
  }
  retrieving.value = true
  retrieveMsg.value = ''
  try {
    const res = await knowledgeApi.retrieve({
      query: retrieveQuery.value.trim(),
      dataset_ids: [datasetId.value],
      top_k: hitConfig.top_k,
      threshold: hitConfig.score_threshold,
      search_method: hitConfig.search_method,
      weights: hitConfig.weights,
      score_threshold_enabled: hitConfig.score_threshold_enabled,
      record_query: true,
    })
    hits.value = res.results
    retrieveMsg.value = res.fallback ? res.message || '已降级为全文关键词检索' : ''
    loadQueries()
  } finally {
    retrieving.value = false
  }
}

async function saveSettings() {
  if (!settingsForm.name.trim()) {
    message.warning('知识库名称不能为空')
    return
  }
  savingSettings.value = true
  try {
    await knowledgeApi.updateDataset(datasetId.value, {
      name: settingsForm.name.trim(),
      description: settingsForm.description.trim(),
      icon: settingsForm.icon,
      icon_bg: settingsForm.icon_bg,
      indexing_technique: settingsForm.indexing_technique,
      embedding_model_id: settingsForm.indexing_technique === 'high_quality' ? settingsForm.embedding_model_id : null,
      split_strategy: settingsForm.split_strategy,
      chunk_size: settingsForm.chunk_size,
      chunk_overlap: settingsForm.chunk_overlap,
      retrieval_model: {
        search_method: settingsForm.indexing_technique === 'economy' ? 'full_text_search' : settingsForm.search_method,
        top_k: settingsForm.top_k,
        score_threshold_enabled: settingsForm.score_threshold_enabled,
        score_threshold: settingsForm.score_threshold,
        weights: settingsForm.weights,
      },
    })
    message.success('知识库设置已保存')
    await loadDataset()
  } finally {
    savingSettings.value = false
  }
}

watch(activeSection, (v) => {
  activeDoc.value = null
  if (v === 'hitTesting') loadQueries()
})

onMounted(async () => {
  const models = await modelApi.available()
  embedModels.value = models.filter((m) => m.model_type === 'embedding')
  await Promise.all([loadDataset(), loadDocs(), loadQueries()])
  pollTimer = window.setInterval(async () => {
    if (documents.value.some((d) => ['waiting', 'parsing', 'splitting', 'indexing'].includes(d.status))) {
      await loadDocs(true)
      await loadDataset()
    }
  }, 2200)
})

onBeforeUnmount(() => {
  if (pollTimer) window.clearInterval(pollTimer)
})
</script>

<template>
  <div class="h-full flex bg-elevated overflow-hidden">
    <!-- 1:1 Dify 左侧知识库二级导航栏 -->
    <aside
      class="shrink-0 h-full border-r border-line bg-subtle/45 flex flex-col transition-[width] duration-200 select-none overflow-hidden"
      :class="sidebarCollapsed ? 'w-[64px]' : 'w-[228px]'"
    >
      <div
        class="border-b border-line flex items-center"
        :class="sidebarCollapsed ? 'flex-col justify-center gap-1.5 py-2.5 px-2' : 'justify-between gap-2 p-3'"
      >
        <button
          type="button"
          class="flex items-center min-w-0 text-left text-muted hover:text-primary transition-colors"
          :class="sidebarCollapsed ? 'justify-center' : 'gap-2'"
          title="返回知识库列表"
          aria-label="返回知识库列表"
          @click="router.push('/knowledge')"
        >
          <span class="w-7 h-7 rounded-[7px] bg-elevated border border-line flex items-center justify-center shrink-0">
            <LaIcon name="chevronLeft" :size="15" />
          </span>
          <span v-if="!sidebarCollapsed" class="text-[12.5px] font-medium truncate">返回知识库</span>
        </button>
        <button
          type="button"
          class="w-7 h-7 rounded-[7px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset transition-colors shrink-0"
          :title="sidebarCollapsed ? '展开菜单' : '收起菜单'"
          :aria-label="sidebarCollapsed ? '展开菜单' : '收起菜单'"
          @click="toggleSidebar"
        >
          <LaIcon name="sidebar" :size="15" />
        </button>
      </div>

      <!-- 知识库摘要 -->
      <div v-if="dataset" class="border-b border-line" :class="sidebarCollapsed ? 'py-2.5 px-2' : 'p-3'">
        <div class="flex items-center" :class="sidebarCollapsed ? 'justify-center' : 'gap-2.5'">
          <span
            class="w-9 h-9 rounded-[9px] shrink-0 flex items-center justify-center text-[18px] border border-black/5"
            :style="{ background: dataset.icon_bg || '#FFF4ED' }"
            :title="sidebarCollapsed ? dataset.name : undefined"
          >
            {{ dataset.icon || '📙' }}
          </span>
          <div v-if="!sidebarCollapsed" class="min-w-0 flex-1">
            <div class="text-[13.5px] font-semibold text-ink truncate">{{ dataset.name }}</div>
            <div class="text-[11px] text-muted mt-0.5">
              {{ dataset.indexing_technique === 'economy' ? '经济型索引' : '高质量索引' }}
            </div>
          </div>
        </div>
        <div v-if="!sidebarCollapsed && dataset.description" class="text-[11.5px] text-muted line-clamp-2 mt-2 leading-[1.45]">
          {{ dataset.description }}
        </div>
      </div>

      <!-- 导航菜单 -->
      <nav class="p-2 space-y-1 flex-1">
        <button
          v-for="nav in [
            { key: 'documents', label: '文档', icon: 'fileText' },
            { key: 'hitTesting', label: '召回测试', icon: 'focus' },
            { key: 'settings', label: '设置', icon: 'sliders' },
          ]"
          :key="nav.key"
          type="button"
          class="w-full flex items-center h-9 rounded-[8px] text-[13px] font-medium transition-colors duration-150"
          :class="[
            sidebarCollapsed ? 'justify-center px-0' : 'gap-2.5 px-2.5',
            activeSection === nav.key
              ? 'bg-primary/10 text-primary font-semibold'
              : 'text-ink-2 hover:bg-inset hover:text-ink',
          ]"
          :title="sidebarCollapsed ? nav.label : undefined"
          @click="activeSection = nav.key as any"
        >
          <LaIcon :name="nav.icon" :size="16" class="shrink-0" />
          <span v-if="!sidebarCollapsed" class="truncate">{{ nav.label }}</span>
        </button>
      </nav>

      <!-- 底部统计 -->
      <div v-if="!sidebarCollapsed && dataset" class="p-3 border-t border-line text-[11.5px] text-muted space-y-1">
        <div class="flex justify-between">
          <span>文档数</span>
          <span class="text-ink font-medium tabular-nums">{{ dataset.doc_count }}</span>
        </div>
        <div class="flex justify-between">
          <span>总分段数</span>
          <span class="text-ink font-medium tabular-nums">{{ dataset.segment_count }}</span>
        </div>
      </div>
    </aside>

    <!-- 右侧主内容区 -->
    <div class="flex-1 min-w-0 h-full flex flex-col overflow-hidden">
      <!-- ==================== VIEW 1A: 文档列表 ==================== -->
      <template v-if="activeSection === 'documents' && !activeDoc">
        <div class="px-6 pt-5 pb-3 shrink-0">
          <h1 class="text-[17px] font-semibold text-ink m-0">文档</h1>
          <p class="text-[12.5px] text-muted mt-1 mb-0">
            知识库的所有文件都在这里显示，整个知识库都可以链接到工作流的「知识检索」节点中。
          </p>

          <div class="flex flex-wrap items-center justify-between gap-2.5 mt-4">
            <div class="flex flex-wrap items-center gap-2">
              <NSelect
                v-model:value="docStatusFilter"
                size="small"
                class="!w-[120px]"
                :options="[
                  { label: '全部状态', value: '' },
                  { label: '可用', value: 'available' },
                  { label: '索引中', value: 'indexing' },
                  { label: '已禁用', value: 'disabled' },
                  { label: '错误', value: 'failed' },
                ]"
                @update:value="loadDocs()"
              />
              <NInput
                v-model:value="docKeyword"
                size="small"
                placeholder="搜索文档名称"
                clearable
                class="!w-[200px]"
                @keyup.enter="loadDocs()"
                @clear="loadDocs()"
              >
                <template #prefix><LaIcon name="search" :size="13" class="text-muted" /></template>
              </NInput>
              <NSelect
                v-model:value="docSort"
                size="small"
                class="!w-[130px]"
                :options="[
                  { label: '上传时间 ↓', value: '-created_at' },
                  { label: '召回次数 ↓', value: '-hit_count' },
                ]"
                @update:value="loadDocs()"
              />
            </div>

            <NButton type="primary" size="small" @click="router.push(`/knowledge/${datasetId}/upload`)">
              <template #icon><LaIcon name="plus" :size="14" /></template>
              添加文件
            </NButton>
          </div>
        </div>

        <div class="flex-1 overflow-y-auto px-6 pb-6">
          <div v-if="docsLoading" class="py-16 flex justify-center"><NSpin /></div>
          <EmptyState
            v-else-if="!documents.length"
            class="mt-6"
            icon="upload"
            title="还没有文档"
            description="点击「添加文件」通过三步向导上传文档或粘贴文本内容"
          >
            <NButton type="primary" @click="router.push(`/knowledge/${datasetId}/upload`)">添加文件</NButton>
          </EmptyState>
          <div v-else class="border border-line rounded-[12px] overflow-hidden bg-elevated">
            <table class="w-full border-collapse text-left">
              <thead>
                <tr class="bg-subtle border-b border-line text-[12px] font-medium text-muted">
                  <th class="py-2.5 px-3 w-10">#</th>
                  <th class="py-2.5 px-3">名称</th>
                  <th class="py-2.5 px-3 w-24">字符数</th>
                  <th class="py-2.5 px-3 w-20">分段</th>
                  <th class="py-2.5 px-3 w-24">召回次数</th>
                  <th class="py-2.5 px-3 w-36">上传时间</th>
                  <th class="py-2.5 px-3 w-28">状态</th>
                  <th class="py-2.5 px-3 w-28 text-right">操作</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-line/60 text-[13px]">
                <tr
                  v-for="(doc, idx) in documents"
                  :key="doc.id"
                  class="hover:bg-subtle/60 cursor-pointer group"
                  @click="openDocDetail(doc)"
                >
                  <td class="py-2.5 px-3 text-muted text-[12px] tabular-nums">{{ idx + 1 }}</td>
                  <td class="py-2.5 px-3">
                    <div class="flex items-center gap-2 min-w-0 max-w-[360px]">
                      <LaIcon name="fileText" :size="15" class="text-primary shrink-0" />
                      <span class="font-medium text-ink truncate">{{ doc.name }}</span>
                      <button
                        type="button"
                        class="opacity-0 group-hover:opacity-100 text-muted hover:text-primary shrink-0"
                        title="重命名"
                        @click.stop="openRenameDoc(doc)"
                      >
                        <LaIcon name="edit" :size="13" />
                      </button>
                    </div>
                  </td>
                  <td class="py-2.5 px-3 text-ink-2 tabular-nums text-[12.5px]">
                    {{ doc.char_count >= 1000 ? `${(doc.char_count / 1000).toFixed(1)}k` : doc.char_count }}
                  </td>
                  <td class="py-2.5 px-3 text-ink-2 tabular-nums text-[12.5px]">{{ doc.chunk_count }}</td>
                  <td class="py-2.5 px-3 text-ink-2 tabular-nums text-[12.5px]">{{ doc.hit_count || 0 }}</td>
                  <td class="py-2.5 px-3 text-muted text-[12px] tabular-nums">{{ formatDate(doc.created_at) }}</td>
                  <td class="py-2.5 px-3">
                    <span
                      v-if="doc.status === 'completed' && doc.enabled === false"
                      class="la-pill"
                      style="background: var(--la-neutral-bg); color: var(--la-neutral-text)"
                    >
                      已禁用
                    </span>
                    <StatusTag v-else :status="doc.status" />
                  </td>
                  <td class="py-2.5 px-3 text-right" @click.stop>
                    <div class="inline-flex items-center gap-2">
                      <NSwitch
                        :value="doc.enabled !== false"
                        size="small"
                        :round="false"
                        @update:value="(v: boolean) => toggleDocEnabled(doc, v)"
                      />
                      <NDropdown :options="docActionOptions()" trigger="click" @select="(k: string) => onDocAction(k, doc)">
                        <button
                          type="button"
                          class="w-7 h-7 rounded-md flex items-center justify-center text-muted hover:bg-inset hover:text-ink"
                        >
                          <LaIcon name="more" :size="14" />
                        </button>
                      </NDropdown>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>

      <!-- ==================== VIEW 1B: 文档分段详情（1:1 Dify Document Detail） ==================== -->
      <template v-else-if="activeSection === 'documents' && activeDoc">
        <div class="h-[54px] shrink-0 px-5 border-b border-line flex items-center justify-between gap-3">
          <div class="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              class="w-8 h-8 rounded-[8px] border border-line flex items-center justify-center text-muted hover:text-ink hover:bg-inset shrink-0"
              @click="activeDoc = null"
            >
              <LaIcon name="chevronLeft" :size="16" />
            </button>
            <LaIcon name="fileText" :size="16" class="text-primary shrink-0" />
            <span class="text-[14.5px] font-semibold text-ink truncate">{{ activeDoc.name }}</span>
            <StatusTag :status="activeDoc.status" />
          </div>

          <div class="flex items-center gap-2 shrink-0">
            <NButton type="primary" size="small" @click="openCreateSegment">
              <template #icon><LaIcon name="plus" :size="13" /></template>
              添加分段
            </NButton>
            <NSwitch
              :value="activeDoc.enabled !== false"
              size="small"
              :round="false"
              @update:value="(v: boolean) => toggleDocEnabled(activeDoc!, v)"
            />
            <button
              type="button"
              class="w-8 h-8 rounded-[8px] border border-line flex items-center justify-center"
              :class="showDocMeta ? 'bg-primary/10 text-primary border-primary/30' : 'text-muted hover:text-ink'"
              title="切换文档技术参数面板"
              @click="showDocMeta = !showDocMeta"
            >
              <LaIcon name="info" :size="15" />
            </button>
          </div>
        </div>

        <div class="flex-1 min-h-0 flex overflow-hidden">
          <!-- 左侧分段卡片列表 -->
          <div class="flex-1 flex flex-col min-w-0 overflow-hidden">
            <div class="px-5 py-3 border-b border-line flex items-center justify-between gap-2 shrink-0 bg-subtle/30">
              <div class="flex items-center gap-2">
                <span class="text-[12.5px] font-semibold text-ink">共 {{ segTotal }} 个分段</span>
                <NSelect
                  v-model:value="segEnabledFilter"
                  size="small"
                  class="!w-[110px]"
                  :options="[
                    { label: '全部', value: 'all' },
                    { label: '已启用', value: 'enabled' },
                    { label: '已禁用', value: 'disabled' },
                  ]"
                  @update:value="segPage = 1; loadSegments()"
                />
              </div>
              <NInput
                v-model:value="segKeyword"
                size="small"
                placeholder="搜索分段内容..."
                clearable
                class="!w-[220px]"
                @keyup.enter="segPage = 1; loadSegments()"
                @clear="segPage = 1; loadSegments()"
              >
                <template #prefix><LaIcon name="search" :size="13" class="text-muted" /></template>
              </NInput>
            </div>

            <div class="flex-1 overflow-y-auto p-5 space-y-2.5">
              <div v-if="segLoading" class="py-14 flex justify-center"><NSpin /></div>
              <EmptyState v-else-if="!segments.length" compact icon="book" title="暂无分段" description="点击右上角「添加分段」手动新增一条内容" />
              <div
                v-for="seg in segments"
                :key="seg.id"
                class="group border border-line rounded-[12px] p-3.5 bg-elevated hover:border-primary/40 transition-[border-color] duration-150 space-y-2"
                :class="seg.enabled === false ? 'opacity-55' : ''"
              >
                <div class="flex items-center justify-between gap-2 text-[11.5px] text-muted">
                  <div class="flex items-center gap-2">
                    <span class="font-mono font-semibold text-ink-2 px-1.5 py-0.5 rounded bg-subtle">
                      #Chunk-{{ String(seg.position + 1).padStart(2, '0') }}
                    </span>
                    <span>{{ seg.content.length }} 字符 · {{ seg.tokens }} tokens</span>
                    <span>· 召回 {{ seg.hit_count || 0 }} 次</span>
                  </div>
                  <div class="flex items-center gap-1.5">
                    <button
                      type="button"
                      class="opacity-0 group-hover:opacity-100 w-6 h-6 rounded flex items-center justify-center hover:bg-inset hover:text-primary"
                      title="编辑分段"
                      @click="openEditSegment(seg)"
                    >
                      <LaIcon name="edit" :size="13" />
                    </button>
                    <button
                      type="button"
                      class="opacity-0 group-hover:opacity-100 w-6 h-6 rounded flex items-center justify-center hover:bg-inset hover:text-[#F04438]"
                      title="删除分段"
                      @click="removeSegment(seg)"
                    >
                      <LaIcon name="trash" :size="13" />
                    </button>
                    <NSwitch
                      :value="seg.enabled !== false"
                      size="small"
                      :round="false"
                      @update:value="(v: boolean) => toggleSegmentEnabled(seg, v)"
                    />
                  </div>
                </div>
                <div class="text-[13px] text-ink leading-[1.65] whitespace-pre-wrap">{{ seg.content }}</div>
                <div v-if="seg.keywords?.length" class="flex flex-wrap gap-1 pt-0.5">
                  <span
                    v-for="kw in seg.keywords"
                    :key="kw"
                    class="text-[10.5px] px-1.5 py-0.5 rounded bg-inset text-muted"
                  >
                    # {{ kw }}
                  </span>
                </div>
              </div>
            </div>

            <div v-if="segTotal > 20" class="px-5 py-2.5 border-t border-line flex justify-end shrink-0">
              <NPagination v-model:page="segPage" :item-count="segTotal" :page-size="20" @update:page="loadSegments" />
            </div>
          </div>

          <!-- 右侧文档元数据与技术参数 -->
          <aside v-if="showDocMeta" class="hidden xl:block w-[280px] shrink-0 border-l border-line bg-subtle/35 p-4 overflow-y-auto space-y-4 text-[12px]">
            <div>
              <div class="text-[13px] font-semibold text-ink mb-2">文档信息</div>
              <div class="space-y-2 text-muted">
                <div class="flex justify-between gap-2"><span>原始文件名</span><span class="text-ink truncate max-w-[150px]">{{ activeDoc.name }}</span></div>
                <div class="flex justify-between gap-2"><span>文件大小</span><span class="text-ink">{{ formatSize(activeDoc.file_size) }}</span></div>
                <div class="flex justify-between gap-2"><span>字符总数</span><span class="text-ink tabular-nums">{{ activeDoc.char_count }}</span></div>
                <div class="flex justify-between gap-2"><span>分段数量</span><span class="text-ink tabular-nums">{{ activeDoc.chunk_count }}</span></div>
                <div class="flex justify-between gap-2"><span>召回次数</span><span class="text-ink tabular-nums">{{ activeDoc.hit_count || 0 }}</span></div>
                <div class="flex justify-between gap-2"><span>上传日期</span><span class="text-ink">{{ formatDate(activeDoc.created_at) }}</span></div>
              </div>
            </div>
            <div class="pt-3 border-t border-line">
              <div class="text-[13px] font-semibold text-ink mb-2">技术参数</div>
              <div class="space-y-2 text-muted">
                <div class="flex justify-between gap-2"><span>分段策略</span><span class="text-ink">{{ dataset?.split_strategy }}</span></div>
                <div class="flex justify-between gap-2"><span>分段上限</span><span class="text-ink">{{ dataset?.chunk_size }} 字符</span></div>
                <div class="flex justify-between gap-2"><span>重叠长度</span><span class="text-ink">{{ dataset?.chunk_overlap }} 字符</span></div>
                <div class="flex justify-between gap-2">
                  <span>索引模式</span>
                  <span class="text-ink">{{ dataset?.indexing_technique === 'economy' ? '经济' : '高质量' }}</span>
                </div>
              </div>
            </div>
          </aside>
        </div>
      </template>

      <!-- ==================== VIEW 2: 召回测试 (1:1 Dify Hit Testing 双栏) ==================== -->
      <template v-else-if="activeSection === 'hitTesting'">
        <div class="flex-1 min-h-0 flex flex-col lg:flex-row overflow-hidden">
          <!-- 左栏：源文本 + 最近查询 -->
          <div class="flex-1 flex flex-col p-6 overflow-y-auto">
            <div class="mb-4">
              <h1 class="text-[17px] font-semibold text-ink m-0">召回测试</h1>
              <p class="text-[12.5px] text-muted mt-1 mb-0">
                根据给定的查询文本测试知识的召回效果，实时调优检索策略与阈值。
              </p>
            </div>

            <!-- 源文本输入卡片 -->
            <div class="border border-primary/40 rounded-[14px] bg-elevated shadow-xs overflow-hidden">
              <div class="px-4 py-2.5 bg-subtle/60 border-b border-line flex items-center justify-between gap-2">
                <span class="text-[12.5px] font-semibold text-ink">源文本</span>
                <button
                  type="button"
                  class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[7px] bg-elevated border border-line text-[12px] font-medium text-ink-2 hover:border-primary/50"
                  @click="hitConfigModal = true"
                >
                  <LaIcon name="sliders" :size="13" class="text-primary" />
                  <span>{{ searchMethodLabel[hitConfig.search_method] }} · Top {{ hitConfig.top_k }}</span>
                </button>
              </div>
              <div class="p-3">
                <NInput
                  v-model:value="retrieveQuery"
                  type="textarea"
                  :rows="5"
                  placeholder="请输入测试查询文本，建议使用简短的陈述句或问题..."
                  @keydown.ctrl.enter.prevent="runHitTesting"
                />
                <div class="flex items-center justify-between mt-3">
                  <span class="text-[11.5px] text-muted tabular-nums">{{ retrieveQuery.length }} / 200 字符</span>
                  <NButton type="primary" size="small" :loading="retrieving" @click="runHitTesting">
                    测试
                  </NButton>
                </div>
              </div>
            </div>

            <div v-if="retrieveMsg" class="text-[12px] mt-2" style="color: var(--la-warning-text)">
              {{ retrieveMsg }}
            </div>

            <!-- 最近查询记录表 -->
            <div class="mt-6">
              <h2 class="text-[14.5px] font-semibold text-ink mb-2.5 mt-0">最近查询</h2>
              <div v-if="!queryHistory.length" class="border border-line rounded-[12px] py-8 text-center text-[12.5px] text-muted">
                暂无历史查询记录
              </div>
              <div v-else class="border border-line rounded-[12px] overflow-hidden bg-elevated">
                <table class="w-full border-collapse text-left text-[12.5px]">
                  <thead>
                    <tr class="bg-subtle border-b border-line text-muted text-[11.5px]">
                      <th class="py-2 px-3">查询文本</th>
                      <th class="py-2 px-3 w-24">检索方式</th>
                      <th class="py-2 px-3 w-16">命中</th>
                      <th class="py-2 px-3 w-36">时间</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-line/60">
                    <tr
                      v-for="q in queryHistory"
                      :key="q.id"
                      class="hover:bg-subtle/60 cursor-pointer"
                      @click="retrieveQuery = q.query"
                    >
                      <td class="py-2 px-3 text-ink truncate max-w-[240px]">{{ q.query }}</td>
                      <td class="py-2 px-3 text-muted">{{ searchMethodLabel[q.search_method] || q.search_method }}</td>
                      <td class="py-2 px-3 text-ink-2 tabular-nums">{{ q.hit_count }}</td>
                      <td class="py-2 px-3 text-muted tabular-nums text-[11.5px]">{{ formatDate(q.created_at) }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <!-- 右栏：召回段落结果区 -->
          <div class="flex-1 flex flex-col border-t lg:border-t-0 lg:border-l border-line bg-subtle/50 overflow-hidden">
            <div class="px-5 py-4 border-b border-line bg-elevated/80 flex items-center justify-between">
              <span class="text-[14px] font-semibold text-ink">
                {{ hits.length ? `${hits.length} 个召回段落` : '召回段落' }}
              </span>
            </div>
            <div class="flex-1 overflow-y-auto p-5 space-y-3">
              <div v-if="retrieving" class="py-16 flex justify-center"><NSpin /></div>
              <div v-else-if="!hits.length" class="h-full flex flex-col items-center justify-center text-center text-muted px-6">
                <LaIcon name="focus" :size="36" class="opacity-30 mb-3" />
                <div class="text-[13px]">召回段落将显示在这里</div>
                <div class="text-[12px] mt-1 opacity-80">在左侧输入测试文本并点击「测试」查看相似度与分段详情</div>
              </div>
              <div
                v-for="hItem in hits"
                :key="hItem.segment_id"
                class="bg-elevated border border-line rounded-[12px] p-4 shadow-xs hover:border-primary/40 cursor-pointer space-y-2.5"
                @click="activeHit = hItem; hitDetailModal = true"
              >
                <div class="flex items-center justify-between gap-2">
                  <span class="text-[11.5px] font-mono font-semibold px-2 py-0.5 rounded bg-subtle text-ink-2">
                    #Chunk-{{ String(hItem.position + 1).padStart(2, '0') }}
                  </span>
                  <div class="flex items-center gap-2">
                    <div class="w-16 h-1.5 rounded-full bg-inset overflow-hidden">
                      <div class="h-full bg-primary rounded-full" :style="{ width: `${Math.min(100, Math.round(hItem.score * 100))}%` }" />
                    </div>
                    <span class="text-[11.5px] font-mono font-semibold text-primary tabular-nums">
                      SCORE {{ hItem.score.toFixed(4) }}
                    </span>
                  </div>
                </div>
                <div class="text-[13px] text-ink leading-[1.6] line-clamp-4 whitespace-pre-wrap">{{ hItem.content }}</div>
                <div class="pt-2 border-t border-line/60 flex items-center justify-between text-[11.5px] text-muted">
                  <span class="inline-flex items-center gap-1.5 truncate">
                    <LaIcon name="fileText" :size="12" class="text-primary shrink-0" />
                    <span class="truncate">{{ hItem.document_name }}</span>
                  </span>
                  <span class="text-primary shrink-0">打开详情 →</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </template>

      <!-- ==================== VIEW 3: 知识库设置（1:1 Dify Settings Form） ==================== -->
      <template v-else-if="activeSection === 'settings'">
        <div class="flex-1 overflow-y-auto p-7">
          <div class="max-w-[740px] space-y-6">
            <div>
              <h1 class="text-[17px] font-semibold text-ink m-0">知识库设置</h1>
              <p class="text-[12.5px] text-muted mt-1 mb-0">
                在这里修改知识库的名称、描述、索引方式以及默认检索策略。
              </p>
            </div>

            <div class="la-card p-5 space-y-4">
              <div class="text-[13.5px] font-semibold text-ink">基本信息</div>
              <div>
                <div class="text-[12.5px] text-ink-2 mb-1">知识库名称</div>
                <NInput v-model:value="settingsForm.name" />
              </div>
              <div>
                <div class="text-[12.5px] text-ink-2 mb-1">知识库描述</div>
                <NInput v-model:value="settingsForm.description" type="textarea" :rows="3" placeholder="描述该知识库的用途，帮助模型更好地理解何时检索它" />
              </div>
            </div>

            <div class="la-card p-5 space-y-4">
              <div class="text-[13.5px] font-semibold text-ink">索引方式与分段参数</div>
              <div class="grid grid-cols-2 gap-3">
                <button
                  type="button"
                  class="p-3 rounded-[10px] border text-left"
                  :class="settingsForm.indexing_technique === 'high_quality' ? 'border-primary bg-primary/[0.04]' : 'border-line'"
                  @click="settingsForm.indexing_technique = 'high_quality'"
                >
                  <div class="text-[13px] font-semibold text-ink">高质量</div>
                  <div class="text-[11.5px] text-muted mt-0.5">Embedding 向量索引</div>
                </button>
                <button
                  type="button"
                  class="p-3 rounded-[10px] border text-left"
                  :class="settingsForm.indexing_technique === 'economy' ? 'border-primary bg-primary/[0.04]' : 'border-line'"
                  @click="settingsForm.indexing_technique = 'economy'; settingsForm.search_method = 'full_text_search'"
                >
                  <div class="text-[13px] font-semibold text-ink">经济</div>
                  <div class="text-[11.5px] text-muted mt-0.5">离线关键词倒排索引</div>
                </button>
              </div>

              <div v-if="settingsForm.indexing_technique === 'high_quality'">
                <div class="text-[12.5px] text-ink-2 mb-1">Embedding 模型</div>
                <NSelect v-model:value="settingsForm.embedding_model_id" :options="embedOptions" clearable placeholder="选择 Embedding 模型" />
              </div>

              <div class="grid grid-cols-3 gap-3">
                <div>
                  <div class="text-[12px] text-muted mb-1">分段策略</div>
                  <NSelect
                    v-model:value="settingsForm.split_strategy"
                    :options="[
                      { label: '按段落', value: 'paragraph' },
                      { label: '固定长度', value: 'fixed' },
                      { label: '按标题', value: 'heading' },
                      { label: '自定义分隔符', value: 'separator' },
                    ]"
                  />
                </div>
                <div>
                  <div class="text-[12px] text-muted mb-1">分段最大长度</div>
                  <NInputNumber v-model:value="settingsForm.chunk_size" :min="50" :max="4000" class="!w-full" />
                </div>
                <div>
                  <div class="text-[12px] text-muted mb-1">重叠长度</div>
                  <NInputNumber v-model:value="settingsForm.chunk_overlap" :min="0" :max="1000" class="!w-full" />
                </div>
              </div>
            </div>

            <div class="la-card p-5 space-y-4">
              <div class="text-[13.5px] font-semibold text-ink">检索设置</div>
              <div class="grid grid-cols-3 gap-2.5">
                <button
                  v-for="m in [
                    { value: 'semantic_search', label: '向量检索' },
                    { value: 'full_text_search', label: '全文检索' },
                    { value: 'hybrid_search', label: '混合检索' },
                  ]"
                  :key="m.value"
                  type="button"
                  :disabled="settingsForm.indexing_technique === 'economy' && m.value !== 'full_text_search'"
                  class="py-2.5 px-3 rounded-[9px] border text-[13px] font-medium"
                  :class="settingsForm.search_method === m.value ? 'border-primary bg-primary/[0.06] text-primary' : 'border-line text-ink-2'"
                  @click="settingsForm.search_method = m.value as any"
                >
                  {{ m.label }}
                </button>
              </div>
              <div v-if="settingsForm.search_method === 'hybrid_search'" class="p-3 rounded-[10px] bg-subtle border border-line">
                <div class="flex justify-between text-[12px] mb-1">
                  <span class="text-primary">语义权重 {{ settingsForm.weights.toFixed(1) }}</span>
                  <span class="text-ink-2">关键词权重 {{ (1 - settingsForm.weights).toFixed(1) }}</span>
                </div>
                <NSlider v-model:value="settingsForm.weights" :min="0.1" :max="0.9" :step="0.1" />
              </div>
              <div class="grid grid-cols-2 gap-3">
                <div>
                  <div class="text-[12px] text-muted mb-1">Top K</div>
                  <NInputNumber v-model:value="settingsForm.top_k" :min="1" :max="20" class="!w-full" />
                </div>
                <div>
                  <div class="flex items-center justify-between mb-1">
                    <span class="text-[12px] text-muted">Score 阈值</span>
                    <NSwitch v-model:value="settingsForm.score_threshold_enabled" size="small" :round="false" />
                  </div>
                  <NInputNumber
                    v-model:value="settingsForm.score_threshold"
                    :disabled="!settingsForm.score_threshold_enabled"
                    :min="0"
                    :max="1"
                    :step="0.05"
                    class="!w-full"
                  />
                </div>
              </div>
            </div>

            <div>
              <NButton type="primary" :loading="savingSettings" @click="saveSettings">保存设置</NButton>
            </div>
          </div>
        </div>
      </template>
    </div>

    <!-- 新增/编辑分段抽屉 -->
    <NDrawer v-model:show="segDrawerOpen" :width="520" placement="right">
      <NDrawerContent :title="segEditingId ? '编辑分段' : '添加分段'" closable>
        <div class="space-y-4">
          <div>
            <div class="text-[12.5px] font-medium text-ink-2 mb-1.5">分段文本内容</div>
            <NInput v-model:value="segForm.content" type="textarea" :rows="10" placeholder="输入分段内容..." />
          </div>
          <div>
            <div class="text-[12.5px] font-medium text-ink-2 mb-1.5">关键词标签（逗号分隔，留空自动提取）</div>
            <NInput v-model:value="segForm.keywordsText" placeholder="例如：退款, 售后服务, 发票" />
          </div>
        </div>
        <template #footer>
          <div class="flex justify-end gap-2">
            <NButton @click="segDrawerOpen = false">取消</NButton>
            <NButton type="primary" :loading="segSaving" @click="saveSegment">保存</NButton>
          </div>
        </template>
      </NDrawerContent>
    </NDrawer>

    <!-- 文档重命名弹窗 -->
    <VModal v-model:show="renameDocModal" title="重命名文档" :width="420">
      <NInput v-model:value="renameDocName" placeholder="输入新的文档名称" @keyup.enter="saveRenameDoc" />
      <template #footer>
        <div class="flex justify-end gap-2">
          <NButton @click="renameDocModal = false">取消</NButton>
          <NButton type="primary" @click="saveRenameDoc">保存</NButton>
        </div>
      </template>
    </VModal>

    <!-- 修改检索策略弹窗（召回测试） -->
    <VModal v-model:show="hitConfigModal" title="检索设置" :width="480">
      <div class="space-y-4">
        <div class="grid grid-cols-3 gap-2">
          <button
            v-for="m in [
              { value: 'semantic_search', label: '向量检索' },
              { value: 'full_text_search', label: '全文检索' },
              { value: 'hybrid_search', label: '混合检索' },
            ]"
            :key="m.value"
            type="button"
            class="py-2 rounded-[8px] border text-[12.5px] font-medium"
            :class="hitConfig.search_method === m.value ? 'border-primary bg-primary/[0.06] text-primary' : 'border-line text-ink-2'"
            @click="hitConfig.search_method = m.value as any"
          >
            {{ m.label }}
          </button>
        </div>
        <div v-if="hitConfig.search_method === 'hybrid_search'" class="p-3 rounded-[10px] bg-subtle border border-line">
          <div class="flex justify-between text-[12px] mb-1">
            <span class="text-primary">语义 {{ hitConfig.weights.toFixed(1) }}</span>
            <span class="text-ink-2">关键词 {{ (1 - hitConfig.weights).toFixed(1) }}</span>
          </div>
          <NSlider v-model:value="hitConfig.weights" :min="0.1" :max="0.9" :step="0.1" />
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <div class="text-[12px] text-muted mb-1">Top K</div>
            <NInputNumber v-model:value="hitConfig.top_k" :min="1" :max="20" class="!w-full" />
          </div>
          <div>
            <div class="flex items-center justify-between mb-1">
              <span class="text-[12px] text-muted">Score 阈值</span>
              <NSwitch v-model:value="hitConfig.score_threshold_enabled" size="small" :round="false" />
            </div>
            <NInputNumber
              v-model:value="hitConfig.score_threshold"
              :disabled="!hitConfig.score_threshold_enabled"
              :min="0"
              :max="1"
              :step="0.05"
              class="!w-full"
            />
          </div>
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end">
          <NButton type="primary" @click="hitConfigModal = false">确定</NButton>
        </div>
      </template>
    </VModal>

    <!-- 召回分段详情弹窗 -->
    <VModal v-model:show="hitDetailModal" :title="activeHit ? `#Chunk-${String(activeHit.position + 1).padStart(2, '0')} · ${activeHit.document_name}` : '分段详情'" :width="620">
      <div v-if="activeHit" class="space-y-3">
        <div class="flex items-center justify-between text-[12px] text-muted">
          <span>{{ activeHit.content.length }} 字符</span>
          <span class="font-mono font-semibold text-primary">SCORE {{ activeHit.score.toFixed(4) }}</span>
        </div>
        <div class="p-3.5 rounded-[10px] bg-subtle border border-line text-[13px] text-ink leading-[1.65] whitespace-pre-wrap max-h-[380px] overflow-y-auto">
          {{ activeHit.content }}
        </div>
        <div v-if="activeHit.keywords?.length" class="flex flex-wrap gap-1.5">
          <span v-for="kw in activeHit.keywords" :key="kw" class="text-[11px] px-2 py-0.5 rounded bg-inset text-muted">
            # {{ kw }}
          </span>
        </div>
      </div>
    </VModal>
  </div>
</template>
