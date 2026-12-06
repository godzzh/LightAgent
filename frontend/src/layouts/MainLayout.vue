<script setup lang="ts">
import { computed, h, onMounted, ref } from 'vue'
import { RouterView, RouterLink, useRoute, useRouter } from 'vue-router'
import { NDropdown, NSpin, useMessage } from 'naive-ui'
import LaIcon from '@/components/common/LaIcon.vue'
import { useUserStore } from '@/stores/user'
import { useThemeStore, type ThemeMode } from '@/stores/theme'

const route = useRoute()
const router = useRouter()
const message = useMessage()
const userStore = useUserStore()
const themeStore = useThemeStore()
const booting = ref(true)

const groups = [
  {
    label: '工作台',
    items: [
      { name: 'dashboard', label: '工作空间', icon: 'dashboard' },
      { name: 'workflows', label: '工作流', icon: 'flow' },
    ],
  },
  {
    label: '知识与能力',
    items: [
      { name: 'knowledge', label: '知识库', icon: 'book' },
      { name: 'tools', label: '工具管理', icon: 'tool' },
      { name: 'models', label: '模型管理', icon: 'cpu' },
    ],
  },
  {
    label: '观测与系统',
    items: [
      { name: 'logs', label: '运行日志', icon: 'logs' },
      { name: 'settings', label: '系统设置', icon: 'settings' },
    ],
  },
]

const themeOptions: { value: ThemeMode; label: string; icon: string }[] = [
  { value: 'light', label: '浅色', icon: 'sun' },
  { value: 'dark', label: '深色', icon: 'moon' },
  { value: 'system', label: '自动', icon: 'monitor' },
]

const groupOf = (name: string) => groups.find((g) => g.items.some((i) => i.name === name))?.label || ''

const activeMenu = computed(() => {
  const path = route.path
  if (path.startsWith('/knowledge')) return 'knowledge'
  if (path.startsWith('/workflows')) return 'workflows'
  return (route.name as string) || 'dashboard'
})

const parentBreadcrumb = computed(() => {
  const name = route.name as string
  if (name === 'knowledge-detail' || name === 'knowledge-create' || name === 'knowledge-upload') {
    return { label: '知识库', to: '/knowledge' }
  }
  if (name === 'workflow-editor' || name?.startsWith('workflow-')) {
    return { label: '工作流', to: '/workflows' }
  }
  return null
})

const title = computed(() => (route.meta.title as string) || 'LightAgent')
const pageGroup = computed(() => groupOf(activeMenu.value))
const isFullscreen = computed(() => Boolean(route.meta.fullscreen))
const displayName = computed(() => userStore.user?.username || '管理员')
const userInitial = computed(() => (displayName.value || 'U').slice(0, 1).toUpperCase())
const workspaceName = computed(() => userStore.workspace?.name || '默认工作空间')

const collapsed = ref(localStorage.getItem('la-sidebar-collapsed') === 'yes')
const mobileOpen = ref(false)
const userMenuOpen = ref(false)

function toggleSidebar() {
  collapsed.value = !collapsed.value
  localStorage.setItem('la-sidebar-collapsed', collapsed.value ? 'yes' : 'no')
}

const userOptions = computed(() => [
  {
    key: 'account-header',
    type: 'render',
    render: () =>
      h('div', { class: 'la-user-menu__head' }, [
        h('span', { class: 'la-user-menu__head-name' }, displayName.value),
        h('span', { class: 'la-user-menu__head-sub' }, workspaceName.value),
      ]),
  },
  { key: 'divider-1', type: 'divider' },
  { label: '账号与外观设置', key: 'settings', icon: () => h(LaIcon, { name: 'settings', size: 15 }) },
  {
    label: '退出登录',
    key: 'logout',
    icon: () => h(LaIcon, { name: 'logout', size: 15 }),
    props: { class: 'la-user-menu__danger' },
  },
])

function go(name: string) {
  router.push({ name })
  mobileOpen.value = false
}

function onUserSelect(key: string) {
  if (key === 'logout') {
    userStore.logout()
    message.success('已退出登录')
    router.replace('/login')
  } else if (key === 'settings') {
    router.push('/settings')
  }
}

onMounted(async () => {
  try {
    const u = await userStore.fetchMe()
    if (!u) router.replace('/login')
  } finally {
    booting.value = false
  }
})
</script>

<template>
  <div class="la-shell" :class="{ 'la-shell--collapsed': collapsed }">
    <a class="la-skip" href="#la-main-content">跳到主要内容</a>

    <!-- 左侧画布导航栏 -->
    <aside class="la-sidebar" :class="{ 'la-sidebar--mobile-open': mobileOpen }">
      <button class="la-brand" type="button" aria-label="返回工作空间" @click="go('dashboard')">
        <span class="la-brand-mark" aria-hidden="true">
          <LaIcon name="sparkles" :size="17" />
        </span>
        <span class="la-brand-name">LightAgent</span>
      </button>

      <nav class="la-nav" aria-label="主导航">
        <div v-for="g in groups" :key="g.label" class="la-nav-group">
          <div class="la-nav-group-label">{{ g.label }}</div>
          <button
            v-for="m in g.items"
            :key="m.name"
            type="button"
            class="la-nav-item"
            :class="{ 'la-nav-item--active': activeMenu === m.name }"
            :aria-current="activeMenu === m.name ? 'page' : undefined"
            :title="collapsed ? m.label : undefined"
            @click="go(m.name)"
          >
            <span class="la-nav-item-icon" aria-hidden="true">
              <LaIcon :name="m.icon" :size="18" />
            </span>
            <span class="la-nav-item-label">{{ m.label }}</span>
          </button>
        </div>
      </nav>

      <!-- 底部停靠区：主题切换 + 账户 -->
      <div class="la-sidebar-dock">
        <div class="la-theme-seg" role="radiogroup" aria-label="主题模式">
          <button
            v-for="opt in themeOptions"
            :key="opt.value"
            type="button"
            role="radio"
            class="la-theme-seg__btn"
            :class="{ 'la-theme-seg__btn--active': themeStore.mode === opt.value }"
            :aria-checked="themeStore.mode === opt.value"
            @click="themeStore.setMode(opt.value)"
          >
            <LaIcon :name="opt.icon" :size="13" />
            <span>{{ opt.label }}</span>
          </button>
        </div>

        <button
          type="button"
          class="la-sidebar-theme-mini"
          :title="themeStore.isDark ? '切换到浅色模式' : '切换到深色模式'"
          :aria-label="themeStore.isDark ? '切换到浅色模式' : '切换到深色模式'"
          @click="themeStore.toggle()"
        >
          <LaIcon :name="themeStore.isDark ? 'sun' : 'moon'" :size="16" />
        </button>

        <NDropdown
          :options="userOptions"
          trigger="click"
          placement="top-start"
          :show-arrow="false"
          class="la-user-menu"
          @select="onUserSelect"
          @update:show="(v: boolean) => (userMenuOpen = v)"
        >
          <button
            type="button"
            class="la-user-dock"
            :aria-label="`当前账户：${displayName}，打开账户菜单`"
            aria-haspopup="menu"
            :aria-expanded="userMenuOpen"
          >
            <span class="la-avatar" aria-hidden="true">{{ userInitial }}</span>
            <span class="la-user-dock-info">
              <span class="la-user-dock-name">{{ displayName }}</span>
              <span class="la-user-dock-ws">{{ workspaceName }}</span>
            </span>
            <LaIcon name="more" :size="15" class="la-user-dock-chevron text-muted shrink-0" />
          </button>
        </NDropdown>
      </div>
    </aside>

    <button
      v-if="mobileOpen"
      class="la-mask"
      type="button"
      aria-label="关闭菜单"
      @click="mobileOpen = false"
    />

    <!-- 右侧内嵌圆角工作台 -->
    <div class="la-stage">
      <header class="la-topbar">
        <div class="la-topbar-left">
          <button
            type="button"
            class="la-icon-btn la-topbar-menu-btn"
            aria-label="打开导航菜单"
            @click="mobileOpen = true"
          >
            <LaIcon name="menu" :size="18" />
          </button>
          <button
            type="button"
            class="la-icon-btn la-topbar-collapse-btn"
            :aria-label="collapsed ? '展开侧边栏' : '收起侧边栏'"
            :title="collapsed ? '展开侧边栏' : '收起侧边栏'"
            @click="toggleSidebar"
          >
            <LaIcon name="sidebar" :size="17" />
          </button>

          <nav class="la-breadcrumb" aria-label="当前位置">
            <template v-if="parentBreadcrumb">
              <RouterLink :to="parentBreadcrumb.to">{{ parentBreadcrumb.label }}</RouterLink>
              <span class="la-breadcrumb-sep" aria-hidden="true">/</span>
            </template>
            <template v-else-if="pageGroup">
              <span class="la-breadcrumb-group">{{ pageGroup }}</span>
              <span class="la-breadcrumb-sep la-breadcrumb-sep--group" aria-hidden="true">/</span>
            </template>
            <span class="la-breadcrumb-current" aria-current="page">{{ title }}</span>
          </nav>
        </div>

        <div class="la-topbar-right">
          <a href="/docs" target="_blank" rel="noopener" class="la-docs-link" title="打开 OpenAPI 接口文档">
            <span>API 文档</span>
            <LaIcon name="arrowUpRight" :size="14" />
          </a>

          <button
            type="button"
            class="la-icon-btn"
            :title="themeStore.isDark ? '切换到浅色模式' : '切换到深色模式'"
            :aria-label="themeStore.isDark ? '切换到浅色模式' : '切换到深色模式'"
            @click="themeStore.toggle()"
          >
            <LaIcon :name="themeStore.isDark ? 'sun' : 'moon'" :size="17" />
          </button>
        </div>
      </header>

      <main
        id="la-main-content"
        class="la-main"
        :class="{ 'la-main--flush': isFullscreen }"
        tabindex="-1"
      >
        <div v-if="booting" class="h-full flex items-center justify-center">
          <NSpin />
        </div>
        <RouterView v-else v-slot="{ Component, route: currentRoute }">
          <Transition name="la-admin-page" mode="out-in">
            <component :is="Component" :key="currentRoute.path" />
          </Transition>
        </RouterView>
      </main>
    </div>
  </div>
</template>
