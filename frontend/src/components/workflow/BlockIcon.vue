<script setup lang="ts">
import { computed } from 'vue'
import LaIcon from '@/components/common/LaIcon.vue'

const props = withDefaults(
  defineProps<{
    type: string
    size?: 'xs' | 'sm' | 'md' | 'lg'
  }>(),
  { size: 'md' },
)

const META: Record<string, { icon: string; bg: string }> = {
  start: { icon: 'play', bg: '#2970FF' },
  llm: { icon: 'sparkles', bg: '#6172F3' },
  knowledge: { icon: 'book', bg: '#F79009' },
  answer: { icon: 'message', bg: '#F79009' },
  end: { icon: 'flag', bg: '#F79009' },
  question_classifier: { icon: 'route', bg: '#16B364' },
  condition: { icon: 'git-branch', bg: '#06AED4' },
  code: { icon: 'code', bg: '#2E90FA' },
  template: { icon: 'fileText', bg: '#2E90FA' },
  variable_aggregator: { icon: 'gitMerge', bg: '#2E90FA' },
  variable: { icon: 'variable', bg: '#2E90FA' },
  http: { icon: 'globe', bg: '#875BF7' },
}

const info = computed(() => META[props.type] || { icon: 'zap', bg: '#6172F3' })

const boxClass = computed(() => {
  switch (props.size) {
    case 'xs':
      return 'w-[18px] h-[18px] rounded-[5px]'
    case 'sm':
      return 'w-[20px] h-[20px] rounded-[6px]'
    case 'lg':
      return 'w-[28px] h-[28px] rounded-[8px]'
    default:
      return 'w-[24px] h-[24px] rounded-[7px]'
  }
})

const iconSize = computed(() => {
  switch (props.size) {
    case 'xs':
      return 11
    case 'sm':
      return 12
    case 'lg':
      return 15
    default:
      return 13
  }
})
</script>

<template>
  <span
    class="inline-flex items-center justify-center text-white shrink-0 shadow-[inset_0_0.5px_0_rgba(255,255,255,0.28),0_1px_2px_rgba(0,0,0,0.12)]"
    :class="boxClass"
    :style="{ background: info.bg }"
  >
    <LaIcon :name="info.icon" :size="iconSize" />
  </span>
</template>
