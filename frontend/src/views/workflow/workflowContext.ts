import type { InjectionKey, Ref } from 'vue'
import type { Workflow } from '@/types'

export interface WorkflowDetailContext {
  workflow: Ref<Workflow | null>
  loading: Ref<boolean>
  refreshWorkflow: () => Promise<void>
  updateLocalWorkflow: (wf: Workflow) => void
}

export const WORKFLOW_DETAIL_KEY: InjectionKey<WorkflowDetailContext> = Symbol('la-workflow-detail')
