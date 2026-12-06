<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  NButton,
  NCheckbox,
  NInput,
  NInputNumber,
  NSelect,
  NSlider,
  NSpin,
  NSwitch,
  useMessage,
} from 'naive-ui'
import LaIcon from '@/components/common/LaIcon.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import { knowledgeApi, modelApi } from '@/api/knowledge'
import type { Dataset, KDocument, ModelConfig } from '@/types'
import { formatSize } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const message = useMessage()

const existingDatasetId = computed(() => (route.params.id as string) || '')
const existingDataset = ref<Dataset | null>(null)
const step = ref<1 | 2 | 3>(1)

// Step 1: 数据源
const sourceType = ref<'file' | 'text'>('file')
const fileInput = ref<HTMLInputElement | null>(null)
const dragOver = ref(false)
const selectedFiles = ref<File[]>([])
const textName = ref('')
const textContent = ref('')
const activePreviewIndex = ref(0)
const rawPreviewText = ref('')
const loadingRawPreview = ref(false)

// Step 2: 分段清洗 + 索引 + 检索配置
const embedModels = ref<ModelConfig[]>([])
const segMode = ref<'auto' | 'custom'>('auto')
const form = reactive({
  name: '',
  split_strategy: 'paragraph' as 'fixed' | 'paragraph' | 'heading' | 'separator',
  separator: '\\n\\n',
  chunk_size: 500,
  chunk_overlap: 50,
  keep_heading: true,
  clean_whitespace: true,
  remove_urls_emails: false,
  indexing_technique: 'high_quality' as 'high_quality' | 'economy',
  embedding_model_id: null as string | null,
  search_method: 'hybrid_search' as 'semantic_search' | 'full_text_search' | 'hybrid_search',
  weights: 0.7,
  top_k: 4,
  score_threshold_enabled: true,
  score_threshold: 0.3,
})

const previewLoading = ref(false)
const previewTotal = ref(0)
const previewChunks = ref<{ position: number; content: string; tokens: number; keywords: string[] }[]>([])

// Step 3: 落库与索引进度
const submitting = ref(false)
const createdDatasetId = ref('')
const createdDocs = ref<KDocument[]>([])
let pollTimer: number | null = null

const embedOptions = computed(() =>
  embedModels.value.map((m) => ({ label: `${m.display_name} · ${m.model_name}`, value: m.id })),
)

const canNextStep1 = computed(() =>
  sourceType.value === 'file'
    ? selectedFiles.value.length > 0
    : Boolean(textName.value.trim() && textContent.value.trim()),
)

function onDropFiles(e: DragEvent) {
  dragOver.value = false
  const list = e.dataTransfer?.files
  if (list?.length) addFiles(Array.from(list))
}

function onPickFiles(e: Event) {
  const list = (e.target as HTMLInputElement).files
  if (list?.length) addFiles(Array.from(list))
  if (fileInput.value) fileInput.value.value = ''
}

function addFiles(files: File[]) {
  const exts = ['.pdf', '.docx', '.txt', '.md', '.html']
  for (const f of files) {
    const ok = exts.some((ext) => f.name.toLowerCase().endsWith(ext))
    if (!ok) {
      message.warning(`已忽略不支持的文件：${f.name}`)
      continue
    }
    if (!selectedFiles.value.some((x) => x.name === f.name && x.size === f.size)) {
      selectedFiles.value.push(f)
    }
  }
  if (!form.name && selectedFiles.value.length) {
    form.name = selectedFiles.value[0].name.replace(/\.[^.]+$/, '')
  }
  loadFileRawPreview(0)
}

function removeFile(idx: number) {
  selectedFiles.value.splice(idx, 1)
  if (activePreviewIndex.value >= selectedFiles.value.length) activePreviewIndex.value = 0
  if (selectedFiles.value.length) loadFileRawPreview(activePreviewIndex.value)
  else rawPreviewText.value = ''
}

async function loadFileRawPreview(idx: number) {
  activePreviewIndex.value = idx
  const file = selectedFiles.value[idx]
  if (!file) return
  loadingRawPreview.value = true
  try {
    const res = await knowledgeApi.estimateChunks({
      file,
      split_strategy: 'paragraph',
      chunk_size: 800,
      chunk_overlap: 0,
      separator: '\n\n',
      keep_heading: true,
      clean_whitespace: true,
      remove_urls_emails: false,
    })
    rawPreviewText.value = res.raw_preview || res.chunks.map((c) => c.content).join('\n\n')
  } catch {
    rawPreviewText.value = '暂无法预览此文件内容，但仍可直接进入下一步处理。'
  } finally {
    loadingRawPreview.value = false
  }
}

async function goStep2() {
  if (!canNextStep1.value) return
  if (!form.name) {
    form.name = sourceType.value === 'file'
      ? selectedFiles.value[0]?.name.replace(/\.[^.]+$/, '') || '新建知识库'
      : textName.value.trim()
  }
  step.value = 2
  await runChunkPreview()
}

async function runChunkPreview() {
  previewLoading.value = true
  try {
    const params = {
      split_strategy: segMode.value === 'auto' ? 'paragraph' : form.split_strategy,
      chunk_size: segMode.value === 'auto' ? 500 : form.chunk_size,
      chunk_overlap: segMode.value === 'auto' ? 50 : form.chunk_overlap,
      separator: segMode.value === 'auto' ? '\n\n' : form.separator,
      keep_heading: form.keep_heading,
      clean_whitespace: form.clean_whitespace,
      remove_urls_emails: form.remove_urls_emails,
    }
    const res =
      sourceType.value === 'file'
        ? await knowledgeApi.estimateChunks({ ...params, file: selectedFiles.value[activePreviewIndex.value] || selectedFiles.value[0] })
        : await knowledgeApi.estimateChunks({ ...params, text: textContent.value })
    previewTotal.value = res.total
    previewChunks.value = res.chunks
  } finally {
    previewLoading.value = false
  }
}

async function saveAndProcess() {
  submitting.value = true
  try {
    let dsId = existingDatasetId.value
    if (!dsId) {
      const ds = await knowledgeApi.createDataset({
        name: form.name.trim() || '新建知识库',
        description: '',
        indexing_technique: form.indexing_technique,
        embedding_model_id: form.indexing_technique === 'high_quality' ? form.embedding_model_id : null,
        split_strategy: segMode.value === 'auto' ? 'paragraph' : form.split_strategy,
        chunk_size: segMode.value === 'auto' ? 500 : form.chunk_size,
        chunk_overlap: segMode.value === 'auto' ? 50 : form.chunk_overlap,
        separator: (segMode.value === 'auto' ? '\n\n' : form.separator).replace(/\\n/g, '\n'),
        keep_heading: form.keep_heading,
        clean_whitespace: form.clean_whitespace,
        retrieval_model: {
          search_method: form.indexing_technique === 'economy' ? 'full_text_search' : form.search_method,
          top_k: form.top_k,
          score_threshold_enabled: form.score_threshold_enabled,
          score_threshold: form.score_threshold,
          weights: form.weights,
        },
      })
      dsId = ds.id
    }
    createdDatasetId.value = dsId

    const docs: KDocument[] = []
    if (sourceType.value === 'file') {
      for (const file of selectedFiles.value) {
        const r = await knowledgeApi.upload(dsId, file)
        if (r?.document) docs.push(r.document)
      }
    } else {
      const r = await knowledgeApi.createTextDocument(dsId, {
        name: textName.value.trim(),
        text: textContent.value,
      })
      if (r?.document) docs.push(r.document)
    }
    createdDocs.value = docs
    step.value = 3
    startPolling(dsId)
  } finally {
    submitting.value = false
  }
}

function startPolling(dsId: string) {
  if (pollTimer) window.clearInterval(pollTimer)
  pollTimer = window.setInterval(async () => {
    const res = await knowledgeApi.documents(dsId, { page: 1, page_size: 50 })
    const ids = new Set(createdDocs.value.map((d) => d.id))
    createdDocs.value = res.items.filter((d) => ids.has(d.id))
    const stillRunning = createdDocs.value.some((d) =>
      ['waiting', 'parsing', 'splitting', 'indexing'].includes(d.status),
    )
    if (!stillRunning && pollTimer) {
      window.clearInterval(pollTimer)
      pollTimer = null
    }
  }, 1800)
}

onMounted(async () => {
  const models = await modelApi.available()
  embedModels.value = models.filter((m) => m.model_type === 'embedding')
  if (embedModels.value.length) {
    form.embedding_model_id = embedModels.value[0].id
  } else {
    // 无 Embedding 模型时默认选经济型，避免用户首次建库失败
    form.indexing_technique = 'economy'
    form.search_method = 'full_text_search'
  }
  if (existingDatasetId.value) {
    existingDataset.value = await knowledgeApi.dataset(existingDatasetId.value)
    form.name = existingDataset.value.name
    form.indexing_technique = existingDataset.value.indexing_technique || 'high_quality'
    form.embedding_model_id = existingDataset.value.embedding_model_id || null
    form.split_strategy = existingDataset.value.split_strategy || 'paragraph'
    form.chunk_size = existingDataset.value.chunk_size || 500
    form.chunk_overlap = existingDataset.value.chunk_overlap || 50
    if (existingDataset.value.retrieval_model) {
      form.search_method = existingDataset.value.retrieval_model.search_method || 'hybrid_search'
      form.top_k = existingDataset.value.retrieval_model.top_k ?? 4
      form.score_threshold = existingDataset.value.retrieval_model.score_threshold ?? 0.3
      form.weights = existingDataset.value.retrieval_model.weights ?? 0.7
    }
  }
})

onBeforeUnmount(() => {
  if (pollTimer) window.clearInterval(pollTimer)
})
</script>

<template>
  <div class="h-full flex flex-col bg-elevated overflow-hidden">
    <!-- Dify TopBar 步骤导航栏 -->
    <div class="h-[54px] shrink-0 px-5 border-b border-line flex items-center justify-between bg-elevated">
      <div class="flex items-center gap-2.5">
        <button
          type="button"
          class="w-8 h-8 rounded-[8px] border border-line flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
          @click="router.push(existingDatasetId ? `/knowledge/${existingDatasetId}` : '/knowledge')"
        >
          <LaIcon name="chevronLeft" :size="16" />
        </button>
        <span class="text-[14.5px] font-semibold text-ink">
          {{ existingDatasetId ? `添加文档 · ${existingDataset?.name || ''}` : '创建知识库' }}
        </span>
      </div>

      <!-- 3 Steps Indicator -->
      <div class="flex items-center gap-3 text-[12.5px]">
        <div
          v-for="s in [
            { num: 1, label: '选择数据源' },
            { num: 2, label: '文本分段与清洗' },
            { num: 3, label: '处理并完成' },
          ]"
          :key="s.num"
          class="flex items-center gap-2"
        >
          <span
            class="w-5 h-5 rounded-full text-[11px] font-semibold flex items-center justify-center"
            :class="
              step === s.num
                ? 'bg-primary text-white'
                : step > s.num
                  ? 'bg-[#16B364] text-white'
                  : 'bg-inset text-muted'
            "
          >
            {{ step > s.num ? '✓' : s.num }}
          </span>
          <span :class="step === s.num ? 'font-semibold text-ink' : 'text-muted'">{{ s.label }}</span>
          <span v-if="s.num < 3" class="w-6 h-px bg-line mx-1 hidden sm:inline-block" />
        </div>
      </div>

      <div class="w-[100px]" />
    </div>

    <!-- STEP 1: 选择数据源 -->
    <div v-if="step === 1" class="flex-1 min-h-0 flex flex-col lg:flex-row">
      <div class="flex-1 overflow-y-auto p-8 max-w-[680px]">
        <h2 class="text-[16px] font-semibold text-ink mb-4 mt-0">选择数据源</h2>

        <div class="grid grid-cols-2 gap-3 mb-6">
          <button
            type="button"
            class="p-3.5 rounded-[12px] border text-left transition-[border-color,background-color] duration-150"
            :class="sourceType === 'file' ? 'border-primary bg-primary/[0.04] ring-2 ring-primary/15' : 'border-line hover:border-primary/40'"
            @click="sourceType = 'file'"
          >
            <div class="flex items-center gap-2 font-semibold text-[13.5px] text-ink">
              <LaIcon name="upload" :size="16" class="text-primary" />
              导入已有文本文件
            </div>
            <div class="text-[12px] text-muted mt-1">支持 PDF、DOCX、TXT、Markdown、HTML</div>
          </button>

          <button
            type="button"
            class="p-3.5 rounded-[12px] border text-left transition-[border-color,background-color] duration-150"
            :class="sourceType === 'text' ? 'border-primary bg-primary/[0.04] ring-2 ring-primary/15' : 'border-line hover:border-primary/40'"
            @click="sourceType = 'text'"
          >
            <div class="flex items-center gap-2 font-semibold text-[13.5px] text-ink">
              <LaIcon name="fileText" :size="16" class="text-primary" />
              直接粘贴纯文本
            </div>
            <div class="text-[12px] text-muted mt-1">快速录入 FAQ、规则说明或会议纪要</div>
          </button>
        </div>

        <!-- 文件上传区域 -->
        <template v-if="sourceType === 'file'">
          <div
            class="rounded-[12px] border-2 border-dashed p-8 text-center transition-colors duration-150 cursor-pointer"
            :class="dragOver ? 'border-primary bg-primary/5' : 'border-line bg-subtle/40 hover:border-primary/50'"
            @dragover.prevent="dragOver = true"
            @dragleave="dragOver = false"
            @drop.prevent="onDropFiles"
            @click="fileInput?.click()"
          >
            <div class="w-11 h-11 rounded-[10px] bg-elevated border border-line mx-auto flex items-center justify-center text-primary mb-3 shadow-xs">
              <LaIcon name="upload" :size="20" />
            </div>
            <div class="text-[13.5px] font-medium text-ink">
              拖拽文件至此，或者 <span class="text-primary">选择文件</span>
            </div>
            <div class="text-[12px] text-muted mt-1">
              已支持 PDF、DOCX、TXT、MD、HTML，单个文件最大 20MB
            </div>
            <input ref="fileInput" type="file" multiple accept=".pdf,.docx,.txt,.md,.html" class="hidden" @change="onPickFiles" />
          </div>

          <div v-if="selectedFiles.length" class="mt-4 space-y-2">
            <div
              v-for="(f, idx) in selectedFiles"
              :key="f.name + f.size"
              class="flex items-center justify-between px-3 py-2.5 rounded-[10px] border cursor-pointer"
              :class="activePreviewIndex === idx ? 'border-primary bg-primary/[0.03]' : 'border-line bg-elevated'"
              @click="loadFileRawPreview(idx)"
            >
              <div class="flex items-center gap-2.5 min-w-0">
                <LaIcon name="fileText" :size="16" class="text-primary shrink-0" />
                <div class="min-w-0">
                  <div class="text-[13px] font-medium text-ink truncate">{{ f.name }}</div>
                  <div class="text-[11px] text-muted">{{ formatSize(f.size) }}</div>
                </div>
              </div>
              <button
                type="button"
                class="w-7 h-7 rounded-md flex items-center justify-center text-muted hover:text-[#F04438] hover:bg-inset"
                @click.stop="removeFile(idx)"
              >
                <LaIcon name="trash" :size="14" />
              </button>
            </div>
          </div>
        </template>

        <!-- 纯文本录入 -->
        <template v-else>
          <div class="space-y-3">
            <div>
              <div class="text-[12.5px] font-medium text-ink-2 mb-1">文档标题</div>
              <NInput v-model:value="textName" placeholder="例如：售后退款政策说明" />
            </div>
            <div>
              <div class="text-[12.5px] font-medium text-ink-2 mb-1">正文内容</div>
              <NInput
                v-model:value="textContent"
                type="textarea"
                :rows="10"
                placeholder="在此粘贴或输入要索引的文本内容..."
              />
            </div>
          </div>
        </template>

        <div class="mt-6 flex items-center justify-between">
          <NButton type="primary" :disabled="!canNextStep1" @click="goStep2">
            下一步
            <LaIcon name="chevronRight" :size="15" class="ml-1" />
          </NButton>
        </div>
      </div>

      <!-- 右侧原文预览面板（1:1 Dify FilePreview） -->
      <div class="hidden lg:flex flex-1 flex-col border-l border-line bg-subtle/50 overflow-hidden">
        <div class="px-5 py-3.5 border-b border-line bg-elevated/80 flex items-center justify-between">
          <span class="text-[13px] font-semibold text-ink">文件预览</span>
          <span class="text-[11.5px] text-muted">
            {{ sourceType === 'file' ? selectedFiles[activePreviewIndex]?.name || '未选择文件' : textName || '文本录入' }}
          </span>
        </div>
        <div class="flex-1 overflow-y-auto p-5">
          <div v-if="loadingRawPreview" class="py-16 flex justify-center"><NSpin /></div>
          <pre
            v-else-if="sourceType === 'file' ? rawPreviewText : textContent"
            class="text-[12.5px] leading-[1.7] text-ink-2 whitespace-pre-wrap font-sans m-0"
          >{{ sourceType === 'file' ? rawPreviewText : textContent }}</pre>
          <div v-else class="h-full flex flex-col items-center justify-center text-muted text-[13px]">
            上传文件或输入文本后，可在此实时预览原文内容
          </div>
        </div>
      </div>
    </div>

    <!-- STEP 2: 文本分段与清洗（1:1 Dify StepTwo 双栏） -->
    <div v-else-if="step === 2" class="flex-1 min-h-0 flex flex-col lg:flex-row">
      <!-- 左栏：分段、索引、检索配置 -->
      <div class="w-full lg:w-[560px] shrink-0 overflow-y-auto p-6 space-y-6 border-r border-line">
        <div v-if="!existingDatasetId">
          <div class="text-[13px] font-semibold text-ink mb-1.5">知识库名称</div>
          <NInput v-model:value="form.name" placeholder="给知识库起一个清晰的名称" />
        </div>

        <!-- 1. 分段设置 -->
        <div class="space-y-3">
          <div class="text-[13.5px] font-semibold text-ink">分段设置</div>
          <div class="grid grid-cols-2 gap-2.5">
            <button
              type="button"
              class="p-3 rounded-[10px] border text-left"
              :class="segMode === 'auto' ? 'border-primary bg-primary/[0.04] ring-1 ring-primary/30' : 'border-line'"
              @click="segMode = 'auto'; runChunkPreview()"
            >
              <div class="text-[13px] font-semibold text-ink">自动分段与清洗</div>
              <div class="text-[11.5px] text-muted mt-0.5">按段落自动切分（500 字符）</div>
            </button>
            <button
              type="button"
              class="p-3 rounded-[10px] border text-left"
              :class="segMode === 'custom' ? 'border-primary bg-primary/[0.04] ring-1 ring-primary/30' : 'border-line'"
              @click="segMode = 'custom'"
            >
              <div class="text-[13px] font-semibold text-ink">自定义规则</div>
              <div class="text-[11.5px] text-muted mt-0.5">自定义分隔符、长度与清洗规则</div>
            </button>
          </div>

          <div v-if="segMode === 'custom'" class="p-3.5 rounded-[10px] bg-subtle/60 border border-line space-y-3">
            <div class="grid grid-cols-2 gap-2.5">
              <div>
                <div class="text-[11.5px] text-muted mb-1">切片策略</div>
                <NSelect
                  v-model:value="form.split_strategy"
                  size="small"
                  :options="[
                    { label: '按段落', value: 'paragraph' },
                    { label: '固定长度', value: 'fixed' },
                    { label: '按标题', value: 'heading' },
                    { label: '自定义分隔符', value: 'separator' },
                  ]"
                />
              </div>
              <div v-if="form.split_strategy === 'separator'">
                <div class="text-[11.5px] text-muted mb-1">分段标识符</div>
                <NInput v-model:value="form.separator" size="small" placeholder="\n\n" />
              </div>
            </div>
            <div class="grid grid-cols-2 gap-2.5">
              <div>
                <div class="text-[11.5px] text-muted mb-1">分段最大长度</div>
                <NInputNumber v-model:value="form.chunk_size" size="small" :min="50" :max="4000" :step="50" class="!w-full" />
              </div>
              <div>
                <div class="text-[11.5px] text-muted mb-1">分段重叠长度</div>
                <NInputNumber v-model:value="form.chunk_overlap" size="small" :min="0" :max="1000" :step="10" class="!w-full" />
              </div>
            </div>
            <div class="space-y-1.5 pt-1">
              <div class="text-[11.5px] font-medium text-ink-2">文本预处理规则</div>
              <div><NCheckbox v-model:checked="form.clean_whitespace">替换掉连续的空格、换行符和制表符</NCheckbox></div>
              <div><NCheckbox v-model:checked="form.remove_urls_emails">删除所有 URL 和电子邮件地址</NCheckbox></div>
            </div>
            <div class="flex justify-end">
              <NButton size="small" secondary :loading="previewLoading" @click="runChunkPreview">
                <template #icon><LaIcon name="eye" :size="13" /></template>
                预览块
              </NButton>
            </div>
          </div>
        </div>

        <!-- 2. 索引方式（高质量 vs 经济） -->
        <div v-if="!existingDatasetId" class="space-y-3">
          <div class="text-[13.5px] font-semibold text-ink">索引方式</div>
          <div class="grid grid-cols-2 gap-2.5">
            <button
              type="button"
              class="p-3 rounded-[10px] border text-left"
              :class="form.indexing_technique === 'high_quality' ? 'border-primary bg-primary/[0.04] ring-1 ring-primary/30' : 'border-line'"
              @click="form.indexing_technique = 'high_quality'"
            >
              <div class="flex items-center justify-between">
                <span class="text-[13px] font-semibold text-ink">高质量</span>
                <span class="text-[10px] px-1.5 py-0.5 rounded bg-primary/10 text-primary font-medium">推荐</span>
              </div>
              <div class="text-[11.5px] text-muted mt-1">调用 Embedding 模型向量化，语义召回准确度更高</div>
            </button>
            <button
              type="button"
              class="p-3 rounded-[10px] border text-left"
              :class="form.indexing_technique === 'economy' ? 'border-primary bg-primary/[0.04] ring-1 ring-primary/30' : 'border-line'"
              @click="form.indexing_technique = 'economy'; form.search_method = 'full_text_search'"
            >
              <div class="text-[13px] font-semibold text-ink">经济</div>
              <div class="text-[11.5px] text-muted mt-1">离线关键词倒排索引，无需 Embedding 模型，零消耗</div>
            </button>
          </div>

          <div v-if="form.indexing_technique === 'high_quality'">
            <div class="text-[12px] text-muted mb-1">Embedding 模型</div>
            <NSelect
              v-model:value="form.embedding_model_id"
              :options="embedOptions"
              placeholder="选择 Embedding 模型"
              clearable
            />
            <div v-if="!embedOptions.length" class="text-[11.5px] mt-1" style="color: var(--la-warning-text)">
              未检测到 Embedding 模型，建议切换为「经济」模式或前往模型管理添加。
            </div>
          </div>
        </div>

        <!-- 3. 检索设置（向量 / 全文 / 混合） -->
        <div v-if="!existingDatasetId && form.indexing_technique === 'high_quality'" class="space-y-3">
          <div class="text-[13.5px] font-semibold text-ink">检索设置</div>
          <div class="space-y-2">
            <button
              v-for="opt in [
                { value: 'semantic_search', title: '向量检索', desc: '通过生成查询嵌入并查询与其向量表示最相似的文本分段' },
                { value: 'full_text_search', title: '全文检索', desc: '索引文档中的所有词汇，从而允许用户查询任意词汇并返回包含这些词汇的文本片段' },
                { value: 'hybrid_search', title: '混合检索', desc: '同时执行全文检索和向量检索，按权重融合两路召回结果', badge: '推荐' },
              ]"
              :key="opt.value"
              type="button"
              class="w-full p-3 rounded-[10px] border text-left"
              :class="form.search_method === opt.value ? 'border-primary bg-primary/[0.04] ring-1 ring-primary/30' : 'border-line'"
              @click="form.search_method = opt.value as any"
            >
              <div class="flex items-center gap-2">
                <span class="text-[13px] font-semibold text-ink">{{ opt.title }}</span>
                <span v-if="opt.badge" class="text-[10px] px-1.5 py-0.5 rounded bg-primary/10 text-primary font-medium">{{ opt.badge }}</span>
              </div>
              <div class="text-[11.5px] text-muted mt-0.5">{{ opt.desc }}</div>
            </button>
          </div>

          <div v-if="form.search_method === 'hybrid_search'" class="p-3 rounded-[10px] bg-subtle border border-line">
            <div class="flex items-center justify-between text-[12px] mb-1">
              <span class="text-primary font-medium">语义 {{ form.weights.toFixed(1) }}</span>
              <span class="text-ink-2 font-medium">关键词 {{ (1 - form.weights).toFixed(1) }}</span>
            </div>
            <NSlider v-model:value="form.weights" :min="0.1" :max="0.9" :step="0.1" />
          </div>

          <div class="grid grid-cols-2 gap-3">
            <div>
              <div class="text-[12px] text-muted mb-1">Top K</div>
              <NInputNumber v-model:value="form.top_k" size="small" :min="1" :max="20" class="!w-full" />
            </div>
            <div>
              <div class="flex items-center justify-between mb-1">
                <span class="text-[12px] text-muted">Score 阈值</span>
                <NSwitch v-model:value="form.score_threshold_enabled" size="small" :round="false" />
              </div>
              <NInputNumber
                v-model:value="form.score_threshold"
                size="small"
                :disabled="!form.score_threshold_enabled"
                :min="0"
                :max="1"
                :step="0.05"
                class="!w-full"
              />
            </div>
          </div>
        </div>

        <div class="pt-3 border-t border-line flex items-center justify-between">
          <NButton @click="step = 1">上一步</NButton>
          <NButton type="primary" :loading="submitting" @click="saveAndProcess">
            保存并处理
          </NButton>
        </div>
      </div>

      <!-- 右栏：实时分段预览（1:1 Dify PreviewPanel） -->
      <div class="flex-1 flex flex-col bg-subtle/50 overflow-hidden">
        <div class="px-5 py-3.5 border-b border-line bg-elevated/80 flex items-center justify-between gap-3">
          <div class="flex items-center gap-2">
            <span class="text-[13.5px] font-semibold text-ink">分段预览</span>
            <span class="text-[11.5px] px-2 py-0.5 rounded-full bg-primary/10 text-primary font-medium">
              共 {{ previewTotal }} 个预估分段
            </span>
          </div>
          <NSelect
            v-if="sourceType === 'file' && selectedFiles.length > 1"
            :value="activePreviewIndex"
            size="small"
            class="!w-[200px]"
            :options="selectedFiles.map((f, i) => ({ label: f.name, value: i }))"
            @update:value="(i: number) => { activePreviewIndex = i; runChunkPreview() }"
          />
        </div>
        <div class="flex-1 overflow-y-auto p-5 space-y-2.5">
          <div v-if="previewLoading" class="py-16 flex justify-center"><NSpin /></div>
          <div
            v-for="c in previewChunks"
            :key="c.position"
            class="bg-elevated border border-line rounded-[12px] p-3.5 shadow-xs space-y-2"
          >
            <div class="flex items-center justify-between text-[11.5px] text-muted">
              <span class="font-mono font-semibold text-ink-2">#Chunk-{{ String(c.position + 1).padStart(2, '0') }}</span>
              <span>{{ c.content.length }} 字符 · {{ c.tokens }} tokens</span>
            </div>
            <div class="text-[12.5px] text-ink leading-[1.6] whitespace-pre-wrap">{{ c.content }}</div>
            <div v-if="c.keywords?.length" class="flex flex-wrap gap-1 pt-1">
              <span
                v-for="kw in c.keywords"
                :key="kw"
                class="text-[10.5px] px-1.5 py-0.5 rounded bg-inset text-muted"
              >
                # {{ kw }}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- STEP 3: 处理并完成 -->
    <div v-else class="flex-1 overflow-y-auto p-8">
      <div class="max-w-[700px] mx-auto space-y-6">
        <div class="flex items-center gap-3">
          <span class="w-11 h-11 rounded-[12px] bg-[#16B364]/15 text-[#16B364] flex items-center justify-center">
            <LaIcon name="check" :size="22" />
          </span>
          <div>
            <h2 class="text-[18px] font-semibold text-ink m-0">知识库已创建并开始处理</h2>
            <p class="text-[13px] text-muted mt-0.5 mb-0">
              文档正在后台自动解析分段与建立索引，完成后即可在工作流的「知识检索」节点中引用。
            </p>
          </div>
        </div>

        <div class="la-card p-4 space-y-3">
          <div class="text-[13px] font-semibold text-ink">文档索引进度</div>
          <div
            v-for="doc in createdDocs"
            :key="doc.id"
            class="p-3 rounded-[10px] border border-line bg-subtle/40 space-y-2"
          >
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-2 min-w-0">
                <LaIcon name="fileText" :size="15" class="text-primary shrink-0" />
                <span class="text-[13px] font-medium text-ink truncate">{{ doc.name }}</span>
              </div>
              <StatusTag :status="doc.status" />
            </div>
            <div class="h-1.5 rounded-full bg-inset overflow-hidden">
              <div
                class="h-full rounded-full transition-[width] duration-300"
                :style="{
                  width: `${doc.status === 'completed' ? 100 : doc.progress || 15}%`,
                  background: doc.status === 'failed' ? '#F04438' : '#2970FF',
                }"
              />
            </div>
            <div v-if="doc.error" class="text-[11.5px]" style="color: var(--la-error-text)">{{ doc.error }}</div>
          </div>
        </div>

        <div class="la-card p-4 grid grid-cols-2 sm:grid-cols-4 gap-3 text-[12.5px]">
          <div>
            <div class="text-muted text-[11.5px]">分段模式</div>
            <div class="text-ink font-medium mt-0.5">{{ segMode === 'auto' ? '自动分段' : form.split_strategy }}</div>
          </div>
          <div>
            <div class="text-muted text-[11.5px]">最大长度</div>
            <div class="text-ink font-medium mt-0.5">{{ form.chunk_size }} 字符</div>
          </div>
          <div>
            <div class="text-muted text-[11.5px]">索引方式</div>
            <div class="text-ink font-medium mt-0.5">{{ form.indexing_technique === 'economy' ? '经济（倒排）' : '高质量（向量）' }}</div>
          </div>
          <div>
            <div class="text-muted text-[11.5px]">检索策略</div>
            <div class="text-ink font-medium mt-0.5">
              {{ { semantic_search: '向量检索', full_text_search: '全文检索', hybrid_search: '混合检索' }[form.search_method] }}
            </div>
          </div>
        </div>

        <div class="flex items-center gap-3">
          <NButton type="primary" @click="router.push(`/knowledge/${createdDatasetId}`)">
            前往文档
            <LaIcon name="chevronRight" :size="15" class="ml-1" />
          </NButton>
          <NButton @click="router.push('/knowledge')">返回知识库列表</NButton>
        </div>
      </div>
    </div>
  </div>
</template>
