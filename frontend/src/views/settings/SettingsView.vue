<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { NButton, NInput, NSpin, useMessage } from 'naive-ui'
import PageHeader from '@/components/common/PageHeader.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import { authApi } from '@/api/auth'
import { useUserStore } from '@/stores/user'
import { useThemeStore, type ThemeMode } from '@/stores/theme'

const userStore = useUserStore()
const themeStore = useThemeStore()
const message = useMessage()
const loading = ref(false)
const saving = ref(false)
const form = reactive({ username: '', password: '', confirm: '' })

const themeCards: { value: ThemeMode; title: string; desc: string; icon: string }[] = [
  {
    value: 'light',
    title: '浅色模式',
    desc: '明亮清透的画廊浅灰界面，适合日间高专注办公',
    icon: 'sun',
  },
  {
    value: 'dark',
    title: '深色模式',
    desc: '深墨黑低眩光表面，适合长时间调试与暗光环境',
    icon: 'moon',
  },
  {
    value: 'system',
    title: '跟随系统',
    desc: '自动检测操作系统外观偏好并实时同步切换',
    icon: 'monitor',
  },
]

async function load() {
  loading.value = true
  try {
    await userStore.fetchMe(true)
    form.username = userStore.user?.username || ''
  } finally {
    loading.value = false
  }
}

async function save() {
  if (form.password && form.password !== form.confirm) {
    message.warning('两次输入的密码不一致')
    return
  }
  if (form.password && form.password.length < 6) {
    message.warning('密码至少 6 位')
    return
  }
  saving.value = true
  try {
    await authApi.update({
      username: form.username !== userStore.user?.username ? form.username : undefined,
      password: form.password || undefined,
    })
    message.success('已保存')
    form.password = ''
    form.confirm = ''
    await load()
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="la-page">
    <PageHeader title="系统设置" subtitle="外观主题、账号安全、工作空间与平台信息" />

    <div v-if="loading" class="la-card p-10 flex justify-center"><NSpin /></div>

    <template v-else>
      <!-- 外观与主题 -->
      <div class="la-card p-5 mb-4">
        <div class="flex items-center justify-between mb-3.5">
          <div>
            <h2 class="text-[15px] font-semibold text-ink m-0">界面外观</h2>
            <p class="text-[13px] text-muted mt-0.5 m-0">选择后台工作台的配色主题，所有页面、图表与代码编辑器会即时同步</p>
          </div>
        </div>
        <div class="grid grid-cols-1 md:grid-cols-3 gap-3" role="radiogroup" aria-label="界面主题选择">
          <button
            v-for="item in themeCards"
            :key="item.value"
            type="button"
            role="radio"
            :aria-checked="themeStore.mode === item.value"
            class="text-left p-3.5 rounded-[10px] border transition-[border-color,background-color,box-shadow] duration-150"
            :class="
              themeStore.mode === item.value
                ? 'border-primary bg-primary/5 shadow-sm'
                : 'border-line bg-subtle hover:border-primary/40'
            "
            @click="themeStore.setMode(item.value)"
          >
            <!-- 迷你界面预览图 -->
            <div
              class="h-14 rounded-[7px] mb-3 p-2 flex gap-1.5 border overflow-hidden"
              :style="
                item.value === 'dark'
                  ? 'background:#090C12;border-color:#242C3D'
                  : item.value === 'light'
                    ? 'background:#EEF1F6;border-color:#E2E8F0'
                    : 'background:linear-gradient(135deg,#EEF1F6 50%,#090C12 50%);border-color:var(--la-border)'
              "
            >
              <div
                class="w-6 rounded-[4px]"
                :style="
                  item.value === 'dark'
                    ? 'background:#161B26'
                    : item.value === 'light'
                      ? 'background:#DCE3EE'
                      : 'background:rgba(100,116,139,0.28)'
                "
              />
              <div
                class="flex-1 rounded-[4px] p-1.5 flex flex-col gap-1"
                :style="
                  item.value === 'dark'
                    ? 'background:#161B26;border:1px solid #242C3D'
                    : item.value === 'light'
                      ? 'background:#FFFFFF;border:1px solid #E2E8F0'
                      : 'background:rgba(255,255,255,0.18);border:1px solid rgba(148,163,184,0.28)'
                "
              >
                <div class="w-10 h-1.5 rounded-full" style="background: var(--la-primary)" />
                <div
                  class="w-full h-1.5 rounded-full"
                  :style="item.value === 'dark' ? 'background:#242C3D' : 'background:#E2E8F0'"
                />
                <div
                  class="w-2/3 h-1.5 rounded-full"
                  :style="item.value === 'dark' ? 'background:#1E2534' : 'background:#EEF2F7'"
                />
              </div>
            </div>

            <div class="flex items-center justify-between gap-2">
              <span class="inline-flex items-center gap-1.5 text-[14px] font-semibold text-ink">
                <LaIcon :name="item.icon" :size="15" />
                {{ item.title }}
              </span>
              <LaIcon
                v-if="themeStore.mode === item.value"
                name="check"
                :size="15"
                class="text-primary shrink-0"
              />
            </div>
            <p class="text-[12.5px] text-muted mt-1 mb-0 leading-5">{{ item.desc }}</p>
          </button>
        </div>
      </div>

      <!-- 账号信息 -->
      <div class="la-card p-5 mb-4">
        <h2 class="text-[15px] font-semibold text-ink mb-3.5 mt-0">账号信息</h2>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-3.5">
          <div>
            <div class="text-[13px] text-muted mb-1">用户名</div>
            <NInput v-model:value="form.username" />
          </div>
          <div>
            <div class="text-[13px] text-muted mb-1">邮箱</div>
            <NInput :value="userStore.user?.email" disabled />
          </div>
          <div>
            <div class="text-[13px] text-muted mb-1">新密码（留空不修改）</div>
            <NInput v-model:value="form.password" type="password" show-password-on="click" />
          </div>
          <div>
            <div class="text-[13px] text-muted mb-1">确认新密码</div>
            <NInput v-model:value="form.confirm" type="password" show-password-on="click" />
          </div>
        </div>
        <div class="mt-4">
          <NButton type="primary" :loading="saving" @click="save">保存修改</NButton>
        </div>
      </div>

      <!-- 工作空间与平台信息 -->
      <div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div class="la-card p-5">
          <h2 class="text-[15px] font-semibold text-ink mb-3.5 mt-0">工作空间</h2>
          <div class="flex items-center gap-3">
            <span
              class="w-10 h-10 rounded-[8px] flex items-center justify-center shrink-0"
              style="background: var(--la-info-bg); color: var(--la-info-text)"
            >
              <LaIcon name="dashboard" :size="18" />
            </span>
            <div class="min-w-0">
              <div class="text-[14px] font-medium text-ink truncate">{{ userStore.workspace?.name }}</div>
              <div class="text-[12.5px] text-muted mt-0.5">
                {{ userStore.workspace?.description || '默认工作空间' }}
              </div>
            </div>
          </div>
        </div>

        <div class="la-card p-5 lg:col-span-2">
          <h2 class="text-[15px] font-semibold text-ink mb-3.5 mt-0">平台信息</h2>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-[13px]">
            <div class="border border-line bg-subtle rounded-[8px] p-3">
              <div class="text-[12px] text-muted">前端技术栈</div>
              <div class="text-ink mt-0.5">Vue 3 + TypeScript + Vite + Naive UI + Tailwind</div>
            </div>
            <div class="border border-line bg-subtle rounded-[8px] p-3">
              <div class="text-[12px] text-muted">后端技术栈</div>
              <div class="text-ink mt-0.5">FastAPI + SQLAlchemy 2.x + PostgreSQL / SQLite</div>
            </div>
            <div class="border border-line bg-subtle rounded-[8px] p-3">
              <div class="text-[12px] text-muted">接口文档</div>
              <a href="/docs" target="_blank" class="text-primary hover:underline mt-0.5 inline-flex items-center gap-1">
                Swagger / OpenAPI <LaIcon name="external" :size="12" />
              </a>
            </div>
            <div class="border border-line bg-subtle rounded-[8px] p-3">
              <div class="text-[12px] text-muted">健康检查</div>
              <a href="/health" target="_blank" class="text-primary hover:underline mt-0.5 inline-flex items-center gap-1">
                /health <LaIcon name="external" :size="12" />
              </a>
            </div>
          </div>
          <div class="text-[12.5px] text-muted mt-3 leading-5">
            安全提示：API Key 加密存储、HTTP 工具执行前做 SSRF 校验、Code 节点使用受限表达式求值，
            平台不会在日志中记录明文密钥。
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
