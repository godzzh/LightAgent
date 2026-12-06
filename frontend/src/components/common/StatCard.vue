<script setup lang="ts">
import { computed } from 'vue'
import LaIcon from './LaIcon.vue'

type Tone = 'blue' | 'green' | 'purple' | 'orange' | 'teal' | 'indigo'

const props = withDefaults(
  defineProps<{
    label: string
    value: number | string
    icon?: string
    suffix?: string
    loading?: boolean
    tone?: Tone
  }>(),
  { icon: 'chart', suffix: '', loading: false, tone: 'blue' },
)

const toneStyles: Record<Tone, { bg: string; fg: string }> = {
  blue: { bg: 'var(--la-info-bg)', fg: 'var(--la-info-text)' },
  green: { bg: 'var(--la-success-bg)', fg: 'var(--la-success-text)' },
  purple: { bg: 'rgba(147, 51, 234, 0.13)', fg: '#A855F7' },
  orange: { bg: 'var(--la-warning-bg)', fg: 'var(--la-warning-text)' },
  teal: { bg: 'rgba(8, 145, 178, 0.13)', fg: '#06B6D4' },
  indigo: { bg: 'rgba(79, 70, 229, 0.13)', fg: '#818CF8' },
}

const styleObj = computed(() => toneStyles[props.tone])
</script>

<template>
  <div class="la-card p-4">
    <div class="flex items-center justify-between gap-2">
      <span class="text-[13px] font-medium text-muted truncate">{{ label }}</span>
      <span
        class="w-7 h-7 rounded-[6px] flex items-center justify-center shrink-0"
        :style="{ background: styleObj.bg, color: styleObj.fg }"
      >
        <LaIcon :name="icon" :size="15" />
      </span>
    </div>

    <div class="mt-3 flex items-baseline gap-1.5">
      <span class="text-[26px] font-semibold text-ink leading-[30px] tabular-nums tracking-tight">
        {{ loading ? '—' : value }}
      </span>
      <span v-if="suffix" class="text-[12.5px] text-muted">{{ suffix }}</span>
    </div>
  </div>
</template>
