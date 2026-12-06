<script setup lang="ts">
import { h, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { NButton, NDropdown, NInput, NSpin, useDialog, useMessage } from 'naive-ui'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import VModal from '@/components/common/VModal/index.vue'
import { knowledgeApi } from '@/api/knowledge'
import type { Dataset } from '@/types'
import { formatDate, formatNumber } from '@/utils/format'

const router = useRouter()
const message = useMessage()
const dialog = useDialog()

const loading = ref(true)
const rows = ref<Dataset[]>([])
const keyword = ref('')

// 创建空知识库弹窗（1:1 Dify EmptyDatasetCreationModal）
const showEmptyModal = ref(false)
const creatingEmpty = ref(false)
const emptyForm = reactive({ name: '', description: '' })

// 重命名弹窗
const showRenameModal = ref(false)
const renaming = ref(false)
const renameTarget = ref<Dataset | null>(null)
const renameForm = reactive({ name: '', description: '' })

async function load() {
  loading.value = true
  try {
    const res = await knowledgeApi.datasets({ page: 1, page_size: 100, keyword: keyword.value })
    rows.value = res.items
  } finally {
    loading.value = false
  }
}

async function createEmptyDataset() {
  if (!emptyForm.name.trim()) {
    message.warning('请输入知识库名称')
    return
  }
  creatingEmpty.value = true
  try {
    const ds = await knowledgeApi.createDataset({
      name: emptyForm.name.trim(),
      description: emptyForm.description.trim(),
      indexing_technique: 'economy',
    })
    showEmptyModal.value = false
    emptyForm.name = ''
    emptyForm.description = ''
    message.success('已创建空知识库')
    router.push(`/knowledge/${ds.id}`)
  } finally {
    creatingEmpty.value = false
  }
}

function openRename(d: Dataset) {
  renameTarget.value = d
  renameForm.name = d.name
  renameForm.description = d.description || ''
  showRenameModal.value = true
}

async function saveRename() {
  if (!renameTarget.value || !renameForm.name.trim()) return
  renaming.value = true
  try {
    await knowledgeApi.updateDataset(renameTarget.value.id, {
      name: renameForm.name.trim(),
      description: renameForm.description.trim(),
    })
    showRenameModal.value = false
    message.success('已更新')
    await load()
  } finally {
    renaming.value = false
  }
}

function confirmDelete(d: Dataset) {
  dialog.warning({
    title: '删除知识库',
    content: `确认删除「${d.name}」？其下所有文档与分段都将被永久删除。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      await knowledgeApi.deleteDataset(d.id)
      message.success('已删除')
      load()
    },
  })
}

function techLabel(d: Dataset) {
  return d.indexing_technique === 'economy' ? '经济' : '高质量'
}

function retrievalLabel(d: Dataset) {
  if (d.indexing_technique === 'economy') return '倒排索引'
  const methodMap: Record<string, string> = {
    semantic_search: '向量检索',
    full_text_search: '全文检索',
    hybrid_search: '混合检索',
  }
  return methodMap[d.retrieval_model?.search_method || 'hybrid_search'] || '混合检索'
}

function indexStatusInfo(d: Dataset) {
  const s = d.index_status || 'ready'
  if (s === 'ready') return { label: '已就绪', color: 'var(--la-success-text)' }
  if (s === 'indexing') return { label: '索引中', color: 'var(--la-warning-text)' }
  if (s === 'failed') return { label: '异常', color: 'var(--la-error-text)' }
  return { label: '空', color: 'var(--la-text-3)' }
}

function cardOptions() {
  return [
    { label: '设置', key: 'settings', icon: () => h(LaIcon, { name: 'settings', size: 14 }) },
    { label: '重命名', key: 'rename', icon: () => h(LaIcon, { name: 'edit', size: 14 }) },
    { type: 'divider', key: 'd1' },
    { label: '删除', key: 'delete', icon: () => h(LaIcon, { name: 'trash', size: 14 }) },
  ]
}

function onCardAction(key: string, d: Dataset) {
  if (key === 'settings') router.push(`/knowledge/${d.id}?tab=settings`)
  else if (key === 'rename') openRename(d)
  else if (key === 'delete') confirmDelete(d)
}

onMounted(load)
</script>

<template>
  <div class="la-page">
    <PageHeader title="知识库" subtitle="导入文档、文本分段清洗、高质量/经济索引与召回测试">
      <template #actions>
        <NInput
          v-model:value="keyword"
          placeholder="搜索知识库"
          clearable
          class="la-search !w-[220px]"
          @keyup.enter="load"
          @clear="load"
        >
          <template #prefix><LaIcon name="search" :size="14" class="text-muted" /></template>
        </NInput>
      </template>
    </PageHeader>

    <div v-if="loading" class="la-card p-12 flex justify-center"><NSpin /></div>

    <div v-else class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
      <!-- 首格：创建知识库卡片 -->
      <div class="la-create-card">
        <button type="button" class="la-create-card__main" @click="router.push('/knowledge/create')">
          <span class="la-create-card__icon">
            <LaIcon name="plus" :size="20" />
          </span>
          <div class="min-w-0 flex-1">
            <div class="text-[15px] font-semibold text-ink tracking-tight">创建知识库</div>
            <div class="text-[12.5px] text-muted mt-1 leading-[1.55]">
              导入自有文档并配置分段清洗，构建 RAG 检索库
            </div>
          </div>
        </button>
        <div class="la-create-card__footer">
          <button type="button" class="la-create-card__action" @click="showEmptyModal = true">
            <LaIcon name="book" :size="13.5" />
            <span>创建空知识库</span>
          </button>
          <span class="text-[11.5px] text-muted">PDF · DOCX · MD · TXT</span>
        </div>
      </div>

      <!-- 知识库卡片 -->
      <div
        v-for="d in rows"
        :key="d.id"
        tabindex="0"
        role="button"
        class="la-resource-card group"
        @click="router.push(`/knowledge/${d.id}`)"
        @keydown.enter.self="router.push(`/knowledge/${d.id}`)"
        @keydown.space.self.prevent="router.push(`/knowledge/${d.id}`)"
      >
        <div class="p-5 pb-4 flex-1 flex flex-col">
          <div class="flex items-start gap-3.5">
            <span
              class="la-resource-card__icon"
              :style="{ background: d.icon_bg || '#FFF4ED' }"
            >
              {{ d.icon || '📙' }}
            </span>
            <div class="min-w-0 flex-1">
              <div
                class="text-[15px] font-semibold text-ink tracking-tight leading-[1.35] truncate group-hover:text-primary transition-colors duration-150"
                :title="d.name"
              >
                {{ d.name }}
              </div>
              <div class="flex items-center gap-1.5 mt-1 text-[12px] min-w-0">
                <span class="text-ink-2 font-medium shrink-0">{{ techLabel(d) }}</span>
                <span class="text-muted/50">·</span>
                <span class="text-muted truncate">{{ retrievalLabel(d) }}</span>
                <span class="text-muted/50">·</span>
                <span
                  class="inline-flex items-center gap-1.5 shrink-0"
                  :style="{ color: indexStatusInfo(d).color }"
                >
                  <span
                    class="w-1.5 h-1.5 rounded-full"
                    :style="{ background: indexStatusInfo(d).color }"
                  />
                  <span>{{ indexStatusInfo(d).label }}</span>
                </span>
              </div>
            </div>
            <div @click.stop @keydown.stop>
              <NDropdown :options="cardOptions()" trigger="click" @select="(k: string) => onCardAction(k, d)">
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
            :class="d.description ? 'text-ink-2' : 'text-muted/75'"
          >
            {{ d.description || '点击管理文档、预览分段并执行召回测试' }}
          </div>
        </div>

        <div class="la-resource-card__footer">
          <span class="inline-flex items-center gap-1">
            <LaIcon name="fileText" :size="13" class="opacity-75" />
            <span>{{ formatNumber(d.doc_count) }} 文档</span>
          </span>
          <span class="inline-flex items-center gap-1">
            <LaIcon name="stack" :size="13" class="opacity-75" />
            <span>{{ formatNumber(d.segment_count) }} 分段</span>
          </span>
          <span class="ml-auto">{{ formatDate(d.updated_at, false) }}</span>
        </div>
      </div>
    </div>

    <EmptyState
      v-if="!loading && !rows.length && keyword.trim()"
      class="la-card mt-4"
      compact
      icon="search"
      title="没有匹配的知识库"
      description="尝试修改或清空搜索关键词"
    />

    <!-- 空知识库弹窗 -->
    <VModal v-model:show="showEmptyModal" title="创建空知识库" :width="460">
      <div class="space-y-3">
        <div class="text-[12.5px] text-muted leading-5">
          空知识库中还没有文档，你可以在创建后随时上传文件或录入文本内容。
        </div>
        <div>
          <div class="text-[12.5px] font-medium text-ink-2 mb-1">知识库名称</div>
          <NInput v-model:value="emptyForm.name" placeholder="请输入知识库名称" @keyup.enter="createEmptyDataset" />
        </div>
        <div>
          <div class="text-[12.5px] font-medium text-ink-2 mb-1">描述（可选）</div>
          <NInput v-model:value="emptyForm.description" type="textarea" :rows="2" placeholder="描述该知识库包含的内容..." />
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <NButton @click="showEmptyModal = false">取消</NButton>
          <NButton type="primary" :loading="creatingEmpty" @click="createEmptyDataset">创建</NButton>
        </div>
      </template>
    </VModal>

    <!-- 重命名弹窗 -->
    <VModal v-model:show="showRenameModal" title="编辑知识库信息" :width="460">
      <div class="space-y-3">
        <div>
          <div class="text-[12.5px] font-medium text-ink-2 mb-1">知识库名称</div>
          <NInput v-model:value="renameForm.name" />
        </div>
        <div>
          <div class="text-[12.5px] font-medium text-ink-2 mb-1">描述</div>
          <NInput v-model:value="renameForm.description" type="textarea" :rows="3" />
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <NButton @click="showRenameModal = false">取消</NButton>
          <NButton type="primary" :loading="renaming" @click="saveRename">保存</NButton>
        </div>
      </template>
    </VModal>
  </div>
</template>
