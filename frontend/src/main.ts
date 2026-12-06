import { computed, createApp } from 'vue'
import { setupGlobDirectives } from './directives'
import { createPinia } from 'pinia'
import { createDiscreteApi, darkTheme } from 'naive-ui'
import App from './App.vue'
import router from './router'
import { setNotifier } from './api/client'
import { useThemeStore } from './stores/theme'
import './styles/index.css'

import 'vfonts/Inter.css'

const app = createApp(App)
const pinia = createPinia()
app.use(pinia)
app.use(router)
setupGlobDirectives(app)

const themeStore = useThemeStore(pinia)

// 全局消息提示（脱离组件树，供 axios 拦截器使用，自动跟随明暗主题）
const { message } = createDiscreteApi(['message'], {
  configProviderProps: computed(() => ({
    theme: themeStore.isDark ? darkTheme : null,
    themeOverrides: {
      common: {
        primaryColor: themeStore.isDark ? '#4D7CFF' : '#184CFF',
      },
    },
  })),
})
setNotifier((msg: string) => message.error(msg))

app.mount('#app')
