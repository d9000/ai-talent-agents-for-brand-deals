export type ActingRole = 'brand' | 'creator'

export type AuthContext = {
  username: string
  acting_role: ActingRole
  acting_creator_id: string | null
  csrf_token: string
}

export type CreatorSummary = {
  id: string
  slug: string
  display_name: string
  vertical: string
  languages: string[]
  currency: string
}

export type ActiveDeal = {
  brand_name: string
  category: string
  exclusivity_scope: string
  starts_at: string
  ends_at: string
  notes: string | null
}

export type CreatorDetail = CreatorSummary & {
  timezone: string
  active_deals: ActiveDeal[]
}

export type RateCardItem = {
  kind: string
  list_price: string
  floor_price: string
  unit: string
}

export type RateCard = {
  version: number
  effective_from: string
  is_current: boolean
  items: RateCardItem[]
}

export type Rules = {
  usage_rate_pct: number
  usage_max_days: number
  exclusivity_rate_pct: number
  exclusivity_max_days: number
  bundle_min_items: number
  bundle_discount_pct: number
  payment_terms_max_days: number
  blocked_categories: string[]
  approval_categories: string[]
  approval_formats: string[]
  notes: string | null
}

export type Voice = {
  tone: string
  style: string
  emoji_policy: string
  examples: string[]
  updated_at: string
}

export type RateCardItemInput = {
  kind: string
  list_price: string
  floor_price: string
  unit: string
}

export type RulesInput = {
  usage_rate_pct: number
  usage_max_days: number
  exclusivity_rate_pct: number
  exclusivity_max_days: number
  bundle_min_items: number
  bundle_discount_pct: number
  payment_terms_max_days: number
  blocked_categories: string[]
  approval_categories: string[]
  approval_formats: string[]
  notes: string | null
}

export type Brand = {
  id: string
  name: string
}

export type ConversationCreated = {
  conversation_id: string
  status: string
  creator_id: string
  brand: Brand
  events_url: string
}

export type ConversationSummary = {
  conversation_id: string
  brand_name: string
  status: string
  current_offer: string | null
  currency: string
  priority_score: number
  needs_attention: boolean
  last_message_at: string | null
  last_message_preview: string | null
  last_message_author: string | null
}

export type ConversationDetail = {
  conversation_id: string
  creator_id: string
  brand: Brand
  status: string
  current_offer: string | null
  currency: string
  priority_score: number
  needs_attention: boolean
  filtered_reason: string | null
  last_message_at: string | null
  deal_sheet: { version: number; status: string; total: string } | null
}

export type Message = {
  id: string
  author: string
  body: string
  provider: string | null
  model: string | null
  fallback_used: boolean
  created_at: string
}

export type MessageQueued = {
  message_id: string
  agent_run_id: string
  status: string
}

export type DealLine = {
  kind: string
  quantity: number
  list_price: string
  floor_price: string | null
  discount: string
  line_total: string
  position: number
}

export type DealSheetVersion = {
  version: number
  status: string
  terms: Record<string, unknown>
  subtotal: string
  discount: string
  usage_fee: string
  exclusivity_fee: string
  total: string
  usage_days: number
  exclusivity_days: number
  currency: string
  rate_card_version: number
  created_by: string
  created_at: string
}

export type DealSheet = {
  conversation_id: string
  current_version: number
  status: string
  updated_at: string
  current: DealSheetVersion
  lines: DealLine[]
  history: DealSheetVersion[]
}

export type Approval = {
  id: string
  conversation_id: string
  brand_name: string
  reason_code: string
  proposed_terms: Record<string, unknown>
  terms_hash: string
  status: string
  agent_recommendation: string
  created_at: string
  resolved_at: string | null
}

export type Agreement = {
  id: string
  conversation_id: string
  brand_name: string
  version: number
  terms: Record<string, unknown>
  terms_hash: string
  total: string
  currency: string
  first_offer_total: string
  uplift_ratio: number
  status: string
  created_at: string
}

export type InboxResponse = {
  items: ConversationSummary[]
  next_cursor: string | null
}

export type MessageList = {
  items: Message[]
  next_cursor: string | null
}

export type ApprovalList = {
  items: Approval[]
  next_cursor: string | null
}

export type AgreementList = {
  items: Agreement[]
  next_cursor: string | null
}

type Problem = {
  title?: string
  detail?: string
  code?: string
  request_id?: string
  status?: number
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly detail: string
  readonly requestId: string | null

  constructor(status: number, problem: Problem) {
    super(problem.detail ?? problem.title ?? 'Request failed')
    this.name = 'ApiError'
    this.status = status
    this.code = problem.code ?? 'REQUEST_FAILED'
    this.detail = problem.detail ?? problem.title ?? 'Request failed'
    this.requestId = problem.request_id ?? null
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json')
  if (init.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const response = await fetch(`/api/v1${path}`, {
    credentials: 'include',
    ...init,
    headers,
  })

  if (response.status === 204) {
    return undefined as T
  }

  const text = await response.text()
  let payload: unknown = null
  if (text) {
    try {
      payload = JSON.parse(text) as unknown
    } catch {
      payload = null
    }
  }

  if (!response.ok) {
    throw new ApiError(
      response.status,
      (payload && typeof payload === 'object' ? payload : {}) as Problem,
    )
  }

  return payload as T
}

function mutationHeaders(csrf: string): HeadersInit {
  return { 'X-CSRF-Token': csrf }
}

function post<T>(path: string, body: unknown, csrf: string): Promise<T> {
  return request<T>(path, {
    method: 'POST',
    body: JSON.stringify(body),
    headers: mutationHeaders(csrf),
  })
}

export const api = {
  login: (username: string, password: string) =>
    request<AuthContext>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),

  me: () => request<AuthContext>('/auth/me'),

  logout: (csrf: string) =>
    request<{ status: string }>('/auth/logout', {
      method: 'POST',
      headers: mutationHeaders(csrf),
    }),

  actingAs: (csrf: string, role: ActingRole, creatorId?: string) =>
    post<AuthContext>('/auth/acting-as', { role, creator_id: creatorId ?? null }, csrf),

  listCreators: () => request<{ items: CreatorSummary[] }>('/creators'),

  getCreator: (creatorId: string) => request<CreatorDetail>(`/creators/${creatorId}`),

  getRateCard: (creatorId: string) => request<RateCard>(`/creators/${creatorId}/rate-card`),

  getRules: (creatorId: string) => request<Rules>(`/creators/${creatorId}/rules`),

  getVoice: (creatorId: string) => request<Voice>(`/creators/${creatorId}/voice`),

  updateRateCard: (
    csrf: string,
    creatorId: string,
    payload: { items: RateCardItemInput[]; rules: RulesInput },
  ) =>
    request<RateCard>(`/creators/${creatorId}/rate-card`, {
      method: 'PUT',
      body: JSON.stringify(payload),
      headers: mutationHeaders(csrf),
    }),

  updateRules: (csrf: string, creatorId: string, payload: RulesInput) =>
    request<Rules>(`/creators/${creatorId}/rules`, {
      method: 'PUT',
      body: JSON.stringify(payload),
      headers: mutationHeaders(csrf),
    }),

  updateVoice: (
    csrf: string,
    creatorId: string,
    payload: { tone?: string; style?: string; emoji_policy?: string; examples?: string[] },
  ) =>
    request<Voice>(`/creators/${creatorId}/voice`, {
      method: 'PUT',
      body: JSON.stringify(payload),
      headers: mutationHeaders(csrf),
    }),

  startConversation: (
    csrf: string,
    payload: {
      creator_id: string
      brand_name: string
      message: string
      client_message_id?: string
    },
  ) => post<ConversationCreated>('/conversations', payload, csrf),

  listInbox: (creatorId: string, filter: 'inbox' | 'filtered' | 'all') =>
    request<InboxResponse>(`/creators/${creatorId}/conversations?filter=${filter}&limit=100`),

  getConversation: (conversationId: string) =>
    request<ConversationDetail>(`/conversations/${conversationId}`),

  listMessages: (conversationId: string) =>
    request<MessageList>(`/conversations/${conversationId}/messages?limit=100`),

  sendMessage: (csrf: string, conversationId: string, body: string) =>
    post<MessageQueued>(`/conversations/${conversationId}/messages`, { body }, csrf),

  getDealSheet: (conversationId: string) =>
    request<DealSheet>(`/conversations/${conversationId}/deal-sheet`),

  listApprovals: (creatorId: string, status = 'pending') =>
    request<ApprovalList>(`/creators/${creatorId}/approvals?status=${status}&limit=100`),

  decideApproval: (
    csrf: string,
    approvalId: string,
    decision: 'approve' | 'reject' | 'instruct',
    freeText?: string,
  ) =>
    post<{ approval: Approval; conversation_status: string }>(
      `/approvals/${approvalId}/decision`,
      { decision, free_text: freeText ?? null },
      csrf,
    ),

  listAgreements: (creatorId: string) =>
    request<AgreementList>(`/creators/${creatorId}/agreements?limit=100`),

  eventsUrl: (conversationId: string) => `/api/v1/conversations/${conversationId}/events`,
}
