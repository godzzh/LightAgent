<template>
  <div
    ref="el"
    class="vecharts w-full min-w-0"
    :style="{ height: props.height || '100%' }"
    role="img"
    :aria-label="label || '数据图表'"
    @mouseleave="dismissTooltip"
    @pointercancel="dismissTooltip"
    @click="dismissTooltip"
  ></div>
</template>
<script setup lang="ts">
import { shallowRef, ref, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import * as echarts from 'echarts/core'
import { BarChart, LineChart, PieChart, ScatterChart } from 'echarts/charts'
import {
  GridComponent, TooltipComponent, LegendComponent, LegendScrollComponent,
  TitleComponent, DatasetComponent, TransformComponent, MarkLineComponent,
  GraphicComponent, DataZoomComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { EChartsCoreOption, EChartsType } from 'echarts/core'
import { useElementSize } from '@vueuse/core'
import { useThemeStore } from '@/stores/theme'

echarts.use([
  BarChart, LineChart, PieChart, ScatterChart,
  GridComponent, TooltipComponent, LegendComponent, LegendScrollComponent,
  TitleComponent, DatasetComponent, TransformComponent, MarkLineComponent,
  GraphicComponent, DataZoomComponent, CanvasRenderer,
])

const props = withDefaults(defineProps<{
  options?: Record<string, any>
  autoPlay?: boolean
  dismissTooltipOnLeave?: boolean
  /** 无障碍标签 */
  label?: string
  /** 容器高度，默认 100%（父级需有确定高度） */
  height?: string
}>(), { options: () => ({}), autoPlay: false, dismissTooltipOnLeave: false, label: '', height: '100%' })

const emit = defineEmits<{
  (e: 'itemClick', params: unknown): void
  (e: 'legendSelectChanged', params: unknown): void
  (e: 'chartMouseover', params: unknown): void
  (e: 'rendered'): void
}>()

const themeStore = useThemeStore()
const el = ref<HTMLDivElement | null>(null)
const myChart = shallowRef<EChartsType | null>(null)
// 注意：解构必须重命名为 boxWidth/boxHeight，避免与 props.height 同名遮蔽，
// 否则 :style 里的 height 会错误地引用到 ResizeObserver 测量值。
const { width: boxWidth, height: boxHeight } = useElementSize(el)

const dismissTooltip = () => {
  if (!props.dismissTooltipOnLeave) return
  myChart.value?.dispatchAction({ type: 'hideTip' })
}

let playTimer: ReturnType<typeof setInterval> | null = null
let currentIndex = 0
let optionsApplied = false

const measureBox = () => {
  const target = el.value
  if (!target) return null
  const boxWidth = target.clientWidth
  const boxHeight = target.clientHeight
  if (boxWidth <= 0 || boxHeight <= 0) return null
  return { width: boxWidth, height: boxHeight }
}

const setOptions = () => {
  const options = props.options || {}
  const dark = themeStore.isDark
  const mergedLegend = options.legend
    ? {
        textStyle: { color: dark ? '#CBD5E1' : '#475569', fontSize: 12 },
        ...options.legend,
      }
    : undefined
  myChart.value?.setOption({
    color: dark
      ? ['#4D7CFF', '#4ADE80', '#FBBF24', '#C084FC', '#38BDF8', '#818CF8', '#F87171', '#94A3B8']
      : ['#184CFF', '#16A34A', '#D97706', '#9333EA', '#0891B2', '#4F46E5', '#DC2626', '#64748B'],
    textStyle: {
      fontFamily: 'Inter, -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif',
      color: dark ? '#CBD5E1' : '#475569',
    },
    ...options,
    ...(mergedLegend ? { legend: mergedLegend } : {}),
    tooltip: {
      className: 'vecharts-tooltip',
      backgroundColor: dark ? '#1C2331' : '#FFFFFF',
      borderColor: dark ? '#2A3448' : '#E2E8F0',
      borderWidth: 1,
      textStyle: { color: dark ? '#F1F5F9' : '#111827', fontSize: 12.5 },
      extraCssText: dark
        ? 'border-radius:8px;box-shadow:0 12px 32px -8px rgba(0,0,0,0.65);'
        : 'border-radius:8px;box-shadow:0 8px 24px -8px rgba(15,23,42,0.16);',
      ...(options.tooltip || {}),
    },
    grid: { top: '20px', left: '10px', containLabel: true, bottom: '10px', right: '10px', ...(options.grid || {}) },
  } as EChartsCoreOption)
  emit('rendered')
}

const stopPlay = () => { if (playTimer) { clearInterval(playTimer); playTimer = null } }

const autoPlaySelect = () => {
  const chart = myChart.value
  const series = props.options?.series
  if (!chart || !Array.isArray(series)) return
  const dataLen = (series[0]?.data as unknown[] | undefined)?.length ?? 0
  if (!dataLen) return
  chart.dispatchAction({ type: 'downplay', seriesIndex: 0, dataIndex: currentIndex })
  currentIndex = (currentIndex + 1) % dataLen
  chart.dispatchAction({ type: 'highlight', seriesIndex: 0, dataIndex: currentIndex })
  chart.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: currentIndex })
}

/** 容器量出尺寸后才喂首份配置，避免入场动画在 0x0 画布上播放 */
const applyOptions = () => {
  if (!myChart.value || optionsApplied || !measureBox()) return
  optionsApplied = true
  setOptions()
}

/** 仅当尺寸真的变了才 resize：resize() 会掐断正在播放的入场动画 */
const syncSize = () => {
  const chart = myChart.value
  const box = measureBox()
  if (!chart || !box) return
  if (Math.abs(chart.getWidth() - box.width) >= 1 || Math.abs(chart.getHeight() - box.height) >= 1) chart.resize()
  applyOptions()
}

watch(
  [() => props.options, () => themeStore.isDark],
  () => {
    myChart.value?.clear()
    currentIndex = 0
    optionsApplied = false
    nextTick(() => applyOptions())
  },
  { deep: true },
)
watch([boxWidth, boxHeight], syncSize)

onMounted(() => {
  if (!el.value) return
  const chart = echarts.init(el.value)
  myChart.value = chart
  chart.on('click', (params) => emit('itemClick', params))
  chart.on('legendselectchanged', (params) => emit('legendSelectChanged', params))
  chart.on('mouseover', (params) => emit('chartMouseover', params))
  chart.getZr().on('globalout', dismissTooltip)
  window.addEventListener('blur', dismissTooltip)
  nextTick(() => applyOptions())

  if (!props.autoPlay) return
  chart.on('mouseover', () => {
    chart.dispatchAction({ type: 'downplay', seriesIndex: 0, dataIndex: currentIndex })
    stopPlay()
  })
  chart.on('mouseout', () => { stopPlay(); playTimer = setInterval(autoPlaySelect, 4000) })
  playTimer = setInterval(autoPlaySelect, 4000)
})

onBeforeUnmount(() => {
  window.removeEventListener('blur', dismissTooltip)
  stopPlay()
  myChart.value?.dispose()
  myChart.value = null
})

defineExpose({ chart: myChart })
</script>
<style>
.vecharts-tooltip:empty:not([style]) { display: none; }
</style>
