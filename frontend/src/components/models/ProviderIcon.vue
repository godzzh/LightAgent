<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    providerType?: string
    size?: number
  }>(),
  {
    providerType: 'openai_compatible',
    size: 32,
  },
)

interface BrandStyle {
  bg: string
  fg: string
  ring: string
  short: string
}

const BRAND_MAP: Record<string, BrandStyle> = {
  deepseek: {
    bg: 'rgba(77, 107, 254, 0.13)',
    fg: '#4D6BFE',
    ring: 'rgba(77, 107, 254, 0.24)',
    short: 'DS',
  },
  openai: {
    bg: 'rgba(16, 163, 127, 0.13)',
    fg: '#10A37F',
    ring: 'rgba(16, 163, 127, 0.24)',
    short: 'OA',
  },
  qwen: {
    bg: 'rgba(97, 92, 237, 0.13)',
    fg: '#615CED',
    ring: 'rgba(97, 92, 237, 0.24)',
    short: 'QW',
  },
  zhipu: {
    bg: 'rgba(56, 98, 255, 0.13)',
    fg: '#3862FF',
    ring: 'rgba(56, 98, 255, 0.24)',
    short: 'ZP',
  },
  moonshot: {
    bg: 'rgba(15, 118, 110, 0.14)',
    fg: '#0D9488',
    ring: 'rgba(13, 148, 136, 0.26)',
    short: 'KM',
  },
  siliconflow: {
    bg: 'rgba(124, 58, 237, 0.13)',
    fg: '#7C3AED',
    ring: 'rgba(124, 58, 237, 0.24)',
    short: 'SF',
  },
  ollama: {
    bg: 'rgba(217, 119, 6, 0.13)',
    fg: '#D97706',
    ring: 'rgba(217, 119, 6, 0.25)',
    short: 'OL',
  },
  openrouter: {
    bg: 'rgba(99, 102, 241, 0.13)',
    fg: '#6366F1',
    ring: 'rgba(99, 102, 241, 0.25)',
    short: 'OR',
  },
  openai_compatible: {
    bg: 'rgba(100, 116, 139, 0.13)',
    fg: '#64748B',
    ring: 'rgba(100, 116, 139, 0.25)',
    short: 'API',
  },
}

const brand = computed(() => BRAND_MAP[props.providerType] || BRAND_MAP.openai_compatible)
const radius = computed(() => (props.size >= 34 ? '10px' : props.size >= 26 ? '8px' : '6px'))
const svgPx = computed(() => Math.round(props.size * 0.58))
</script>

<template>
  <span
    class="inline-flex shrink-0 items-center justify-center select-none"
    :style="{
      width: `${size}px`,
      height: `${size}px`,
      borderRadius: radius,
      backgroundColor: brand.bg,
      color: brand.fg,
      border: `1px solid ${brand.ring}`,
    }"
    aria-hidden="true"
  >
    <!-- DeepSeek：鲸鱼灵动弧线 -->
    <svg v-if="providerType === 'deepseek'" :width="svgPx" :height="svgPx" viewBox="0 0 24 24" fill="none">
      <path
        d="M4.2 13.8C4.2 8.9 8.1 5 13 5c3.5 0 6.5 2 7.8 5-.9.3-2 .2-2.9-.3-.7-.4-1.5-.3-2 .3-.8.9-.4 2.3.7 2.8 1 .5 2.2.4 3-.3-.6 3.7-3.8 6.5-7.6 6.5-4.3 0-7.8-2.3-7.8-5.2Z"
        stroke="currentColor"
        stroke-width="1.8"
        stroke-linejoin="round"
      />
      <circle cx="10.2" cy="11.2" r="1.1" fill="currentColor" />
    </svg>

    <!-- OpenAI：六瓣对称星环 -->
    <svg v-else-if="providerType === 'openai'" :width="svgPx" :height="svgPx" viewBox="0 0 24 24" fill="none">
      <circle cx="12" cy="12" r="3" stroke="currentColor" stroke-width="1.7" />
      <path
        d="M12 3.5v5.5M19.36 7.75l-4.76 2.75M19.36 16.25l-4.76-2.75M12 20.5V15M4.64 16.25l4.76-2.75M4.64 7.75l4.76 2.75"
        stroke="currentColor"
        stroke-width="1.7"
        stroke-linecap="round"
      />
    </svg>

    <!-- 通义千问：星辰几何 -->
    <svg v-else-if="providerType === 'qwen'" :width="svgPx" :height="svgPx" viewBox="0 0 24 24" fill="none">
      <path
        d="M12 3.5 14.7 9.3 20.5 12l-5.8 2.7L12 20.5l-2.7-5.8L3.5 12l5.8-2.7L12 3.5Z"
        stroke="currentColor"
        stroke-width="1.8"
        stroke-linejoin="round"
      />
    </svg>

    <!-- 智谱 AI：棱镜 Z -->
    <svg v-else-if="providerType === 'zhipu'" :width="svgPx" :height="svgPx" viewBox="0 0 24 24" fill="none">
      <path
        d="M5.5 6.5h13l-13 11h13"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
      <circle cx="18.5" cy="6.5" r="1.3" fill="currentColor" />
    </svg>

    <!-- Moonshot：新月与星点 -->
    <svg v-else-if="providerType === 'moonshot'" :width="svgPx" :height="svgPx" viewBox="0 0 24 24" fill="none">
      <path
        d="M18.8 14.8A7.5 7.5 0 0 1 9.2 5.2a7.5 7.5 0 1 0 9.6 9.6Z"
        stroke="currentColor"
        stroke-width="1.8"
        stroke-linejoin="round"
      />
      <circle cx="16.5" cy="6.8" r="1.2" fill="currentColor" />
    </svg>

    <!-- 硅基流动：三层波流矩阵 -->
    <svg v-else-if="providerType === 'siliconflow'" :width="svgPx" :height="svgPx" viewBox="0 0 24 24" fill="none">
      <path
        d="M4.5 8.5 12 4.5l7.5 4L12 12.5l-7.5-4Z"
        stroke="currentColor"
        stroke-width="1.75"
        stroke-linejoin="round"
      />
      <path
        d="m4.5 12.5 7.5 4 7.5-4M4.5 16.2l7.5 4 7.5-4"
        stroke="currentColor"
        stroke-width="1.75"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
    </svg>

    <!-- Ollama：极简羊驼轮廓 / 本地核心 -->
    <svg v-else-if="providerType === 'ollama'" :width="svgPx" :height="svgPx" viewBox="0 0 24 24" fill="none">
      <path
        d="M7.5 19v-7.2c0-2.5 2-4.3 4.5-4.3s4.5 1.8 4.5 4.3V19M8.5 7.8 7.5 4.5M15.5 7.8l1-3.3"
        stroke="currentColor"
        stroke-width="1.8"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
      <circle cx="10.2" cy="12" r="1" fill="currentColor" />
      <circle cx="13.8" cy="12" r="1" fill="currentColor" />
    </svg>

    <!-- OpenRouter：多路分支路由 -->
    <svg v-else-if="providerType === 'openrouter'" :width="svgPx" :height="svgPx" viewBox="0 0 24 24" fill="none">
      <circle cx="6" cy="12" r="2.2" stroke="currentColor" stroke-width="1.8" />
      <circle cx="18" cy="6.5" r="2" stroke="currentColor" stroke-width="1.8" />
      <circle cx="18" cy="17.5" r="2" stroke="currentColor" stroke-width="1.8" />
      <path
        d="M8.2 11.4 16 7.3M8.2 12.6l7.8 4.1"
        stroke="currentColor"
        stroke-width="1.8"
        stroke-linecap="round"
      />
    </svg>

    <!-- OpenAI 兼容接口：通用插件接口符号 -->
    <svg v-else :width="svgPx" :height="svgPx" viewBox="0 0 24 24" fill="none">
      <path
        d="M8 7 4 12l4 5M16 7l4 5-4 5M13.5 5.5l-3 13"
        stroke="currentColor"
        stroke-width="1.85"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
    </svg>
  </span>
</template>
