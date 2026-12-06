import axios, { type AxiosRequestConfig } from 'axios'
import type {
  ApiEnvelope,
  SSEEvent,
  WebAppConversation,
  WebAppMessage,
  WebAppMeta,
} from '@/types'

const BASE_URL = import.meta.env.VITE_API_BASE || '/api/v1'

/**
 * 独立公开 Web 应用 HTTP 客户端：
 * 不附带后台管理员 Token，也不会在 401/403/404 时强制重定向到 /login。
 */
const publicHttp = axios.create({
  baseURL: BASE_URL,
  timeout: 120000,
  headers: { 'Content-Type': 'application/json' },
})

publicHttp.interceptors.response.use(
  (response) => {
    const payload = response.data as ApiEnvelope<unknown>
    if (payload && typeof payload === 'object' && 'code' in payload) {
      if (payload.code === 0) return payload.data as any
      return Promise.reject(new Error(payload.message || '请求失败'))
    }
    return response.data
  },
  (error) => {
    const message =
      error?.response?.data?.message ||
      error?.response?.data?.detail ||
      (error.code === 'ECONNABORTED' ? '请求超时，请稍后重试' : '网络异常或服务不可用')
    return Promise.reject(new Error(typeof message === 'string' ? message : '请求失败'))
  },
)

function publicRequest<T>(config: AxiosRequestConfig): Promise<T> {
  return publicHttp.request<any, T>(config) as unknown as Promise<T>
}

export function getOrCreateWebAppUserId(siteToken: string): string {
  const key = `la_webapp_uid_${siteToken}`
  let uid = localStorage.getItem(key) || ''
  if (!uid) {
    uid = `u_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`
    localStorage.setItem(key, uid)
  }
  return uid
}

export function streamWebAppPost(
  url: string,
  body: Record<string, any>,
  onEvent: (event: string, data: Record<string, any>) => void,
  options: { onError?: (e: Error) => void; onClose?: () => void } = {},
): { abort: () => void } {
  const controller = new AbortController()
  const target = `${BASE_URL}${url}`
  let closed = false

  const notifyClose = () => {
    if (closed) return
    closed = true
    options.onClose?.()
  }

  const processBlock = (block: string) => {
    const lines = block.split(/\r?\n/)
    let eventName = 'message'
    const dataLines: string[] = []
    for (const line of lines) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim()
      } else if (line.startsWith('data:')) {
        const raw = line.slice(5)
        dataLines.push(raw.startsWith(' ') ? raw.slice(1) : raw)
      }
    }
    if (!dataLines.length) return
    try {
      onEvent(eventName, JSON.parse(dataLines.join('\n')))
    } catch {
      /* 忽略非法片段 */
    }
  }

  ;(async () => {
    try {
      const resp = await fetch(target, {
        method: 'POST',
        cache: 'no-store',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
        },
        body: JSON.stringify(body),
        signal: controller.signal,
      })
      if (!resp.ok) {
        let detail = `请求失败(${resp.status})`
        try {
          const err = await resp.json()
          detail = err?.message || err?.detail || detail
        } catch {
          /* ignore */
        }
        throw new Error(detail)
      }
      if (!resp.body) throw new Error('当前浏览器不支持流式响应')

      const reader = resp.body.getReader()
      const decoder = new TextDecoder('utf-8')
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) {
          buffer += decoder.decode()
          break
        }
        buffer += decoder.decode(value, { stream: true })
        const blocks = buffer.split(/\r?\n\r?\n/)
        buffer = blocks.pop() || ''
        for (const block of blocks) {
          if (block.trim()) processBlock(block)
        }
      }
      if (buffer.trim()) processBlock(buffer)
      notifyClose()
    } catch (e: any) {
      if (e?.name === 'AbortError') {
        notifyClose()
        return
      }
      options.onError?.(e instanceof Error ? e : new Error(String(e)))
    }
  })()

  return { abort: () => controller.abort() }
}

export const webappApi = {
  meta: (siteToken: string) =>
    publicRequest<WebAppMeta>({ url: `/webapp/${siteToken}/meta`, method: 'get' }),
  run: (
    siteToken: string,
    payload: {
      inputs: Record<string, any>
      query?: string
      history?: { role: string; content: string }[]
      conversation_id?: string
      conversation_variables?: Record<string, any>
      end_user_id?: string
    },
  ) =>
    publicRequest<any>({
      url: `/webapp/${siteToken}/run`,
      method: 'post',
      data: { ...payload, stream: false },
    }),
  runStream: (
    siteToken: string,
    payload: {
      inputs: Record<string, any>
      query?: string
      history?: { role: string; content: string }[]
      conversation_id?: string
      conversation_variables?: Record<string, any>
      end_user_id?: string
    },
    handlers: { onEvent: (ev: SSEEvent) => void; onError?: (e: Error) => void; onClose?: () => void },
  ) =>
    streamWebAppPost(
      `/webapp/${siteToken}/run`,
      { ...payload, stream: true },
      (event, data) => handlers.onEvent({ event, data }),
      handlers,
    ),
  conversations: (siteToken: string, endUserId: string) =>
    publicRequest<WebAppConversation[]>({
      url: `/webapp/${siteToken}/conversations`,
      method: 'get',
      params: { end_user_id: endUserId },
    }),
  messages: (siteToken: string, conversationId: string, endUserId: string) =>
    publicRequest<{ conversation: WebAppConversation; messages: WebAppMessage[] }>({
      url: `/webapp/${siteToken}/conversations/${conversationId}/messages`,
      method: 'get',
      params: { end_user_id: endUserId },
    }),
  renameConversation: (siteToken: string, conversationId: string, title: string, endUserId: string) =>
    publicRequest<{ id: string; title: string }>({
      url: `/webapp/${siteToken}/conversations/${conversationId}`,
      method: 'patch',
      params: { end_user_id: endUserId },
      data: { title },
    }),
  deleteConversation: (siteToken: string, conversationId: string, endUserId: string) =>
    publicRequest<{ ok: boolean }>({
      url: `/webapp/${siteToken}/conversations/${conversationId}`,
      method: 'delete',
      params: { end_user_id: endUserId },
    }),
}
