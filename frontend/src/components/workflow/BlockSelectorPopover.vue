<script setup lang="ts">
import { computed, ref } from 'vue'
import { NInput } from 'naive-ui'
import BlockIcon from './BlockIcon.vue'
import LaIcon from '@/components/common/LaIcon.vue'
import type { NodeDefinition, WorkflowMode } from '@/types'

const props = defineProps<{
  definitions: NodeDefinition[]
  mode?: WorkflowMode
  excludeStart?: boolean
}>()

const emit = defineEmits<{
  (e: 'select', def: NodeDefinition): void
}>()

const search = ref('')
const hovered = ref<NodeDefinition | null>(null)

const GROUPS: { key: string; label: string }[] = [
  { key: 'core', label: '核心节点' },
  { key: 'logic', label: '逻辑控制' },
  { key: 'transform', label: '数据转换' },
  { key: 'utilities', label: '工具' },
]

const filteredGroups = computed(() => {
  const kw = search.value.trim().toLowerCase()
  const mode = props.mode || 'workflow'
  const allowed = props.definitions.filter((d) => {
    if (props.excludeStart && d.type === 'start') return false
    if (d.modes && !d.modes.includes(mode)) return false
    if (kw && !d.label.toLowerCase().includes(kw) && !d.description.toLowerCase().includes(kw) && !d.type.toLowerCase().includes(kw)) {
      return false
    }
    return true
  })

  return GROUPS.map((g) => ({
    ...g,
    items: allowed.filter((d) => (d.category || 'core') === g.key),
  })).filter((g) => g.items.length > 0)
})
</script>

<template>
  <div class="w-[272px] select-none" @click.stop>
    <div class="p-2 border-b border-line">
      <NInput v-model:value="search" size="small" placeholder="搜索节点..." clearable>
        <template #prefix><LaIcon name="search" :size="13" class="text-muted" /></template>
      </NInput>
    </div>

    <div class="max-h-[360px] overflow-y-auto p-1.5 space-y-2">
      <div v-if="!filteredGroups.length" class="py-6 text-center text-[12px] text-muted">
        没有匹配的节点
      </div>
      <div v-for="group in filteredGroups" :key="group.key">
        <div class="px-2.5 py-1 text-[11px] font-medium text-muted">{{ group.label }}</div>
        <button
          v-for="def in group.items"
          :key="def.type"
          type="button"
          class="w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded-[8px] text-left hover:bg-inset transition-colors duration-100"
          @mouseenter="hovered = def"
          @mouseleave="hovered = null"
          @click="emit('select', def)"
        >
          <BlockIcon :type="def.type" size="sm" />
          <div class="min-w-0 flex-1">
            <div class="text-[13px] font-medium text-ink truncate">{{ def.label }}</div>
          </div>
        </button>
      </div>
    </div>

    <!-- Dify 悬停说明卡 -->
    <div v-if="hovered" class="px-3 py-2.5 border-t border-line bg-subtle/80 rounded-b-[10px]">
      <div class="flex items-center gap-2 mb-1">
        <BlockIcon :type="hovered.type" size="xs" />
        <span class="text-[12.5px] font-semibold text-ink">{{ hovered.label }}</span>
      </div>
      <div class="text-[11.5px] text-muted leading-[1.45]">{{ hovered.description }}</div>
    </div>
  </div>
</template>
