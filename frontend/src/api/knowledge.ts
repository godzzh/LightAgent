import { api } from './client'
import type {
  Dataset,
  DatasetQueryItem,
  DefaultModelsMap,
  KDocument,
  ModelConfig,
  ModelProvider,
  ModelType,
  Paged,
  ProviderPreset,
  RetrieveHit,
  Segment,
  Tool,
} from '@/types'

export const modelApi = {
  presets: () => api.get<ProviderPreset[]>('/models/presets'),
  providers: () => api.get<ModelProvider[]>('/models/providers'),
  createProvider: (data: Record<string, any>) => api.post<ModelProvider>('/models/providers', data),
  updateProvider: (id: string, data: Record<string, any>) =>
    api.patch<ModelProvider>(`/models/providers/${id}`, data),
  deleteProvider: (id: string) => api.del(`/models/providers/${id}`),
  configs: (modelType?: string) =>
    api.get<ModelConfig[]>('/models/configs', modelType ? { model_type: modelType } : {}),
  createConfig: (data: Record<string, any>) => api.post<ModelConfig>('/models/configs', data),
  batchCreateConfigs: (providerId: string, models: Record<string, any>[]) =>
    api.post<{ created: ModelConfig[]; skipped: string[] }>('/models/configs/batch', {
      provider_id: providerId,
      models,
    }),
  updateConfig: (id: string, data: Record<string, any>) =>
    api.patch<ModelConfig>(`/models/configs/${id}`, data),
  deleteConfig: (id: string) => api.del(`/models/configs/${id}`),
  test: (data: Record<string, any>) =>
    api.post<{ ok: boolean; message: string; models: string[]; latency_ms?: number }>(
      '/models/test',
      data,
    ),
  defaultModels: () => api.get<DefaultModelsMap>('/models/default-models'),
  saveDefaultModels: (
    modelSettings: { model_type: ModelType; model_config_id: string | null }[],
  ) => api.post<DefaultModelsMap>('/models/default-models', { model_settings: modelSettings }),
  available: () => api.get<ModelConfig[]>('/models/available'),
}

export const knowledgeApi = {
  datasets: (params: Record<string, any> = {}) => api.get<Paged<Dataset>>('/knowledge/datasets', params),
  dataset: (id: string) => api.get<Dataset>(`/knowledge/datasets/${id}`),
  createDataset: (data: Record<string, any>) => api.post<Dataset>('/knowledge/datasets', data),
  updateDataset: (id: string, data: Record<string, any>) =>
    api.patch<Dataset>(`/knowledge/datasets/${id}`, data),
  deleteDataset: (id: string) => api.del(`/knowledge/datasets/${id}`),
  documents: (datasetId: string, params: Record<string, any> = {}) =>
    api.get<Paged<KDocument>>(`/knowledge/datasets/${datasetId}/documents`, params),
  documentDetail: (docId: string) => api.get<KDocument>(`/knowledge/documents/${docId}`),
  updateDocument: (docId: string, data: { name?: string; enabled?: boolean; archived?: boolean }) =>
    api.patch<KDocument>(`/knowledge/documents/${docId}`, data),
  upload: (datasetId: string, file: File) => {
    const form = new FormData()
    form.append('file', file)
    return api.post<any>(`/knowledge/datasets/${datasetId}/documents`, form)
  },
  createTextDocument: (datasetId: string, data: { name: string; text: string }) =>
    api.post<any>(`/knowledge/datasets/${datasetId}/documents/text`, data),
  deleteDocument: (docId: string) => api.del(`/knowledge/documents/${docId}`),
  reindex: (docId: string) => api.post(`/knowledge/documents/${docId}/reindex`),
  segments: (docId: string, params: Record<string, any> = {}) =>
    api.get<Paged<Segment>>(`/knowledge/documents/${docId}/segments`, params),
  createSegment: (docId: string, data: { content: string; keywords?: string[]; answer?: string }) =>
    api.post<Segment>(`/knowledge/documents/${docId}/segments`, data),
  updateSegment: (
    segmentId: string,
    data: string | { content?: string; keywords?: string[]; enabled?: boolean; answer?: string },
  ) =>
    api.patch<Segment>(
      `/knowledge/segments/${segmentId}`,
      typeof data === 'string' ? { content: data } : data,
    ),
  deleteSegment: (segmentId: string) => api.del(`/knowledge/segments/${segmentId}`),
  retrieve: (data: Record<string, any>) =>
    api.post<{ results: RetrieveHit[]; fallback: boolean; message?: string }>('/knowledge/retrieve', data),
  queries: (datasetId: string, params: Record<string, any> = {}) =>
    api.get<Paged<DatasetQueryItem>>(`/knowledge/datasets/${datasetId}/queries`, params),
  estimateChunks: (params: {
    file?: File
    text?: string
    split_strategy: string
    chunk_size: number
    chunk_overlap: number
    separator: string
    keep_heading: boolean
    clean_whitespace: boolean
    remove_urls_emails: boolean
  }) => {
    const form = new FormData()
    if (params.file) form.append('file', params.file)
    if (params.text) form.append('text', params.text)
    form.append('split_strategy', params.split_strategy)
    form.append('chunk_size', String(params.chunk_size))
    form.append('chunk_overlap', String(params.chunk_overlap))
    form.append('separator', params.separator)
    form.append('keep_heading', String(params.keep_heading))
    form.append('clean_whitespace', String(params.clean_whitespace))
    form.append('remove_urls_emails', String(params.remove_urls_emails))
    return api.post<{ total: number; char_count: number; raw_preview?: string; chunks: any[] }>(
      '/knowledge/estimate-chunks',
      form,
    )
  },
}

export const toolApi = {
  list: (params: Record<string, any> = {}) => api.get<Paged<Tool>>('/tools', params),
  builtin: () => api.get<any[]>('/tools/builtin'),
  create: (data: Record<string, any>) => api.post<Tool>('/tools', data),
  update: (id: string, data: Record<string, any>) => api.patch<Tool>(`/tools/${id}`, data),
  remove: (id: string) => api.del(`/tools/${id}`),
  test: (id: string, args: Record<string, any>) => api.post<any>(`/tools/${id}/test`, { arguments: args }),
  testBuiltin: (toolKey: string, args: Record<string, any>) =>
    api.post<any>(`/tools/builtin/${toolKey}/test`, { arguments: args }),
}
