<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import { BaseEdge, EdgeLabelRenderer, getBezierPath, Position } from '@vue-flow/core'
import { NPopover } from 'naive-ui'
import BlockSelectorPopover from './BlockSelectorPopover.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import type { NodeDefinition, WorkflowMode } from '@/types'

const props = defineProps<{
  id: string
  source: string
  target: string
  sourceHandleId?: string | null
  targetHandleId?: string | null
  sourceX: number
  sourceY: number
  targetX: number
  targetY: number
  sourcePosition?: Position
  targetPosition?: Position
  selected?: boolean
  data?: Record<string, any>
}>()

const ctx = inject<{
  definitions: { value: NodeDefinition[] }
  mode: { value: WorkflowMode }
  insertNodeOnEdge: (edgeId: string, def: NodeDefinition) => void
  removeEdge: (edgeId: string) => void
}>('la-workflow-ctx')

const hovering = ref(false)
const menuOpen = ref(false)

const pathData = computed(() =>
  getBezierPath({
    sourceX: props.sourceX,
    sourceY: props.sourceY,
    sourcePosition: props.sourcePosition || Position.Right,
    targetX: props.targetX,
    targetY: props.targetY,
    targetPosition: props.targetPosition || Position.Left,
    curvature: 0.2,
  }),
)

const edgePath = computed(() => pathData.value[0])
const labelX = computed(() => pathData.value[1])
const labelY = computed(() => pathData.value[2])

const strokeColor = computed(() => {
  const s = props.data?._status
  if (s === 'succeeded') return '#16B364'
  if (s === 'failed') return '#F04438'
  if (s === 'running' || props.selected || hovering.value || menuOpen.value) return '#2970FF'
  return 'var(--la-flow-edge)'
})

function onSelect(def: NodeDefinition) {
  menuOpen.value = false
  ctx?.insertNodeOnEdge(props.id, def)
}
</script>

<template>
  <g @mouseenter="hovering = true" @mouseleave="hovering = false">
    <!-- 宽透明热区，方便悬停触发 + 插入节点 -->
    <path :d="edgePath" fill="none" stroke="transparent" stroke-width="18" class="cursor-pointer" />
    <BaseEdge
      :id="id"
      :path="edgePath"
      :style="{
        stroke: strokeColor,
        strokeWidth: selected || hovering || menuOpen ? 2.4 : 2,
        transition: 'stroke 150ms ease, stroke-width 150ms ease',
      }"
    />
  </g>

  <EdgeLabelRenderer>
    <div
      class="nodrag nopan"
      :style="{
        position: 'absolute',
        transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
        pointerEvents: hovering || menuOpen || selected ? 'all' : 'none',
        opacity: hovering || menuOpen || selected ? 1 : 0,
        transition: 'opacity 140ms ease',
        zIndex: 20,
      }"
      @mouseenter="hovering = true"
      @mouseleave="hovering = false"
    >
      <div class="flex items-center gap-1">
        <NPopover
          v-model:show="menuOpen"
          trigger="click"
          placement="bottom"
          :show-arrow="false"
          style="padding: 0"
        >
          <template #trigger>
            <button
              type="button"
              class="w-[20px] h-[20px] rounded-full bg-[#2970FF] text-white flex items-center justify-center shadow-md hover:scale-110 transition-transform duration-150"
              title="在此连线中间插入节点"
            >
              <LaIcon name="plus" :size="12" />
            </button>
          </template>
          <BlockSelectorPopover
            v-if="ctx"
            :definitions="ctx.definitions.value"
            :mode="ctx.mode.value"
            exclude-start
            @select="onSelect"
          />
        </NPopover>
        <button
          v-if="selected"
          type="button"
          class="w-[20px] h-[20px] rounded-full bg-elevated border border-line text-muted hover:text-[#F04438] flex items-center justify-center shadow-sm"
          title="删除连线"
          @click.stop="ctx?.removeEdge(id)"
        >
          <LaIcon name="close" :size="11" />
        </button>
      </div>
    </div>
  </EdgeLabelRenderer>
</template>
