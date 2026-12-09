export type ChatRole = 'user' | 'assistant'

export interface ChatMessage {
  id: string
  role: ChatRole
  content: string
  context: {
    scan_id?: string | null
    finding_id?: string | null
    provider?: string
    model?: string
  }
  created_at: string
}

export interface ChatThread {
  id: string
  project_id: string
  scan_id: string | null
  messages: ChatMessage[]
}

export interface ChatRequest {
  message: string
  scan_id?: string | null
  finding_id?: string | null
}
