<script setup lang="ts">
import { computed, inject, nextTick, onBeforeUnmount, onMounted, provide, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { WORKFLOW_DETAIL_KEY } from './workflowContext'
import { VueFlow } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { MiniMap } from '@vue-flow/minimap'
import {
  NButton,
  NDropdown,
  NInput,
  NPopover,
  NSelect,
  NSpin,
  NTooltip,
  useMessage,
} from 'naive-ui'
import WorkflowNode from '@/components/workflow/WorkflowNode.vue'
import WorkflowNoteNode from '@/components/workflow/WorkflowNoteNode.vue'
import WorkflowCustomEdge from '@/components/workflow/WorkflowCustomEdge.vue'
import NodeConfigPanel from '@/components/workflow/NodeConfigPanel.vue'
import BlockSelectorPopover from '@/components/workflow/BlockSelectorPopover.vue'
import ChatflowPreviewPanel from '@/components/workflow/ChatflowPreviewPanel.vue'
import WorkflowRunPanel from '@/components/workflow/WorkflowRunPanel.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import { workflowApi } from '@/api/workflows'
import { modelApi, knowledgeApi } from '@/api/knowledge'
import type { Dataset, ModelConfig, NodeDefinition, WorkflowMode, WorkflowVarItem } from '@/types'
import { useThemeStore } from '@/stores/theme'
import { formatDate } from '@/utils/format'

import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import '@vue-flow/minimap/dist/style.css'

const route = useRoute()
const router = useRouter()
const message = useMessage()
const themeStore = useThemeStore()
const detailCtx = inject(WORKFLOW_DETAIL_KEY, null)

const workflowId = computed(() => route.params.id as string)
const flowInstance = ref<any>(null)
const zoomPercent = ref(100)
const showMiniMap = ref(true)
const controlMode = ref<'pointer' | 'hand'>('hand')
const addBlockOpen = ref(false)
const checklistOpen = ref(false)
const publishPopover = ref(false)

const loading = ref(true)
const saving = ref(false)
const publishing = ref(false)
const lastSavedAt = ref('')
const wfMode = ref<WorkflowMode>('workflow')
const wfIcon = ref('⚡')
const wfIconBg = ref('#EEF2FF')
const wfStatus = ref('draft')
const wfVersion = ref(1)
const wfPublishedAt = ref<string | null>(null)
const wfSiteEnabled = ref(true)
const wfWebappPath = ref('')
const publishNote = ref('')
const name = ref('')
const description = ref('')
const features = ref<{ welcome_message?: string; opening_questions?: string[] }>({})
const envVars = ref<WorkflowVarItem[]>([])
const convVars = ref<WorkflowVarItem[]>([])
const versions = ref<any[]>([])

const nodes = ref<any[]>([])
const edges = ref<any[]>([])
const selectedId = ref<string | null>(null)
const definitions = ref<NodeDefinition[]>([])
const models = ref<ModelConfig[]>([])
const datasets = ref<Dataset[]>([])

// 右侧辅助面板（互斥）
const rightSidePanel = ref<'none' | 'preview' | 'env' | 'conv' | 'features' | 'versions'>('none')
const nodeLastRunMap = ref<Record<string, any>>({})
const singleRunning = ref(false)

const history = ref<string[]>([])
const historyIndex = ref(-1)
let autoSaveTimer: number | null = null

const selectedNode = computed(() => nodes.value.find((n) => n.id === selectedId.value && n.type !== 'note') || null)
const startNode = computed(() => nodes.value.find((n) => (n.data?.__nodeType || n.type) === 'start'))
const startParams = computed<{ name: string; type: string; required: boolean; default: any; description?: string }[]>(
  () => (startNode.value?.data?.params as any[]) || [],
)

/** 上游变量列表 */
const upstreamVars = computed(() => {
  const list: { label: string; value: string; group?: string }[] = []
  if (wfMode.value === 'chatflow') {
    list.push(
      { label: 'sys.query (用户提问)', value: 'sys.query', group: 'sys' },
      { label: 'sys.dialogue_count (对话轮数)', value: 'sys.dialogue_count', group: 'sys' },
      { label: 'sys.conversation_id', value: 'sys.conversation_id', group: 'sys' },
    )
  }
  for (const ev of envVars.value) {
    if (ev.name) list.push({ label: `env.${ev.name}`, value: `env.${ev.name}`, group: 'env' })
  }
  for (const cv of convVars.value) {
    if (cv.name) list.push({ label: `conv.${cv.name}`, value: `conv.${cv.name}`, group: 'conv' })
  }
  for (const n of nodes.value) {
    if (n.id === selectedId.value || n.type === 'note') continue
    const ntype = n.data?.__nodeType || n.type
    const def = definitions.value.find((d) => d.type === ntype)
    if (ntype === 'start') {
      for (const p of (n.data?.params as any[]) || []) {
        if (p.name) list.push({ label: `start.${p.name}`, value: `start.${p.name}` })
      }
      continue
    }
    const outs = def?.outputs?.length ? def.outputs : [{ name: 'text', type: 'string' }]
    for (const o of outs) {
      list.push({ label: `${n.data?.title || n.id}.${o.name}`, value: `${n.id}.${o.name}` })
    }
  }
  return list
})

/** 当前选中节点的下游节点 */
const selectedNextNodes = computed(() => {
  if (!selectedId.value) return []
  return edges.value
    .filter((e) => e.source === selectedId.value)
    .map((e) => {
      const target = nodes.value.find((n) => n.id === e.target)
      return target
        ? {
            id: target.id,
            title: target.data?.title || target.id,
            type: target.data?.__nodeType || target.type,
            handle: e.sourceHandle,
          }
        : null
    })
    .filter(Boolean) as { id: string; title: string; type: string; handle?: string | null }[]
})

/** Dify 检查清单（实时校验画布问题） */
const checklistIssues = computed(() => {
  const issues: { nodeId?: string; title: string; message: string }[] = []
  const execNodes = nodes.value.filter((n) => n.type !== 'note')
  const types = execNodes.map((n) => n.data?.__nodeType || n.type)
  if (!types.includes('start')) {
    issues.push({ title: '全局', message: '缺少「开始」节点' })
  }
  if (!types.includes('answer') && !types.includes('end')) {
    issues.push({ title: '全局', message: wfMode.value === 'chatflow' ? '缺少「直接回复」节点' : '缺少「结束」节点' })
  }
  for (const n of execNodes) {
    const ntype = n.data?.__nodeType || n.type
    if (ntype === 'llm' && !n.data?.user_prompt && wfMode.value !== 'chatflow') {
      issues.push({ nodeId: n.id, title: n.data?.title || n.id, message: '未填写 User 提示词' })
    }
    if (ntype === 'knowledge' && !(n.data?.dataset_ids || []).length) {
      issues.push({ nodeId: n.id, title: n.data?.title || n.id, message: '未绑定任何知识库' })
    }
    if (ntype === 'http' && !n.data?.url) {
      issues.push({ nodeId: n.id, title: n.data?.title || n.id, message: '未配置请求 URL' })
    }
    if (ntype !== 'start') {
      const hasIn = edges.value.some((e) => e.target === n.id)
      if (!hasIn) issues.push({ nodeId: n.id, title: n.data?.title || n.id, message: '节点未连接上游入口' })
    }
  }
  return issues
})

function uid(prefix: string) {
  let i = 1
  while (nodes.value.some((n) => n.id === `${prefix}_${i}`)) i++
  return `${prefix}_${i}`
}

function cleanData(data: Record<string, any>) {
  const out: Record<string, any> = {}
  for (const [k, v] of Object.entries(data)) if (!k.startsWith('__')) out[k] = v
  return out
}

function serializeNodes() {
  return nodes.value.map((n) => ({
    id: n.id,
    type: n.type === 'note' ? 'note' : n.data?.__nodeType || n.type,
    position: { x: Math.round(n.position.x), y: Math.round(n.position.y) },
    data: cleanData(n.data || {}),
  }))
}

function decorateNode(node: any): any {
  if (node.type === 'note') {
    return { ...node, type: 'note', data: { theme: 'yellow', text: '', ...node.data } }
  }
  const ntype = node.data?.__nodeType || node.type
  const def = definitions.value.find((d) => d.type === ntype)
  return {
    ...node,
    type: 'la',
    data: {
      ...node.data,
      __nodeType: ntype,
      __label: def?.label || ntype,
      __icon: def?.icon,
      __color: def?.color,
    },
  }
}

function decorateEdge(e: any): any {
  return {
    ...e,
    type: 'custom',
    animated: false,
    data: { ...(e.data || {}) },
  }
}

function scheduleAutoSave() {
  if (autoSaveTimer) window.clearTimeout(autoSaveTimer)
  autoSaveTimer = window.setTimeout(() => {
    save(true)
  }, 1500)
}

function snapshot(triggerSave = true) {
  const serialized = JSON.stringify({
    nodes: serializeNodes(),
    edges: edges.value.map((e) => ({ id: e.id, source: e.source, target: e.target, sourceHandle: e.sourceHandle ?? null })),
  })
  if (history.value[historyIndex.value] !== serialized) {
    history.value = history.value.slice(0, historyIndex.value + 1)
    history.value.push(serialized)
    if (history.value.length > 40) history.value.shift()
    historyIndex.value = history.value.length - 1
  }
  if (triggerSave) scheduleAutoSave()
}

function applySnapshot(json: string) {
  const parsed = JSON.parse(json)
  nodes.value = (parsed.nodes || []).map(decorateNode)
  edges.value = (parsed.edges || []).map(decorateEdge)
}

function undo() {
  if (historyIndex.value <= 0) return
  historyIndex.value -= 1
  applySnapshot(history.value[historyIndex.value])
}

function redo() {
  if (historyIndex.value >= history.value.length - 1) return
  historyIndex.value += 1
  applySnapshot(history.value[historyIndex.value])
}

function createNodeData(def: NodeDefinition): Record<string, any> {
  const data: Record<string, any> = { title: def.label, desc: '' }
  if (def.type === 'llm') {
    data.user_prompt = wfMode.value === 'chatflow' ? '{{sys.query}}' : '{{start.query}}'
    data.memory_enabled = wfMode.value === 'chatflow'
    data.temperature = 0.7
    data.max_tokens = 2048
  } else if (def.type === 'answer') {
    data.answer = ''
  } else if (def.type === 'end') {
    data.outputs = [{ name: 'output', value_selector: '' }]
  } else if (def.type === 'condition') {
    data.cases = [{ id: 'true', logical_operator: 'and', conditions: [{ variable: '', operator: 'contains', value: '' }] }]
  } else if (def.type === 'question_classifier') {
    data.query = wfMode.value === 'chatflow' ? '{{sys.query}}' : '{{start.query}}'
    data.classes = [
      { id: 'class_1', name: '分类 1' },
      { id: 'class_2', name: '分类 2' },
    ]
  } else if (def.type === 'variable') {
    data.name = 'my_var'
    data.value = ''
  } else if (def.type === 'code') {
    data.expression = ''
    data.output_key = 'result'
  } else if (def.type === 'template') {
    data.template = ''
  } else if (def.type === 'variable_aggregator') {
    data.variables = []
  } else if (def.type === 'knowledge') {
    data.dataset_ids = []
    data.query = wfMode.value === 'chatflow' ? '{{sys.query}}' : '{{start.query}}'
    data.top_k = 4
    data.threshold = 0.3
  } else if (def.type === 'http') {
    data.method = 'GET'
    data.timeout = 20
  }
  return data
}

function addNode(def: NodeDefinition, pos?: { x: number; y: number }) {
  addBlockOpen.value = false
  const id = uid(def.type)
  const position = pos || { x: 260 + (nodes.value.length % 4) * 70, y: 140 + (nodes.value.length % 5) * 60 }
  const node = decorateNode({ id, type: def.type, position, data: createNodeData(def) })
  nodes.value = [...nodes.value, node]
  selectedId.value = id
  nextTick(() => snapshot())
  return id
}

function addNoteNode() {
  const id = uid('note')
  const node = decorateNode({
    id,
    type: 'note',
    position: { x: 200 + Math.random() * 140, y: 80 + Math.random() * 100 },
    data: { theme: 'yellow', text: '' },
  })
  nodes.value = [...nodes.value, node]
  nextTick(() => snapshot())
}

function appendNodeAfter(sourceNodeId: string, sourceHandle: string | null, def: NodeDefinition) {
  const src = nodes.value.find((n) => n.id === sourceNodeId)
  const pos = src ? { x: src.position.x + 310, y: src.position.y } : undefined
  const newId = addNode(def, pos)
  edges.value = [
    ...edges.value,
    decorateEdge({
      id: `e_${sourceNodeId}_${newId}_${Math.random().toString(36).slice(2, 6)}`,
      source: sourceNodeId,
      target: newId,
      sourceHandle: sourceHandle || undefined,
    }),
  ]
  snapshot()
}

function insertNodeOnEdge(edgeId: string, def: NodeDefinition) {
  const edge = edges.value.find((e) => e.id === edgeId)
  if (!edge) return
  const src = nodes.value.find((n) => n.id === edge.source)
  const tgt = nodes.value.find((n) => n.id === edge.target)
  const midPos =
    src && tgt
      ? { x: Math.round((src.position.x + tgt.position.x) / 2), y: Math.round((src.position.y + tgt.position.y) / 2) }
      : undefined
  const newId = addNode(def, midPos)
  edges.value = [
    ...edges.value.filter((e) => e.id !== edgeId),
    decorateEdge({
      id: `e_${edge.source}_${newId}_${Math.random().toString(36).slice(2, 5)}`,
      source: edge.source,
      target: newId,
      sourceHandle: edge.sourceHandle || undefined,
    }),
    decorateEdge({
      id: `e_${newId}_${edge.target}_${Math.random().toString(36).slice(2, 5)}`,
      source: newId,
      target: edge.target,
    }),
  ]
  snapshot()
}

function removeEdge(edgeId: string) {
  edges.value = edges.value.filter((e) => e.id !== edgeId)
  snapshot()
}

function onConnect(connection: any) {
  const id = `e_${connection.source}_${connection.target}_${Math.random().toString(36).slice(2, 6)}`
  edges.value = [...edges.value, decorateEdge({ ...connection, id })]
  snapshot()
}

function updateNodeById(id: string, partial: Record<string, any>) {
  const target = nodes.value.find((n) => n.id === id)
  if (!target) return
  target.data = { ...target.data, ...partial }
  snapshot()
}

function removeNodeById(id: string) {
  const target = nodes.value.find((n) => n.id === id)
  if (target && (target.data?.__nodeType || target.type) === 'start') {
    message.warning('开始节点不可删除')
    return
  }
  nodes.value = nodes.value.filter((n) => n.id !== id)
  edges.value = edges.value.filter((e) => e.source !== id && e.target !== id)
  if (selectedId.value === id) selectedId.value = null
  snapshot()
}

function duplicateNodeById(id: string) {
  const src = nodes.value.find((n) => n.id === id)
  if (!src) return
  const ntype = src.data?.__nodeType || src.type
  const newId = uid(ntype)
  const clone = decorateNode({
    id: newId,
    type: ntype,
    position: { x: src.position.x + 40, y: src.position.y + 40 },
    data: { ...cleanData(src.data), title: `${src.data?.title || ntype} 副本` },
  })
  nodes.value = [...nodes.value, clone]
  selectedId.value = newId
  snapshot()
}

async function runSingleNodeById(id: string) {
  selectedId.value = id
  singleRunning.value = true
  try {
    await save(true)
    const inputs: Record<string, any> = {}
    for (const p of startParams.value) inputs[p.name] = p.default ?? '测试输入'
    if (wfMode.value === 'chatflow') inputs.query = '你好，请做一个简要测试回复'
    const res = await workflowApi.runSingleNode(workflowId.value, id, inputs)
    nodeLastRunMap.value[id] = {
      status: 'succeeded',
      inputs: res.inputs,
      outputs: res.outputs,
      duration_ms: res.duration_ms,
    }
    const target = nodes.value.find((n) => n.id === id)
    if (target) {
      target.data.__status = 'succeeded'
      target.data.__durationMs = res.duration_ms
    }
    message.success(`节点单步运行成功 (${res.duration_ms}ms)`)
  } catch (err: any) {
    nodeLastRunMap.value[id] = { status: 'failed', error: err?.message || '运行失败' }
    const target = nodes.value.find((n) => n.id === id)
    if (target) target.data.__status = 'failed'
  } finally {
    singleRunning.value = false
  }
}

/** 自动整理布局（横向分层） */
function autoLayout() {
  const execNodes = nodes.value.filter((n) => n.type !== 'note')
  const adj = new Map<string, string[]>()
  const indeg = new Map<string, number>()
  execNodes.forEach((n) => {
    adj.set(n.id, [])
    indeg.set(n.id, 0)
  })
  edges.value.forEach((e) => {
    adj.get(e.source)?.push(e.target)
    indeg.set(e.target, (indeg.get(e.target) || 0) + 1)
  })
  const queue = execNodes.filter((n) => (indeg.get(n.id) || 0) === 0).map((n) => n.id)
  const level = new Map<string, number>()
  queue.forEach((id) => level.set(id, 0))
  while (queue.length) {
    const cur = queue.shift()!
    for (const nxt of adj.get(cur) || []) {
      level.set(nxt, Math.max(level.get(nxt) || 0, (level.get(cur) || 0) + 1))
      indeg.set(nxt, (indeg.get(nxt) || 0) - 1)
      if ((indeg.get(nxt) || 0) === 0) queue.push(nxt)
    }
  }
  const counters = new Map<number, number>()
  execNodes.forEach((n) => {
    const lv = level.get(n.id) || 0
    const idx = counters.get(lv) || 0
    counters.set(lv, idx + 1)
    n.position = { x: 80 + lv * 310, y: 120 + idx * 170 }
  })
  snapshot()
  nextTick(() => flowInstance.value?.fitView({ padding: 0.25, duration: 240 }))
}

function buildGraph() {
  return {
    nodes: serializeNodes(),
    edges: edges.value.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      sourceHandle: e.sourceHandle ?? null,
    })),
  }
}

const canOpenWebApp = computed(
  () => wfStatus.value === 'published' && wfSiteEnabled.value && Boolean(wfWebappPath.value),
)

const webAppTooltip = computed(() => {
  if (wfStatus.value !== 'published') return '请先发布工作流后再打开 Web 应用'
  if (!wfSiteEnabled.value) return 'Web 应用入口已在「访问入口」中停用'
  return ''
})

function openWebApp() {
  if (!canOpenWebApp.value || !wfWebappPath.value) return
  publishPopover.value = false
  window.open(`${window.location.origin}${wfWebappPath.value}`, '_blank', 'noopener,noreferrer')
}

async function save(silent = false) {
  saving.value = true
  try {
    const wf = await workflowApi.update(workflowId.value, {
      name: name.value,
      description: description.value,
      graph: buildGraph(),
      features: features.value,
      environment_variables: envVars.value,
      conversation_variables: convVars.value,
    })
    wfVersion.value = wf.version
    wfStatus.value = wf.status
    wfPublishedAt.value = wf.published_at || null
    wfSiteEnabled.value = wf.site_enabled !== false
    wfWebappPath.value = wf.webapp_path || ''
    detailCtx?.updateLocalWorkflow(wf)
    lastSavedAt.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
    if (!silent) message.success('草稿已保存')
  } finally {
    saving.value = false
  }
}

async function publish() {
  if (checklistIssues.value.length) {
    checklistOpen.value = true
    message.warning(`还有 ${checklistIssues.value.length} 项检查未通过，请先修复`)
    return
  }
  publishing.value = true
  try {
    await save(true)
    const noteText = publishNote.value.trim() || '发布更新'
    const wf = await workflowApi.publish(workflowId.value, noteText)
    wfStatus.value = wf.status
    wfVersion.value = wf.version
    wfPublishedAt.value = wf.published_at || null
    wfSiteEnabled.value = wf.site_enabled !== false
    wfWebappPath.value = wf.webapp_path || ''
    publishNote.value = ''
    detailCtx?.updateLocalWorkflow(wf)
    message.success(`已发布 v${wf.version}，可通过 Web 应用访问`)
  } finally {
    publishing.value = false
  }
}

function exportDsl() {
  const payload = {
    name: name.value,
    description: description.value,
    mode: wfMode.value,
    icon: wfIcon.value,
    icon_bg: wfIconBg.value,
    graph: buildGraph(),
    features: features.value,
    environment_variables: envVars.value,
    conversation_variables: convVars.value,
  }
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${name.value || 'workflow'}.dsl.json`
  a.click()
  URL.revokeObjectURL(url)
  publishPopover.value = false
  message.success('已导出 DSL')
}

async function openVersions() {
  rightSidePanel.value = rightSidePanel.value === 'versions' ? 'none' : 'versions'
  if (rightSidePanel.value === 'versions') {
    versions.value = await workflowApi.versions(workflowId.value)
  }
}

async function restoreVer(versionId: string) {
  const wf = await workflowApi.restoreVersion(workflowId.value, versionId)
  wfVersion.value = wf.version
  nodes.value = (wf.graph?.nodes || []).map(decorateNode)
  edges.value = (wf.graph?.edges || []).map(decorateEdge)
  snapshot(false)
  message.success('已恢复到所选版本')
  versions.value = await workflowApi.versions(workflowId.value)
}

function resetRunStatus() {
  nodes.value.forEach((n) => {
    if (n.data) {
      n.data.__status = undefined
      n.data.__durationMs = undefined
    }
  })
  edges.value.forEach((e) => {
    if (e.data) e.data._status = undefined
  })
}

function onNodeStatus(payload: { nodeId: string; status: string; durationMs?: number; outputs?: any; error?: string }) {
  const target = nodes.value.find((n) => n.id === payload.nodeId)
  if (target) {
    target.data.__status = payload.status
    if (payload.durationMs !== undefined) target.data.__durationMs = payload.durationMs
  }
  if (payload.status === 'succeeded' || payload.status === 'failed') {
    nodeLastRunMap.value[payload.nodeId] = {
      status: payload.status,
      outputs: payload.outputs,
      error: payload.error,
      duration_ms: payload.durationMs,
    }
    edges.value.forEach((e) => {
      if (e.target === payload.nodeId) e.data = { ...(e.data || {}), _status: payload.status }
    })
  }
}

function onPaneReady(instance: any) {
  flowInstance.value = instance
  zoomPercent.value = Math.round((instance.getViewport?.().zoom || 1) * 100)
  nextTick(() => instance.fitView?.({ padding: 0.28 }))
}

function onViewportChange(vp: any) {
  if (vp?.zoom) zoomPercent.value = Math.round(vp.zoom * 100)
}

const zoomOptions = [
  { label: '200%', key: '2' },
  { label: '100%', key: '1' },
  { label: '75%', key: '0.75' },
  { label: '50%', key: '0.5' },
  { label: '自适应视图', key: 'fit' },
  { type: 'divider', key: 'd' },
  { label: '显示/隐藏缩略图', key: 'minimap' },
]

function onZoomSelect(key: string) {
  if (key === 'fit') flowInstance.value?.fitView({ padding: 0.25, duration: 200 })
  else if (key === 'minimap') showMiniMap.value = !showMiniMap.value
  else flowInstance.value?.zoomTo(Number(key), { duration: 180 })
}

function locateNode(id?: string) {
  if (!id) return
  selectedId.value = id
  checklistOpen.value = false
  const target = nodes.value.find((n) => n.id === id)
  if (target && flowInstance.value?.setCenter) {
    flowInstance.value.setCenter(target.position.x + 120, target.position.y + 60, { zoom: 1, duration: 250 })
  }
}

async function load() {
  loading.value = true
  try {
    const [wf, defs, mdl, ds] = await Promise.all([
      workflowApi.detail(workflowId.value),
      workflowApi.nodeDefinitions(),
      modelApi.available(),
      knowledgeApi.datasets({ page: 1, page_size: 100 }),
    ])
    definitions.value = defs
    models.value = mdl
    datasets.value = ds.items
    name.value = wf.name
    description.value = wf.description || ''
    wfMode.value = wf.mode || 'workflow'
    wfIcon.value = wf.icon || (wf.mode === 'chatflow' ? '💬' : '⚡')
    wfIconBg.value = wf.icon_bg || (wf.mode === 'chatflow' ? '#E0F2FE' : '#EEF2FF')
    wfStatus.value = wf.status || 'draft'
    wfVersion.value = wf.version || 1
    wfPublishedAt.value = wf.published_at || null
    wfSiteEnabled.value = wf.site_enabled !== false
    wfWebappPath.value = wf.webapp_path || ''
    detailCtx?.updateLocalWorkflow(wf)
    features.value = wf.features || {}
    envVars.value = wf.environment_variables || []
    convVars.value = wf.conversation_variables || []
    nodes.value = (wf.graph?.nodes || []).map(decorateNode)
    edges.value = (wf.graph?.edges || []).map(decorateEdge)
    lastSavedAt.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
    snapshot(false)
  } finally {
    loading.value = false
  }
}

provide('la-workflow-ctx', {
  definitions,
  models,
  datasets,
  mode: wfMode,
  appendNodeAfter,
  insertNodeOnEdge,
  removeEdge,
  updateNodeById,
  removeNodeById,
  duplicateNodeById,
  runSingleNodeById,
})

function onGlobalKey(e: KeyboardEvent) {
  const tag = (e.target as HTMLElement)?.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA') return
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
    e.preventDefault()
    if (e.shiftKey) redo()
    else undo()
  } else if (e.key === 'v' || e.key === 'V') {
    controlMode.value = 'pointer'
  } else if (e.key === 'h' || e.key === 'H') {
    controlMode.value = 'hand'
  }
}

onMounted(() => {
  load()
  window.addEventListener('keydown', onGlobalKey)
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onGlobalKey)
  if (autoSaveTimer) window.clearTimeout(autoSaveTimer)
})
</script>

<template>
  <div
    class="h-full w-full relative overflow-hidden select-none"
    :style="{ background: themeStore.isDark ? '#0C111D' : '#F2F4F7' }"
  >
    <div v-if="loading" class="h-full flex items-center justify-center"><NSpin size="large" /></div>

    <template v-else>
      <!-- 全屏点阵画布 -->
      <VueFlow
        v-model:nodes="nodes"
        v-model:edges="edges"
        :pan-on-drag="controlMode === 'hand'"
        :selection-on-drag="controlMode === 'pointer'"
        :min-zoom="0.25"
        :max-zoom="2"
        class="h-full w-full"
        @pane-ready="onPaneReady"
        @viewport-change="onViewportChange"
        @node-click="(e: any) => { if (e.node.type !== 'note') selectedId = e.node.id }"
        @node-drag-stop="snapshot()"
        @connect="onConnect"
        @pane-click="selectedId = null"
      >
        <template #node-la="nodeProps">
          <WorkflowNode v-bind="nodeProps" />
        </template>
        <template #node-note="noteProps">
          <WorkflowNoteNode v-bind="noteProps" />
        </template>
        <template #edge-custom="edgeProps">
          <WorkflowCustomEdge v-bind="edgeProps" />
        </template>

        <Background
          :gap="16"
          :size="1.2"
          :color="themeStore.isDark ? 'rgba(148,163,184,0.18)' : 'rgba(16,24,40,0.12)'"
        />

        <!-- 右下缩略图（悬浮在缩放条正上方，1:1 Dify） -->
        <MiniMap
          v-if="showMiniMap"
          pannable
          zoomable
          position="bottom-right"
          class="!mb-[54px] !mr-[14px] !w-[120px] !h-[78px] !rounded-[10px] !border !border-line !shadow-md"
        />
      </VueFlow>

      <!-- 1. 顶部悬浮 Header（1:1 Dify HeaderInNormal） -->
      <div class="pointer-events-none absolute top-3 left-3 right-3 z-20 flex items-center justify-between gap-2">
        <!-- 左侧：图标 + 名称 + 模式 + 自动保存状态 -->
        <div class="pointer-events-auto flex items-center gap-2 px-2.5 h-[42px] rounded-[12px] bg-elevated/95 border border-line shadow-sm backdrop-blur-md">
          <span
            class="w-7 h-7 rounded-[7px] flex items-center justify-center text-[15px] shrink-0"
            :style="{ background: wfIconBg }"
          >
            {{ wfIcon }}
          </span>
          <input
            v-model="name"
            type="text"
            class="w-[150px] sm:w-[190px] bg-transparent border border-transparent hover:border-line focus:border-primary rounded-[6px] px-1.5 py-0.5 text-[13.5px] font-semibold text-ink outline-none"
            @blur="save(true)"
          />
          <span
            class="text-[10.5px] font-semibold px-1.5 py-0.5 rounded shrink-0"
            :style="
              wfMode === 'chatflow'
                ? { background: 'var(--la-info-bg)', color: 'var(--la-info-text)' }
                : { background: 'rgba(97,114,243,0.12)', color: '#6172F3' }
            "
          >
            {{ wfMode === 'chatflow' ? '对话工作流' : '编排工作流' }}
          </span>
          <span class="hidden lg:inline text-[11.5px] text-muted border-l border-line pl-2">
            {{ saving ? '保存中...' : `已自动保存 ${lastSavedAt}` }}
            · {{ wfStatus === 'published' ? `已发布 v${wfVersion}` : '草稿' }}
          </span>
        </div>

        <!-- 右侧：预览/运行 + 变量/功能 + 检查清单 + 版本历史 + 发布 -->
        <div class="pointer-events-auto flex items-center gap-1.5">
          <!-- 运行 / 预览主按钮 -->
          <div class="flex items-center p-1 rounded-[10px] bg-elevated/95 border border-line shadow-sm backdrop-blur-md gap-1">
            <button
              type="button"
              class="inline-flex items-center gap-1.5 px-3 h-[30px] rounded-[7px] text-[12.5px] font-semibold transition-colors duration-150"
              :class="
                rightSidePanel === 'preview'
                  ? 'bg-primary text-white'
                  : 'text-primary bg-primary/10 hover:bg-primary/15'
              "
              @click="rightSidePanel = rightSidePanel === 'preview' ? 'none' : 'preview'"
            >
              <LaIcon :name="wfMode === 'chatflow' ? 'chatSmile' : 'play'" :size="14" />
              <span>{{ wfMode === 'chatflow' ? '预览' : '运行' }}</span>
            </button>

            <NTooltip>
              <template #trigger>
                <button
                  type="button"
                  class="w-[30px] h-[30px] rounded-[7px] flex items-center justify-center transition-colors duration-150"
                  :class="rightSidePanel === 'env' ? 'bg-primary/12 text-primary' : 'text-muted hover:text-ink hover:bg-inset'"
                  @click="rightSidePanel = rightSidePanel === 'env' ? 'none' : 'env'"
                >
                  <LaIcon name="variable" :size="15" />
                </button>
              </template>
              环境变量 (ENV)
            </NTooltip>

            <NTooltip v-if="wfMode === 'chatflow'">
              <template #trigger>
                <button
                  type="button"
                  class="w-[30px] h-[30px] rounded-[7px] flex items-center justify-center transition-colors duration-150"
                  :class="rightSidePanel === 'conv' ? 'bg-primary/12 text-primary' : 'text-muted hover:text-ink hover:bg-inset'"
                  @click="rightSidePanel = rightSidePanel === 'conv' ? 'none' : 'conv'"
                >
                  <LaIcon name="chat" :size="15" />
                </button>
              </template>
              会话变量 (Chat Vars)
            </NTooltip>

            <NTooltip v-if="wfMode === 'chatflow'">
              <template #trigger>
                <button
                  type="button"
                  class="w-[30px] h-[30px] rounded-[7px] flex items-center justify-center transition-colors duration-150"
                  :class="rightSidePanel === 'features' ? 'bg-primary/12 text-primary' : 'text-muted hover:text-ink hover:bg-inset'"
                  @click="rightSidePanel = rightSidePanel === 'features' ? 'none' : 'features'"
                >
                  <LaIcon name="sliders" :size="15" />
                </button>
              </template>
              功能设置（开场白与推荐问题）
            </NTooltip>
          </div>

          <!-- 检查清单 + 版本历史 -->
          <div class="flex items-center p-1 rounded-[10px] bg-elevated/95 border border-line shadow-sm backdrop-blur-md gap-1">
            <NPopover v-model:show="checklistOpen" trigger="click" placement="bottom-end">
              <template #trigger>
                <button
                  type="button"
                  class="relative w-[30px] h-[30px] rounded-[7px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
                  title="检查清单"
                >
                  <LaIcon name="listCheck" :size="15" />
                  <span
                    v-if="checklistIssues.length"
                    class="absolute -top-0.5 -right-0.5 min-w-[15px] h-[15px] px-1 rounded-full bg-[#F79009] text-white text-[9.5px] font-bold flex items-center justify-center"
                  >
                    {{ checklistIssues.length }}
                  </span>
                </button>
              </template>
              <div class="w-[290px] p-2">
                <div class="text-[13px] font-semibold text-ink mb-2">检查清单 ({{ checklistIssues.length }})</div>
                <div v-if="!checklistIssues.length" class="py-4 text-center text-[12px] text-muted">
                  所有节点配置正常，可以发布！
                </div>
                <div v-else class="space-y-1.5 max-h-[260px] overflow-y-auto">
                  <button
                    v-for="(item, idx) in checklistIssues"
                    :key="idx"
                    type="button"
                    class="w-full text-left p-2 rounded-[8px] bg-subtle hover:bg-inset"
                    @click="locateNode(item.nodeId)"
                  >
                    <div class="text-[12px] font-semibold text-ink">{{ item.title }}</div>
                    <div class="text-[11.5px] mt-0.5" style="color: var(--la-warning-text)">{{ item.message }}</div>
                  </button>
                </div>
              </div>
            </NPopover>

            <NTooltip>
              <template #trigger>
                <button
                  type="button"
                  class="w-[30px] h-[30px] rounded-[7px] flex items-center justify-center transition-colors duration-150"
                  :class="rightSidePanel === 'versions' ? 'bg-primary/12 text-primary' : 'text-muted hover:text-ink hover:bg-inset'"
                  @click="openVersions"
                >
                  <LaIcon name="history" :size="15" />
                </button>
              </template>
              版本历史
            </NTooltip>
          </div>

          <!-- 发布按钮 -->
          <NPopover v-model:show="publishPopover" trigger="click" placement="bottom-end">
            <template #trigger>
              <NButton type="primary" class="!h-[38px] !px-4 !rounded-[10px] shadow-sm">
                <span>发布</span>
                <LaIcon name="chevronDown" :size="14" class="ml-1" />
              </NButton>
            </template>
            <div class="w-[276px] p-2 space-y-2.5">
              <div>
                <div class="text-[11.5px] text-muted">当前版本状态</div>
                <div class="text-[13px] font-semibold text-ink mt-0.5">
                  {{ wfStatus === 'published' ? `已发布 · v${wfVersion}` : `草稿未发布 · v${wfVersion}` }}
                </div>
                <div v-if="wfPublishedAt" class="text-[11px] text-muted mt-0.5">
                  最近发布：{{ formatDate(wfPublishedAt) }}
                </div>
              </div>
              <NInput
                v-model:value="publishNote"
                size="small"
                placeholder="发布备注（可选）"
                maxlength="80"
              />
              <NButton type="primary" block :loading="publishing" @click="publish">
                发布更新
              </NButton>
              <div class="h-px bg-line" />
              <!-- Dify 风格推荐动作：打开 Web 应用 + 访问入口 -->
              <NTooltip :disabled="!webAppTooltip" placement="left">
                <template #trigger>
                  <button
                    type="button"
                    class="w-full flex items-start gap-2.5 px-2.5 py-2 rounded-[8px] text-left transition-colors"
                    :class="
                      canOpenWebApp
                        ? 'text-ink hover:bg-inset cursor-pointer'
                        : 'text-muted opacity-55 cursor-not-allowed'
                    "
                    :disabled="!canOpenWebApp"
                    @click="openWebApp"
                  >
                    <LaIcon name="globe" :size="15" class="mt-0.5 shrink-0 text-primary" />
                    <div class="min-w-0 flex-1">
                      <div class="flex items-center justify-between text-[12.5px] font-medium">
                        <span>打开 Web 应用</span>
                        <LaIcon name="arrowUpRight" :size="13" class="text-muted" />
                      </div>
                      <div class="text-[11px] text-muted mt-0.5">在新标签页直接体验已发布应用</div>
                    </div>
                  </button>
                </template>
                {{ webAppTooltip }}
              </NTooltip>
              <button
                type="button"
                class="w-full flex items-start gap-2.5 px-2.5 py-2 rounded-[8px] text-left text-ink hover:bg-inset transition-colors"
                @click="publishPopover = false; router.push(`/workflows/${workflowId}/access-point`)"
              >
                <LaIcon name="link" :size="15" class="mt-0.5 shrink-0 text-muted" />
                <div class="min-w-0 flex-1">
                  <div class="text-[12.5px] font-medium">访问入口</div>
                  <div class="text-[11px] text-muted mt-0.5">管理 Web 链接、嵌入代码与服务 API</div>
                </div>
              </button>
              <div class="h-px bg-line" />
              <button
                type="button"
                class="w-full flex items-center gap-2 px-2 py-1.5 rounded-[7px] text-[12.5px] text-ink-2 hover:bg-inset"
                @click="save(false); publishPopover = false"
              >
                <LaIcon name="check" :size="14" />
                <span>立即保存草稿</span>
              </button>
              <button
                type="button"
                class="w-full flex items-center gap-2 px-2 py-1.5 rounded-[7px] text-[12.5px] text-ink-2 hover:bg-inset"
                @click="exportDsl"
              >
                <LaIcon name="download" :size="14" />
                <span>导出 DSL 文件 (.json)</span>
              </button>
            </div>
          </NPopover>
        </div>
      </div>

      <!-- 2. 左侧悬浮竖向操作条（1:1 Dify Control） -->
      <div class="absolute left-3 top-1/2 -translate-y-1/2 z-20 flex flex-col items-center p-1 rounded-[12px] bg-elevated/95 border border-line shadow-lg backdrop-blur-md gap-1">
        <NPopover
          v-model:show="addBlockOpen"
          trigger="click"
          placement="right-start"
          :show-arrow="false"
          style="padding: 0"
        >
          <template #trigger>
            <button
              type="button"
              class="w-8 h-8 rounded-[8px] flex items-center justify-center text-ink hover:bg-primary/10 hover:text-primary"
              title="添加节点"
            >
              <LaIcon name="plus" :size="17" />
            </button>
          </template>
          <BlockSelectorPopover :definitions="definitions" :mode="wfMode" exclude-start @select="addNode" />
        </NPopover>

        <NTooltip placement="right">
          <template #trigger>
            <button
              type="button"
              class="w-8 h-8 rounded-[8px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
              @click="addNoteNode"
            >
              <LaIcon name="stickyNote" :size="16" />
            </button>
          </template>
          添加注释便签
        </NTooltip>

        <div class="w-4 h-px bg-line my-0.5" />

        <NTooltip placement="right">
          <template #trigger>
            <button
              type="button"
              class="w-8 h-8 rounded-[8px] flex items-center justify-center transition-colors duration-100"
              :class="controlMode === 'pointer' ? 'bg-primary/12 text-primary' : 'text-muted hover:text-ink hover:bg-inset'"
              @click="controlMode = 'pointer'"
            >
              <LaIcon name="cursor" :size="16" />
            </button>
          </template>
          指针模式 (V)
        </NTooltip>

        <NTooltip placement="right">
          <template #trigger>
            <button
              type="button"
              class="w-8 h-8 rounded-[8px] flex items-center justify-center transition-colors duration-100"
              :class="controlMode === 'hand' ? 'bg-primary/12 text-primary' : 'text-muted hover:text-ink hover:bg-inset'"
              @click="controlMode = 'hand'"
            >
              <LaIcon name="hand" :size="16" />
            </button>
          </template>
          抓手平移模式 (H)
        </NTooltip>

        <div class="w-4 h-px bg-line my-0.5" />

        <NTooltip placement="right">
          <template #trigger>
            <button
              type="button"
              class="w-8 h-8 rounded-[8px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
              @click="autoLayout"
            >
              <LaIcon name="layoutGrid" :size="16" />
            </button>
          </template>
          整理节点布局
        </NTooltip>
      </div>

      <!-- 3. 左下悬浮撤销 / 重做条 -->
      <div class="absolute bottom-3 left-3 z-20 flex items-center p-1 rounded-[10px] bg-elevated/95 border border-line shadow-md backdrop-blur-md gap-0.5">
        <button
          type="button"
          class="w-8 h-8 rounded-[7px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset disabled:opacity-40"
          :disabled="historyIndex <= 0"
          title="撤销 (Ctrl+Z)"
          @click="undo"
        >
          <LaIcon name="undo" :size="15" />
        </button>
        <button
          type="button"
          class="w-8 h-8 rounded-[7px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset disabled:opacity-40"
          :disabled="historyIndex >= history.length - 1"
          title="重做 (Ctrl+Shift+Z)"
          @click="redo"
        >
          <LaIcon name="redo" :size="15" />
        </button>
      </div>

      <!-- 4. 右下悬浮缩放条（1:1 Dify ZoomInOut） -->
      <div class="absolute bottom-3 right-3 z-20 flex items-center p-1 rounded-[10px] bg-elevated/95 border border-line shadow-md backdrop-blur-md">
        <button
          type="button"
          class="w-7 h-7 rounded-[6px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
          title="缩小"
          @click="flowInstance?.zoomOut({ duration: 150 })"
        >
          <LaIcon name="zoomOut" :size="15" />
        </button>
        <NDropdown :options="zoomOptions" trigger="click" placement="top" @select="onZoomSelect">
          <button
            type="button"
            class="px-2 h-7 rounded-[6px] text-[12px] font-medium text-ink-2 hover:bg-inset tabular-nums min-w-[48px]"
          >
            {{ zoomPercent }}%
          </button>
        </NDropdown>
        <button
          type="button"
          class="w-7 h-7 rounded-[6px] flex items-center justify-center text-muted hover:text-ink hover:bg-inset"
          title="放大"
          @click="flowInstance?.zoomIn({ duration: 150 })"
        >
          <LaIcon name="zoomIn" :size="15" />
        </button>
      </div>

      <!-- 5. 右侧悬浮面板区（节点配置 + 预览/运行/变量/版本历史） -->
      <div class="pointer-events-none absolute top-[62px] right-3 bottom-[54px] z-20 flex items-stretch gap-2.5">
        <!-- 节点配置面板 -->
        <div v-if="selectedNode" class="pointer-events-auto h-full">
          <NodeConfigPanel
            :node-id="selectedNode.id"
            :node-type="selectedNode.data?.__nodeType || selectedNode.type"
            :mode="wfMode"
            :data="selectedNode.data"
            :upstream-vars="upstreamVars"
            :models="models"
            :datasets="datasets"
            :definitions="definitions"
            :next-nodes="selectedNextNodes"
            :last-run="nodeLastRunMap[selectedNode.id]"
            :single-running="singleRunning"
            @update="(d) => updateNodeById(selectedNode.id, d)"
            @close="selectedId = null"
            @delete="removeNodeById(selectedNode.id)"
            @duplicate="duplicateNodeById(selectedNode.id)"
            @run-single="runSingleNodeById(selectedNode.id)"
            @append-next="(def) => appendNodeAfter(selectedNode.id, null, def)"
            @select-node="locateNode"
          />
        </div>

        <!-- Chatflow 预览面板 -->
        <div v-if="rightSidePanel === 'preview' && wfMode === 'chatflow'" class="pointer-events-auto h-full">
          <ChatflowPreviewPanel
            :workflow-id="workflowId"
            :start-params="startParams"
            :welcome-message="features.welcome_message"
            :opening-questions="features.opening_questions"
            :on-save-draft="() => save(true)"
            @close="rightSidePanel = 'none'"
            @node-status="onNodeStatus"
            @reset-status="resetRunStatus"
          />
        </div>

        <!-- Workflow 测试运行面板 -->
        <div v-if="rightSidePanel === 'preview' && wfMode === 'workflow'" class="pointer-events-auto h-full">
          <WorkflowRunPanel
            :workflow-id="workflowId"
            :start-params="startParams"
            :on-save-draft="() => save(true)"
            @close="rightSidePanel = 'none'"
            @node-status="onNodeStatus"
            @reset-status="resetRunStatus"
          />
        </div>

        <!-- 环境变量 / 会话变量面板 -->
        <div
          v-if="rightSidePanel === 'env' || rightSidePanel === 'conv'"
          class="pointer-events-auto w-[360px] h-full flex flex-col bg-elevated border border-line rounded-[16px] shadow-xl overflow-hidden"
        >
          <div class="px-4 h-[50px] flex items-center justify-between border-b border-line shrink-0">
            <span class="text-[14px] font-semibold text-ink">
              {{ rightSidePanel === 'env' ? '环境变量 (env.*)' : '会话变量 (conv.*)' }}
            </span>
            <button type="button" class="text-muted hover:text-ink" @click="rightSidePanel = 'none'">
              <LaIcon name="close" :size="15" />
            </button>
          </div>
          <div class="flex-1 overflow-y-auto p-4 space-y-2.5">
            <div class="text-[12px] text-muted">
              <span v-if="rightSidePanel === 'env'">
                环境变量用于保存 API Key、常量配置，可在任意节点中通过 <code class="font-mono" v-pre>{{env.名称}}</code> 引用。
              </span>
              <span v-else>
                会话变量在多轮对话中持久保存，可通过变量赋值节点更新，通过 <code class="font-mono" v-pre>{{conv.名称}}</code> 引用。
              </span>
            </div>
            <div
              v-for="(item, idx) in rightSidePanel === 'env' ? envVars : convVars"
              :key="idx"
              class="p-2.5 rounded-[10px] border border-line bg-subtle/40 space-y-1.5"
            >
              <div class="flex items-center gap-1.5">
                <NInput v-model:value="item.name" size="small" placeholder="变量名" @blur="save(true)" />
                <NSelect
                  v-model:value="item.type"
                  size="small"
                  class="!w-[92px]"
                  :options="['string', 'number', 'secret'].map((t) => ({ label: t, value: t }))"
                  @update:value="save(true)"
                />
                <button
                  type="button"
                  class="text-muted hover:text-[#F04438]"
                  @click="
                    rightSidePanel === 'env'
                      ? envVars.splice(idx, 1)
                      : convVars.splice(idx, 1);
                    save(true)
                  "
                >
                  <LaIcon name="trash" :size="13" />
                </button>
              </div>
              <NInput
                v-model:value="item.value"
                size="small"
                :type="item.type === 'secret' ? 'password' : 'text'"
                placeholder="默认值"
                @blur="save(true)"
              />
            </div>
            <NButton
              size="small"
              dashed
              block
              @click="
                (rightSidePanel === 'env' ? envVars : convVars).push({ name: '', type: 'string', value: '' })
              "
            >
              + 添加变量
            </NButton>
          </div>
        </div>

        <!-- Chatflow 功能配置面板 -->
        <div
          v-if="rightSidePanel === 'features'"
          class="pointer-events-auto w-[360px] h-full flex flex-col bg-elevated border border-line rounded-[16px] shadow-xl overflow-hidden"
        >
          <div class="px-4 h-[50px] flex items-center justify-between border-b border-line shrink-0">
            <span class="text-[14px] font-semibold text-ink">对话功能配置</span>
            <button type="button" class="text-muted hover:text-ink" @click="rightSidePanel = 'none'">
              <LaIcon name="close" :size="15" />
            </button>
          </div>
          <div class="flex-1 overflow-y-auto p-4 space-y-4">
            <div>
              <div class="text-[12.5px] font-semibold text-ink-2 mb-1.5">对话开场白</div>
              <NInput
                v-model:value="features.welcome_message"
                type="textarea"
                :rows="3"
                placeholder="你好！请问有什么我可以帮你的？"
                @blur="save(true)"
              />
            </div>
            <div class="space-y-2">
              <div class="flex items-center justify-between">
                <span class="text-[12.5px] font-semibold text-ink-2">开场推荐问题</span>
                <NButton
                  size="tiny"
                  quaternary
                  @click="features.opening_questions = [...(features.opening_questions || []), '']"
                >
                  + 添加
                </NButton>
              </div>
              <div v-for="(_, i) in features.opening_questions || []" :key="i" class="flex items-center gap-1.5">
                <NInput
                  v-model:value="features.opening_questions![i]"
                  size="small"
                  placeholder="输入推荐问题..."
                  @blur="save(true)"
                />
                <button
                  type="button"
                  class="text-muted hover:text-[#F04438]"
                  @click="features.opening_questions!.splice(i, 1); save(true)"
                >
                  <LaIcon name="trash" :size="13" />
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- 版本历史面板 -->
        <div
          v-if="rightSidePanel === 'versions'"
          class="pointer-events-auto w-[340px] h-full flex flex-col bg-elevated border border-line rounded-[16px] shadow-xl overflow-hidden"
        >
          <div class="px-4 h-[50px] flex items-center justify-between border-b border-line shrink-0">
            <span class="text-[14px] font-semibold text-ink">版本历史</span>
            <button type="button" class="text-muted hover:text-ink" @click="rightSidePanel = 'none'">
              <LaIcon name="close" :size="15" />
            </button>
          </div>
          <div class="flex-1 overflow-y-auto p-3 space-y-2">
            <div v-if="!versions.length" class="py-10 text-center text-[12px] text-muted">暂无历史快照</div>
            <div
              v-for="v in versions"
              :key="v.id"
              class="p-3 rounded-[10px] border border-line bg-subtle/40 flex items-center justify-between gap-2"
            >
              <div class="min-w-0">
                <div class="text-[13px] font-semibold text-ink">v{{ v.version }} · {{ v.note || '草稿保存' }}</div>
                <div class="text-[11px] text-muted mt-0.5">{{ v.node_count }} 个节点 · {{ formatDate(v.created_at) }}</div>
              </div>
              <NButton size="tiny" secondary @click="restoreVer(v.id)">恢复</NButton>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
