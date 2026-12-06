import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { getToken } from '@/api/client'

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/auth/LoginView.vue'),
    meta: { public: true, title: '登录' },
  },
  {
    path: '/app/workflow/:token',
    name: 'webapp-workflow',
    component: () => import('@/views/webapp/WorkflowWebAppView.vue'),
    meta: { public: true, title: 'Web 应用' },
  },
  {
    path: '/app/chat/:token',
    name: 'webapp-chat',
    component: () => import('@/views/webapp/ChatflowWebAppView.vue'),
    meta: { public: true, title: 'Web 应用' },
  },
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'dashboard',
        component: () => import('@/views/dashboard/DashboardView.vue'),
        meta: { title: '工作空间', icon: 'dashboard' },
      },
      {
        path: 'applications',
        redirect: '/workflows',
      },
      {
        path: 'applications/:pathMatch(.*)*',
        redirect: '/workflows',
      },
      {
        path: 'knowledge',
        name: 'knowledge',
        component: () => import('@/views/knowledge/KnowledgeView.vue'),
        meta: { title: '知识库', icon: 'book' },
      },
      {
        path: 'knowledge/create',
        name: 'knowledge-create',
        component: () => import('@/views/knowledge/KnowledgeCreateView.vue'),
        meta: { title: '创建知识库', hideInMenu: true, fullscreen: true },
      },
      {
        path: 'knowledge/:id/upload',
        name: 'knowledge-upload',
        component: () => import('@/views/knowledge/KnowledgeCreateView.vue'),
        meta: { title: '添加文档', hideInMenu: true, fullscreen: true },
      },
      {
        path: 'knowledge/:id',
        name: 'knowledge-detail',
        component: () => import('@/views/knowledge/DatasetDetailView.vue'),
        meta: { title: '知识库详情', hideInMenu: true, fullscreen: true },
      },
      {
        path: 'tools',
        name: 'tools',
        component: () => import('@/views/tools/ToolsView.vue'),
        meta: { title: '工具管理', icon: 'tool' },
      },
      {
        path: 'models',
        name: 'models',
        component: () => import('@/views/models/ModelsView.vue'),
        meta: { title: '模型管理', icon: 'cpu' },
      },
      {
        path: 'workflows',
        name: 'workflows',
        component: () => import('@/views/workflow/WorkflowListView.vue'),
        meta: { title: '工作流', icon: 'flow' },
      },
      {
        path: 'workflows/:id',
        component: () => import('@/views/workflow/WorkflowDetailLayout.vue'),
        meta: { title: '工作流详情', hideInMenu: true, fullscreen: true },
        children: [
          {
            path: '',
            redirect: (to) => `/workflows/${to.params.id}/workflow`,
          },
          {
            path: 'workflow',
            name: 'workflow-orchestrate',
            component: () => import('@/views/workflow/WorkflowEditorView.vue'),
            meta: { title: '编排', hideInMenu: true, fullscreen: true },
          },
          {
            path: 'access-point',
            name: 'workflow-access-point',
            component: () => import('@/views/workflow/WorkflowAccessPointView.vue'),
            meta: { title: '访问入口', hideInMenu: true, fullscreen: true },
          },
          {
            path: 'logs',
            name: 'workflow-logs',
            component: () => import('@/views/workflow/WorkflowLogsView.vue'),
            meta: { title: '日志', hideInMenu: true, fullscreen: true },
          },
          {
            path: 'overview',
            name: 'workflow-overview',
            component: () => import('@/views/workflow/WorkflowMonitorView.vue'),
            meta: { title: '监测', hideInMenu: true, fullscreen: true },
          },
        ],
      },
      {
        path: 'logs',
        name: 'logs',
        component: () => import('@/views/logs/LogsView.vue'),
        meta: { title: '运行日志', icon: 'logs' },
      },
      {
        path: 'settings',
        name: 'settings',
        component: () => import('@/views/settings/SettingsView.vue'),
        meta: { title: '系统设置', icon: 'settings' },
      },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach((to) => {
  document.title = to.meta.title ? `${to.meta.title} · LightAgent` : 'LightAgent'
  if (to.meta.public) return true
  if (!getToken()) return { name: 'login', query: { redirect: to.fullPath } }
  return true
})

export default router
