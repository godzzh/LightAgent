<script setup lang="ts">
import { computed, onMounted, provide, ref, watch } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'
import { NSpin, NTooltip } from 'naive-ui'
import LaIcon from '@/components/common/LaIcon.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import { workflowApi } from '@/api/workflows'
import type { Workflow } from '@/types'
import { WORKFLOW_DETAIL_KEY } from './workflowContext'

const route = useRoute()
const router = useRouter()

const workflowId = computed(() => route.params.id as string)
const sidebarCollapsed = ref(localStorage.getItem('la-wf-sidebar-collapsed') === 'yes')
const workflow = ref<Workflow | null>(null)
const loading = ref(true)

const activeMenu = computed(() => {
  const name = route.name as string
  if (name === 'workflow-access-point') return 'access-point'
  if (name === 'workflow-logs') return 'logs'
  if (name === 'workflow-overview') return 'overview'
  return 'workflow'
})

const canOpenWebApp = computed(
  () =>
    workflow.value?.status === 'published' &&
    workflow.value?.site_enabled !== false &&
    Boolean(workflow.value?.webapp_path),
)

const webAppFullUrl = computed(() =>
  workflow.value?.webapp_path ? `${window.location.origin}${workflow.value.webapp_path}` : '',
)

const webAppDisabledReason = computed(() => {
  if (!workflow.value || workflow.value.status !== 'published') return '工作流尚未发布，发布后即可打开 Web 应用'
  if (workflow.value.site_enabled === false) return 'Web 应用入口已在「访问入口」中停用'
  return '暂不可用'
})

function toggleSidebar() {
  sidebarCollapsed.value = !sidebarCollapsed.value
  localStorage.setItem('la-wf-sidebar-collapsed', sidebarCollapsed.value ? 'yes' : 'no')
}

async function refreshWorkflow() {
  if (!workflowId.value) return
  try {
    workflow.value = await workflowApi.detail(workflowId.value)
  } finally {
    loading.value = false
  }
}

function updateLocalWorkflow(wf: Workflow) {
  workflow.value = wf
}

function openWebApp() {
  if (!canOpenWebApp.value || !webAppFullUrl.value) return
  window.open(webAppFullUrl.value, '_blank', 'noopener,noreferrer')
}

function goMenu(segment: string) {
  router.push(`/workflows/${workflowId.value}/${segment}`)
}

provide(WORKFLOW_DETAIL_KEY, {
  workflow,
  loading,
  refreshWorkflow,
  updateLocalWorkflow,
})

watch(workflowId, () => {
  loading.value = true
  refreshWorkflow()
})

onMounted(refreshWorkflow)
</script>

<template>
  <div class="h-full flex bg-elevated overflow-hidden">
    <!-- Dify 风格工作流二级侧栏（编排 / 访问入口 / 日志 / 监测） -->
    <aside
      class="shrink-0 h-full border-r border-line bg-subtle/45 flex flex-col transition-[width] duration-200 select-none overflow-hidden"
      :class="sidebarCollapsed ? 'w-[64px]' : 'w-[220px]'"
    >
      <!-- 顶部返回与折叠 -->
      <div
        class="border-b border-line flex items-center"
        :class="sidebarCollapsed ? 'flex-col justify-center gap-1.5 py-2.5 px-2' : 'justify-between gap-2 p-3'"
      >
        <button
          type="button"
          class="flex items-center min-w-0 text-left text-muted hover:text-primary transition-colors"
          :class="sidebarCollapsed ? 'justify-center' : 'gap-2'"
          title="返回工作流列表"
          aria-label="返回工作流列表"
          @click="router.push('/workflows')"
        >
          <span class="w-7 h-7 rounded-[7px] bg-elevated border border-line flex items-center justify-center shrink-0">
            <LaIcon name="chevronLeft" :size="15" />
          </span>
          <span v-if="!sidebarCollapsed" class="text-[12.5px] font-medium truncate">工作流</span>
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

      <!-- 工作流应用信息摘要 -->
      <div v-if="workflow" class="border-b border-line" :class="sidebarCollapsed ? 'py-2.5 px-2' : 'p-3'">
        <div class="flex items-center" :class="sidebarCollapsed ? 'justify-center' : 'gap-2.5'">
          <span
            class="w-9 h-9 rounded-[9px] shrink-0 flex items-center justify-center text-[18px] border border-black/5"
            :style="{
              background: workflow.icon_bg || (workflow.mode === 'chatflow' ? '#E0F2FE' : '#EEF2FF'),
            }"
            :title="sidebarCollapsed ? workflow.name : undefined"
          >
            {{ workflow.icon || (workflow.mode === 'chatflow' ? '💬' : '⚡') }}
          </span>
          <div v-if="!sidebarCollapsed" class="min-w-0 flex-1">
            <div class="text-[13.5px] font-semibold text-ink truncate" :title="workflow.name">
              {{ workflow.name }}
            </div>
            <div class="flex items-center gap-1.5 mt-0.5">
              <span class="text-[10.5px] text-muted">
                {{ workflow.mode === 'chatflow' ? '对话工作流' : '编排工作流' }}
              </span>
              <StatusTag :status="workflow.status" />
            </div>
          </div>
        </div>
        <div
          v-if="!sidebarCollapsed && workflow.description"
          class="text-[11.5px] text-muted line-clamp-2 mt-2 leading-[1.45]"
        >
          {{ workflow.description }}
        </div>
      </div>

      <!-- 导航菜单：编排、访问入口、日志、监测 -->
      <nav class="p-2 space-y-1 flex-1 overflow-y-auto" aria-label="工作流功能菜单">
        <button
          type="button"
          class="w-full flex items-center h-9 rounded-[8px] text-[13px] font-medium transition-colors duration-150"
          :class="[
            sidebarCollapsed ? 'justify-center px-0' : 'gap-2.5 px-2.5',
            activeMenu === 'workflow'
              ? 'bg-primary/10 text-primary font-semibold'
              : 'text-ink-2 hover:bg-inset hover:text-ink',
          ]"
          :title="sidebarCollapsed ? '编排' : undefined"
          @click="goMenu('workflow')"
        >
          <LaIcon name="terminal" :size="16" class="shrink-0" />
          <span v-if="!sidebarCollapsed" class="truncate">编排</span>
        </button>

        <button
          type="button"
          class="w-full flex items-center h-9 rounded-[8px] text-[13px] font-medium transition-colors duration-150"
          :class="[
            sidebarCollapsed ? 'justify-center px-0' : 'gap-2.5 px-2.5',
            activeMenu === 'access-point'
              ? 'bg-primary/10 text-primary font-semibold'
              : 'text-ink-2 hover:bg-inset hover:text-ink',
          ]"
          :title="sidebarCollapsed ? '访问入口' : undefined"
          @click="goMenu('access-point')"
        >
          <LaIcon name="link" :size="16" class="shrink-0" />
          <span v-if="!sidebarCollapsed" class="truncate">访问入口</span>
        </button>

        <div class="my-1.5 border-t border-line/70 mx-1" />

        <button
          type="button"
          class="w-full flex items-center h-9 rounded-[8px] text-[13px] font-medium transition-colors duration-150"
          :class="[
            sidebarCollapsed ? 'justify-center px-0' : 'gap-2.5 px-2.5',
            activeMenu === 'logs'
              ? 'bg-primary/10 text-primary font-semibold'
              : 'text-ink-2 hover:bg-inset hover:text-ink',
          ]"
          :title="sidebarCollapsed ? '日志' : undefined"
          @click="goMenu('logs')"
        >
          <LaIcon name="logs" :size="16" class="shrink-0" />
          <span v-if="!sidebarCollapsed" class="truncate">日志</span>
        </button>

        <button
          type="button"
          class="w-full flex items-center h-9 rounded-[8px] text-[13px] font-medium transition-colors duration-150"
          :class="[
            sidebarCollapsed ? 'justify-center px-0' : 'gap-2.5 px-2.5',
            activeMenu === 'overview'
              ? 'bg-primary/10 text-primary font-semibold'
              : 'text-ink-2 hover:bg-inset hover:text-ink',
          ]"
          :title="sidebarCollapsed ? '监测' : undefined"
          @click="goMenu('overview')"
        >
          <LaIcon name="gauge" :size="16" class="shrink-0" />
          <span v-if="!sidebarCollapsed" class="truncate">监测</span>
        </button>
      </nav>

      <!-- 底部：Web 应用快捷入口 -->
      <div v-if="workflow" class="p-2.5 border-t border-line">
        <NTooltip :disabled="canOpenWebApp" placement="right">
          <template #trigger>
            <button
              type="button"
              class="w-full flex items-center justify-center h-8 rounded-[8px] text-[12.5px] font-medium border transition-colors"
              :class="[
                sidebarCollapsed ? 'px-0' : 'gap-2 px-2.5',
                canOpenWebApp
                  ? 'border-line bg-elevated text-ink hover:border-primary/50 hover:text-primary cursor-pointer'
                  : 'border-line/60 bg-inset/60 text-muted opacity-65 cursor-not-allowed',
              ]"
              :title="sidebarCollapsed && canOpenWebApp ? '打开 Web 应用' : undefined"
              aria-label="打开 Web 应用"
              :disabled="!canOpenWebApp"
              @click="openWebApp"
            >
              <LaIcon name="shareBox" :size="14" class="shrink-0" />
              <span v-if="!sidebarCollapsed" class="truncate">打开 Web 应用</span>
            </button>
          </template>
          {{ webAppDisabledReason }}
        </NTooltip>
      </div>
    </aside>

    <!-- 右侧主内容区 -->
    <div class="flex-1 min-w-0 h-full flex flex-col overflow-hidden">
      <div v-if="loading && !workflow" class="flex-1 flex items-center justify-center">
        <NSpin size="large" />
      </div>
      <RouterView v-else />
    </div>
  </div>
</template>
