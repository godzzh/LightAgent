<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ status: string; type?: 'app' | 'doc' | 'run' | 'index' }>()

const TONES = {
  gray: { fg: 'var(--la-neutral-text)', bg: 'var(--la-neutral-bg)' },
  blue: { fg: 'var(--la-info-text)', bg: 'var(--la-info-bg)' },
  green: { fg: 'var(--la-success-text)', bg: 'var(--la-success-bg)' },
  orange: { fg: 'var(--la-warning-text)', bg: 'var(--la-warning-bg)' },
  red: { fg: 'var(--la-error-text)', bg: 'var(--la-error-bg)' },
}

const map: Record<string, { text: string; tone: keyof typeof TONES; dot?: boolean }> = {
  draft: { text: '未发布', tone: 'gray' },
  published: { text: '已发布', tone: 'green', dot: true },
  waiting: { text: '等待中', tone: 'gray' },
  parsing: { text: '解析中', tone: 'blue' },
  splitting: { text: '切片中', tone: 'blue' },
  indexing: { text: '索引中', tone: 'orange' },
  completed: { text: '已完成', tone: 'green', dot: true },
  ready: { text: '已就绪', tone: 'green', dot: true },
  empty: { text: '空', tone: 'gray' },
  failed: { text: '失败', tone: 'red' },
  running: { text: '运行中', tone: 'blue', dot: true },
  succeeded: { text: '成功', tone: 'green', dot: true },
  success: { text: '成功', tone: 'green', dot: true },
  canceled: { text: '已取消', tone: 'gray' },
}

const info = computed(() => map[props.status] || { text: props.status, tone: 'gray' as const })
const color = computed(() => TONES[info.value.tone])
</script>

<template>
  <span class="la-pill" :style="{ color: color.fg, background: color.bg }">
    <span
      v-if="info.dot"
      class="w-[5px] h-[5px] rounded-full"
      :style="{ background: color.fg }"
    ></span>
    {{ info.text }}
  </span>
</template>
