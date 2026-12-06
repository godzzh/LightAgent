<script setup lang="ts">
import { h, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { NButton, NDropdown, NInput, NSpin, useDialog, useMessage } from 'naive-ui'
import PageHeader from '@/components/common/PageHeader.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import VModal from '@/components/common/VModal/index.vue'
import { knowledgeApi } from '@/api/knowledge'
import type { Dataset } from '@/types'
import { formatDate } from '@/utils/format'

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

function modeText(d: Dataset) {
  const tech = d.indexing_technique === 'economy' ? '经济' : '高质量'
  const methodMap: Record<string, string> = {
    semantic_search: '向量检索',
    full_text_search: '全文检索',
    hybrid_search: '混合检索',
  }
  const method =
    d.indexing_technique === 'economy'
      ? '倒排索引'
      : methodMap[d.retrieval_model?.search_method || 'hybrid_search'] || '混合检索'
  return `通用 · ${tech} · ${method}`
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
        <NButton type="primary" @click="router.push('/knowledge/create')">
          <template #icon><LaIcon name="plus" :size="14" /></template>
          创建知识库
        </NButton>
      </template>
    </PageHeader>

    <div v-if="loading" class="la-card p-12 flex justify-center"><NSpin /></div>

    <div v-else class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3.5">
      <!-- Dify 首格：创建知识库卡片 -->
      <div class="la-card p-4 min-h-[164px] flex flex-col justify-between bg-subtle/40 border-dashed">
        <div>
          <button
            type="button"
            class="w-full flex items-center gap-3 p-2.5 rounded-[10px] hover:bg-elevated border border-transparent hover:border-line text-left transition-[background-color,border-color] duration-150"
            @click="router.push('/knowledge/create')"
          >
            <span class="w-10 h-10 rounded-[10px] bg-primary/10 text-primary flex items-center justify-center shrink-0">
              <LaIcon name="plus" :size="20" />
            </span>
            <div>
              <div class="text-[14px] font-semibold text-ink">创建知识库</div>
              <div class="text-[12px] text-muted mt-0.5">导入自有文本数据，构建 RAG 检索库</div>
            </div>
          </button>
        </div>
        <div class="pt-3 mt-2 border-t border-line flex items-center justify-between">
          <button
            type="button"
            class="inline-flex items-center gap-1.5 text-[12px] text-muted hover:text-primary"
            @click="showEmptyModal = true"
          >
            <LaIcon name="book" :size="13" />
            创建一个空知识库
          </button>
          <span class="text-[11px] text-muted">支持 PDF / DOCX / MD / TXT</span>
        </div>
      </div>

      <!-- Dify 风格知识库卡片 -->
      <div
        v-for="d in rows"
        :key="d.id"
        class="la-card p-4 min-h-[164px] flex flex-col justify-between hover:border-primary/45 hover:shadow-card transition-[border-color,box-shadow] duration-150 cursor-pointer"
        @click="router.push(`/knowledge/${d.id}`)"
      >
        <div>
          <div class="flex items-start gap-3">
            <span
              class="w-10 h-10 rounded-[10px] shrink-0 flex items-center justify-center text-[19px] border border-black/5"
              :style="{ background: d.icon_bg || '#FFF4ED' }"
            >
              {{ d.icon || '📙' }}
            </span>
            <div class="min-w-0 flex-1">
              <div class="text-[14px] font-semibold text-ink truncate">{{ d.name }}</div>
              <div class="text-[11px] text-muted truncate mt-0.5">{{ modeText(d) }}</div>
            </div>
            <div @click.stop>
              <NDropdown :options="cardOptions()" trigger="click" @select="(k: string) => onCardAction(k, d)">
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
            {{ d.description || '点击管理文档、预览分段并执行召回测试' }}
          </div>
        </div>

        <div class="flex items-center gap-3 mt-3 pt-3 border-t border-line text-[11.5px] text-muted">
          <span class="inline-flex items-center gap-1">
            <LaIcon name="fileText" :size="12" />
            {{ d.doc_count }} 文档
          </span>
          <span class="inline-flex items-center gap-1">
            <LaIcon name="stack" :size="12" />
            {{ d.segment_count }} 分段
          </span>
          <span class="ml-auto">{{ formatDate(d.updated_at, false) }}</span>
        </div>
      </div>
    </div>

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
