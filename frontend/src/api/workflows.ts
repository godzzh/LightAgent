import { api, streamPost } from './client'
import type { NodeDefinition, Paged, SSEEvent, Workflow } from '@/types'

export const workflowApi = {
  list: (params: Record<string, any> = {}) => api.get<Paged<Workflow>>('/workflows', params),
  detail: (id: string) => api.get<Workflow>(`/workflows/${id}`),
  create: (data: Record<string, any>) => api.post<Workflow>('/workflows', data),
  update: (id: string, data: Record<string, any>) => api.patch<Workflow>(`/workflows/${id}`, data),
  remove: (id: string) => api.del(`/workflows/${id}`),
  duplicate: (id: string) => api.post<Workflow>(`/workflows/${id}/duplicate`),
  publish: (id: string, note = '发布更新') => api.post<Workflow>(`/workflows/${id}/publish?note=${encodeURIComponent(note)}`),
  versions: (id: string) => api.get<any[]>(`/workflows/${id}/versions`),
  restoreVersion: (id: string, versionId: string) =>
    api.post<Workflow>(`/workflows/${id}/versions/${versionId}/restore`),
  validate: (id: string) => api.post<{ ok: boolean; errors: string[] }>(`/workflows/${id}/validate`),
  nodeDefinitions: () => api.get<NodeDefinition[]>('/workflows/node-definitions'),
  runSingleNode: (id: string, nodeId: string, inputs: Record<string, any> = {}, variables: Record<string, any> = {}) =>
    api.post<any>(`/workflows/${id}/nodes/${nodeId}/run`, { inputs, variables }),
  runs: (id: string, params: Record<string, any> = {}) =>
    api.get<Paged<any>>(`/workflows/${id}/runs`, params),
  runDetail: (runId: string) => api.get<any>(`/workflows/runs/${runId}`),
  run: (id: string, inputs: Record<string, any>, extra: Record<string, any> = {}) =>
    api.post<any>(`/workflows/${id}/run`, { inputs, ...extra, stream: false }),
  runStream: (
    id: string,
    inputs: Record<string, any>,
    handlers: { onEvent: (ev: SSEEvent) => void; onError?: (e: Error) => void; onClose?: () => void },
    extra: {
      query?: string
      history?: { role: string; content: string }[]
      conversation_id?: string
      conversation_variables?: Record<string, any>
    } = {},
  ) =>
    streamPost(
      `/workflows/${id}/run`,
      { inputs, ...extra, stream: true },
      (event, data) => handlers.onEvent({ event, data }),
      handlers,
    ),
}
