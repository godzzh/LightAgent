import { computed, ref, watch } from 'vue'
import { defineStore } from 'pinia'

export type ThemeMode = 'light' | 'dark' | 'system'

const STORAGE_KEY = 'la-theme-mode'

function readSavedMode(): ThemeMode {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw === 'light' || raw === 'dark' || raw === 'system') return raw
  } catch {
    /* ignore storage errors */
  }
  return 'light'
}

function applyDomTheme(isDark: boolean) {
  if (typeof document === 'undefined') return
  const el = document.documentElement
  el.classList.toggle('dark', isDark)
  el.dataset.theme = isDark ? 'dark' : 'light'
  el.style.colorScheme = isDark ? 'dark' : 'light'
}

export const useThemeStore = defineStore('theme', () => {
  const mode = ref<ThemeMode>(readSavedMode())
  const mediaQuery =
    typeof window !== 'undefined' && window.matchMedia
      ? window.matchMedia('(prefers-color-scheme: dark)')
      : null
  const systemDark = ref<boolean>(Boolean(mediaQuery?.matches))

  if (mediaQuery) {
    const onChange = (e: MediaQueryListEvent) => {
      systemDark.value = e.matches
    }
    if (mediaQuery.addEventListener) {
      mediaQuery.addEventListener('change', onChange)
    } else if (mediaQuery.addListener) {
      mediaQuery.addListener(onChange)
    }
  }

  const isDark = computed(
    () => mode.value === 'dark' || (mode.value === 'system' && systemDark.value),
  )

  watch(
    isDark,
    (dark) => {
      applyDomTheme(dark)
    },
    { immediate: true },
  )

  function setMode(next: ThemeMode) {
    mode.value = next
    try {
      localStorage.setItem(STORAGE_KEY, next)
    } catch {
      /* ignore */
    }
  }

  function toggle() {
    setMode(isDark.value ? 'light' : 'dark')
  }

  return {
    mode,
    systemDark,
    isDark,
    setMode,
    toggle,
  }
})
