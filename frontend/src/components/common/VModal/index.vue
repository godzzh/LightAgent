<template>
  <NModal
    :show="show"
    v-bind="$attrs"
    :auto-focus="false"
    :mask-closable="!loading"
    @esc="onClose"
    @update:show="onUpdateShow"
  >
    <div
      class="v-modal"
      :style="{ width: typeof width === 'number' ? width + 'px' : width }"
      role="dialog"
      aria-modal="true"
      :aria-label="title || '弹窗'"
    >
      <div class="v-modal__title" v-drag>
        <div class="v-modal__title-tt">
          <span class="v-modal__title-name">{{ title }}</span>
          <span v-if="subtitle" class="v-modal__title-sub">{{ subtitle }}</span>
        </div>
        <button
          class="v-modal__close"
          type="button"
          title="关闭"
          aria-label="关闭弹窗"
          :disabled="loading"
          @click="onClose"
        >
          <svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="m5 5 10 10M15 5 5 15" /></svg>
        </button>
      </div>
      <div class="v-modal__content" v-loading="loading">
        <NScrollbar style="max-height: calc(100vh - 316px)">
          <div class="v-modal__body"><slot /></div>
        </NScrollbar>
        <div v-if="$slots.footer" class="v-modal__footer"><slot name="footer" /></div>
      </div>
    </div>
  </NModal>
</template>
<script setup lang="ts">
import { NModal, NScrollbar } from 'naive-ui'

const emits = defineEmits<{
  'update:show': [value: boolean]
  close: []
}>()
const props = withDefaults(defineProps<{
  show?: boolean
  title?: string
  /** 可选说明行，显示在主标题右侧 */
  subtitle?: string
  loading?: boolean
  /** 弹窗宽度，默认 520px；可传 number 或 CSS 宽度字符串 */
  width?: number | string
}>(), { show: false, title: '', subtitle: '', loading: false, width: 520 })

function onClose() {
  if (props.loading) return
  emits('close')
  emits('update:show', false)
}
function onUpdateShow(v: boolean) {
  if (!v) onClose()
}
</script>
<style scoped>
.v-modal {
  min-width: 360px;
  max-width: calc(100vw - 32px);
  overflow: hidden;
  background: var(--la-bg-elevated);
  border: 1px solid var(--la-border);
  border-radius: var(--la-r-panel, 10px) !important;
  box-shadow: var(--la-shadow-modal);
}
.v-modal__title {
  position: relative;
  display: flex;
  height: 54px;
  padding: 0 14px 0 18px;
  align-items: center;
  justify-content: flex-start;
  gap: 16px;
  background: var(--la-bg-elevated);
  border-bottom: 1px solid var(--la-border);
}
.v-modal__title-tt { display: flex; min-width: 0; align-items: baseline; gap: 10px; }
.v-modal__title-name { overflow: hidden; color: var(--la-text); font-size: 15px; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }
.v-modal__title-sub { overflow: hidden; color: var(--la-text-3); font-size: 12.5px; text-overflow: ellipsis; white-space: nowrap; }
.v-modal__close {
  display: grid; width: 32px; height: 32px; flex: 0 0 auto; padding: 0; margin-left: auto;
  color: var(--la-text-3); background: transparent; border: 0; border-radius: var(--la-r-block, 6px);
  cursor: pointer; place-items: center; transition: color 150ms ease, background-color 150ms ease;
}
.v-modal__close svg { width: 16px; height: 16px; stroke: currentColor; stroke-linecap: round; stroke-width: 1.7; }
.v-modal__close:hover { color: var(--la-primary); background: rgb(var(--la-primary-rgb) / 0.1); }
.v-modal__close:active { background: rgb(var(--la-primary-rgb) / 0.16); }
.v-modal__close:focus-visible { outline: 2px solid rgb(var(--la-primary-rgb) / 0.4); outline-offset: 1px; }
.v-modal__close:disabled { cursor: not-allowed; opacity: 0.45; }
.v-modal__content { background: var(--la-bg-elevated); }
.v-modal__body { padding: 20px 18px; }
.v-modal__footer {
  display: flex; padding: 12px 18px; justify-content: flex-end; gap: 12px;
  background: var(--la-bg-subtle); border-top: 1px solid var(--la-border);
}
</style>
