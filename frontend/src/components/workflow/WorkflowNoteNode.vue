<script setup lang="ts">
import { computed, inject } from 'vue'
import LaIcon from '@/components/common/LaIcon.vue'

const props = defineProps<{
  id: string
  data: Record<string, any>
  selected?: boolean
}>()

const ctx = inject<{
  updateNodeById: (id: string, patch: Record<string, any>) => void
  removeNodeById: (id: string) => void
}>('la-workflow-ctx')

const THEMES: Record<string, { bg: string; border: string; header: string; dot: string }> = {
  yellow: { bg: '#FEFBE8', border: '#FDE272', header: '#FEF0C7', dot: '#EAAA08' },
  blue: { bg: '#EFF8FF', border: '#B2DDFF', header: '#D1E9FF', dot: '#2E90FA' },
  green: { bg: '#ECFDF3', border: '#A6F4C5', header: '#D1FADF', dot: '#12B76A' },
  purple: { bg: '#F4F3FF', border: '#D9D6FE', header: '#EBE9FE', dot: '#7A5AF8' },
}

const themeKey = computed(() => props.data.theme || 'yellow')
const palette = computed(() => THEMES[themeKey.value] || THEMES.yellow)

function setTheme(k: string) {
  ctx?.updateNodeById(props.id, { theme: k })
}

function onInput(e: Event) {
  const val = (e.target as HTMLTextAreaElement).value
  ctx?.updateNodeById(props.id, { text: val })
}
</script>

<template>
  <div
    class="w-[240px] rounded-[12px] border shadow-sm overflow-hidden transition-shadow duration-150"
    :class="selected ? 'ring-2 ring-primary/40 shadow-md' : ''"
    :style="{ background: palette.bg, borderColor: palette.border }"
  >
    <div
      class="h-7 px-2.5 flex items-center justify-between"
      :style="{ background: palette.header }"
    >
      <div class="flex items-center gap-1.5">
        <button
          v-for="(t, k) in THEMES"
          :key="k"
          type="button"
          class="w-3 h-3 rounded-full border border-black/15 nodrag"
          :class="themeKey === k ? 'scale-125 ring-1 ring-black/30' : 'opacity-70 hover:opacity-100'"
          :style="{ background: t.dot }"
          @click.stop="setTheme(k)"
        />
      </div>
      <button
        type="button"
        class="text-black/45 hover:text-black/80 nodrag"
        title="删除注释"
        @click.stop="ctx?.removeNodeById(id)"
      >
        <LaIcon name="close" :size="13" />
      </button>
    </div>
    <div class="p-2.5">
      <textarea
        :value="data.text || ''"
        rows="4"
        placeholder="在此输入画布注释说明..."
        class="nodrag w-full bg-transparent border-0 outline-none resize-y text-[12.5px] leading-[1.55] text-[#1D2939] placeholder:text-[#667085]"
        @input="onInput"
      />
    </div>
  </div>
</template>
