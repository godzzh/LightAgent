<script setup lang="ts">
import { computed } from 'vue'
import {
  NConfigProvider,
  NMessageProvider,
  NDialogProvider,
  NNotificationProvider,
  darkTheme,
  zhCN,
  dateZhCN,
  type GlobalThemeOverrides,
} from 'naive-ui'
import { RouterView } from 'vue-router'
import { useThemeStore } from '@/stores/theme'

const themeStore = useThemeStore()

const naiveTheme = computed(() => (themeStore.isDark ? darkTheme : null))

const themeOverrides = computed<GlobalThemeOverrides>(() => {
  const dark = themeStore.isDark

  const brand = dark ? '#4D7CFF' : '#184CFF'
  const brandSolid = dark ? '#295BFF' : '#184CFF'
  const brandHover = dark ? '#3D6BFF' : '#3B66FF'
  const brandPressed = dark ? '#1E4AE8' : '#1038D6'
  const text1 = dark ? '#F1F5F9' : '#111827'
  const text2 = dark ? '#CBD5E1' : '#475569'
  const text3 = dark ? '#94A3B8' : '#64748B'
  const border = dark ? '#242C3D' : '#E2E8F0'
  const bgBody = dark ? '#0F131C' : '#F7F8FA'
  const bgElevated = dark ? '#161B26' : '#FFFFFF'
  const bgSubtle = dark ? '#1C2331' : '#F1F4F9'
  const bgInput = dark ? '#121722' : '#FFFFFF'

  return {
    common: {
      primaryColor: brand,
      primaryColorHover: brandHover,
      primaryColorPressed: brandPressed,
      primaryColorSuppl: brand,

      infoColor: brand,
      successColor: dark ? '#4ADE80' : '#16A34A',
      warningColor: dark ? '#FBBF24' : '#D97706',
      errorColor: dark ? '#F87171' : '#DC2626',

      borderRadius: '6px',
      borderRadiusSmall: '6px',

      textColorBase: text1,
      textColor1: text1,
      textColor2: text2,
      textColor3: text3,
      borderColor: border,
      dividerColor: border,
      placeholderColor: dark ? '#64748B' : '#94A3B8',

      fontFamily:
        'Inter, -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif',
      fontFamilyMono: '"SarasaMonoSC", "SF Mono", "JetBrains Mono", Menlo, Consolas, monospace',
      fontSize: '14px',
      fontWeightStrong: '600',

      bodyColor: bgBody,
      cardColor: bgElevated,
      modalColor: bgElevated,
      popoverColor: dark ? '#1C2331' : '#FFFFFF',
      tableColor: bgElevated,
      inputColor: bgInput,
      hoverColor: dark ? 'rgba(77, 124, 255, 0.12)' : 'rgba(24, 76, 255, 0.06)',

      boxShadow1: dark
        ? '0 2px 12px rgba(0, 0, 0, 0.45)'
        : '0 2px 12px rgba(15, 23, 42, 0.06)',
      boxShadow2: dark
        ? '0 10px 28px rgba(0, 0, 0, 0.6)'
        : '0 8px 24px rgba(15, 23, 42, 0.10)',
      boxShadow3: dark
        ? '0 24px 64px rgba(0, 0, 0, 0.72)'
        : '0 24px 64px rgba(15, 23, 42, 0.20)',
    },

    Layout: {
      color: bgBody,
      siderColor: dark ? '#090C12' : '#EEF1F6',
    },

    Button: {
      borderRadiusTiny: '6px',
      borderRadiusSmall: '6px',
      borderRadiusMedium: '6px',
      borderRadiusLarge: '6px',
      fontWeight: '500',
      textColorPrimary: '#FFFFFF',
      textColorHoverPrimary: '#FFFFFF',
      textColorPressedPrimary: '#FFFFFF',
      textColorFocusPrimary: '#FFFFFF',
      colorPrimary: brandSolid,
      colorHoverPrimary: brandHover,
      colorPressedPrimary: brandPressed,
      colorFocusPrimary: brandHover,
      borderPrimary: '1px solid transparent',
      borderHoverPrimary: '1px solid transparent',
      borderPressedPrimary: '1px solid transparent',
      borderFocusPrimary: '1px solid transparent',
      color: dark ? '#1C2331' : '#FFFFFF',
      colorHover: dark ? '#242D3F' : '#F8FAFC',
      colorPressed: dark ? '#171E2B' : '#F1F5F9',
      border: `1px solid ${dark ? '#2B354A' : '#CBD5E1'}`,
      borderHover: `1px solid ${dark ? '#3B4863' : '#94A3B8'}`,
      borderPressed: `1px solid ${dark ? '#475569' : '#64748B'}`,
      textColor: text1,
      textColorHover: text1,
      textColorPressed: text1,
    },

    Input: {
      borderRadius: '6px',
      heightMedium: '36px',
      heightLarge: '42px',
      color: bgInput,
      colorFocus: bgInput,
      border: `1px solid ${border}`,
      borderHover: `1px solid ${dark ? '#4D7CFF' : '#6B8CFF'}`,
      borderFocus: `1px solid ${brand}`,
      boxShadowFocus: dark
        ? '0 0 0 3px rgba(77, 124, 255, 0.20)'
        : '0 0 0 3px rgba(24, 76, 255, 0.12)',
      placeholderColor: dark ? '#64748B' : '#94A3B8',
    },

    InternalSelection: {
      borderRadius: '6px',
      heightMedium: '36px',
      heightLarge: '42px',
      color: bgInput,
      colorActive: bgInput,
      border: `1px solid ${border}`,
      borderHover: `1px solid ${dark ? '#4D7CFF' : '#6B8CFF'}`,
      borderActive: `1px solid ${brand}`,
      borderFocus: `1px solid ${brand}`,
      boxShadowActive: dark
        ? '0 0 0 3px rgba(77, 124, 255, 0.20)'
        : '0 0 0 3px rgba(24, 76, 255, 0.12)',
      boxShadowFocus: dark
        ? '0 0 0 3px rgba(77, 124, 255, 0.20)'
        : '0 0 0 3px rgba(24, 76, 255, 0.12)',
    },

    Card: {
      borderRadius: '10px',
      color: bgElevated,
      borderColor: border,
      paddingMedium: '18px',
    },

    DataTable: {
      thColor: bgSubtle,
      thTextColor: text3,
      thFontWeight: '500',
      borderRadius: '6px',
      tdColor: bgElevated,
      tdColorHover: dark ? '#1B2232' : '#F5F8FF',
      borderColor: border,
      thPaddingMedium: '10px 14px',
      tdPaddingMedium: '12px 14px',
    },

    Modal: {
      borderRadius: '6px',
      color: bgElevated,
    },

    Drawer: {
      borderRadius: '10px 0 0 10px',
      color: bgElevated,
      headerBorderBottom: `1px solid ${border}`,
      footerBorderTop: `1px solid ${border}`,
    },

    Tag: {
      borderRadius: '999px',
      heightMedium: '22px',
      fontSizeMedium: '12px',
    },

    Tabs: {
      tabFontWeightActive: '600',
      tabFontWeight: '500',
      tabTextColorActiveLine: text1,
      barColor: brand,
      tabBorderColor: border,
    },

    Switch: {
      railColorActive: brandSolid,
      railColor: dark ? 'rgba(148, 163, 184, 0.24)' : 'rgba(100, 116, 139, 0.22)',
    },

    Popover: {
      borderRadius: '10px',
      padding: '6px',
    },

    Tooltip: {
      borderRadius: '8px',
      padding: '6px 10px',
      color: dark ? '#242D3F' : '#1E293B',
      textColor: '#F8FAFC',
      peers: {
        Popover: {
          borderRadius: '8px',
          padding: '6px 10px',
          color: dark ? '#242D3F' : '#1E293B',
          textColor: '#F8FAFC',
        },
      },
    },

    Dropdown: {
      borderRadius: '10px',
      optionHeightMedium: '34px',
      fontSizeMedium: '13.5px',
      color: bgElevated,
      optionColorHover: dark ? '#242D3F' : '#F1F5F9',
    },

    Pagination: {
      itemBorderRadius: '6px',
    },

    Message: {
      borderRadius: '8px',
      color: bgElevated,
      colorInfo: bgElevated,
      colorSuccess: bgElevated,
      colorWarning: bgElevated,
      colorError: bgElevated,
      textColor: text1,
      boxShadow: dark
        ? '0 10px 32px -8px rgba(0, 0, 0, 0.65)'
        : '0 8px 28px -8px rgba(15, 23, 42, 0.18)',
    },

    Notification: {
      borderRadius: '8px',
      color: bgElevated,
      boxShadow: dark
        ? '0 12px 36px -8px rgba(0, 0, 0, 0.68)'
        : '0 8px 28px -8px rgba(15, 23, 42, 0.18)',
    },
  }
})
</script>

<template>
  <NConfigProvider :locale="zhCN" :date-locale="dateZhCN" :theme="naiveTheme" :theme-overrides="themeOverrides">
    <NMessageProvider placement="top">
      <NDialogProvider>
        <NNotificationProvider>
          <RouterView />
        </NNotificationProvider>
      </NDialogProvider>
    </NMessageProvider>
  </NConfigProvider>
</template>
