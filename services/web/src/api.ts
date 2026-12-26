import { refreshIfStaleBuild } from './lib/buildRefresh'

export type User = {
  id: number
  email: string | null
  display_name: string
}

export type AuthStatus = {
  bootstrapped: boolean
  user: User | null
  permissions: string[]
}

export type RegistrationInvite = {
  with_collaborator_request?: boolean
  id: number
  email: string | null
  expires_at: string
  consumed_at: string | null
  consumed_by_user_id: number | null
  created_at: string
}

export type RegistrationInviteCreated = RegistrationInvite & {
  token: string
  register_path: string
}

export type InvitePreview = {
  valid: boolean
  email: string | null
  email_bound: boolean
  expires_at: string
}

export type PasswordResetCreated = {
  id: number
  user_id: number
  expires_at: string
  created_at: string
  token: string
  reset_path: string
}

export type PasswordResetPreview = {
  valid: boolean
  email: string | null
  expires_at: string
}

export type CalendarFeed = {
  id: number
  name: string
  redacted: boolean
  expires_at: string | null
  revoked_at: string | null
  last_accessed_at: string | null
  created_at: string
}

export type CalendarFeedCreated = CalendarFeed & {
  token: string
}

export type CommentRef = {
  kind: 'user' | 'task' | 'artifact' | 'comment' | string
  raw: string
  start: number
  end: number
  label?: string
  user_id?: number
  email?: string | null
  display_name?: string
  task_id?: string
  number?: number
  title?: string
  artifact_id?: number
  comment_id?: number
  /** False when the target exists but is not shared with the viewer (Slack-style). */
  accessible?: boolean
}

export type RecurrenceFreq = 'daily' | 'weekly' | 'monthly' | 'yearly'
export type RecurrenceMode = 'schedule' | 'completion'
export type RecurrenceWeekday = 'MO' | 'TU' | 'WE' | 'TH' | 'FR' | 'SA' | 'SU'
export type RecurrenceEnds =
  | { type: 'never' }
  | { type: 'until'; until: string }
  | { type: 'count'; count: number }

export type TaskRecurrence = {
  freq: RecurrenceFreq
  interval: number
  by_weekday: RecurrenceWeekday[] | null
  by_monthday: number | null
  mode: RecurrenceMode
  ends: RecurrenceEnds
  occurrences_done: number
}

export type ReminderUnit = 'minutes' | 'hours' | 'days' | 'weeks' | 'months'

export type TaskReminder = {
  amount: number
  unit: ReminderUnit
}

export type Task = {
  id: string
  number: number
  owner_user_id: number
  parent_task_id: string | null
  external_id: string | null
  title: string
  description: string | null
  /** Shorthand refs in description (# & ~ @), same shape as comment refs. */
  description_refs?: CommentRef[]
  status: string
  priority: number
  rank: number
  source: string
  due_at: string | null
  /** Named chip / exact intent; null = legacy timestamp-only grouping. */
  due_horizon:
    | 'today'
    | 'tomorrow'
    | 'week'
    | 'next_week'
    | 'month'
    | 'next_month'
    | 'quarter'
    | 'year'
    | 'exact'
    | null
  /** Optional timed calendar event length in minutes; null = default 30. */
  duration_minutes?: number | null
  /** Include this task in ICS calendar feeds. */
  calendar_include?: boolean
  /** Show the ICS event as all-day instead of starting at the due time. */
  calendar_all_day?: boolean
  /** Advance-in-place recurrence; null when not recurring. */
  recurrence?: TaskRecurrence | null
  /** Locale-neutral English summary from the API. */
  recurrence_summary?: string | null
  /** Relative due reminders for calendar VALARM. */
  reminders?: TaskReminder[]
  reminders_summary?: string | null
  claimed_by_token_id: number | null
  claimed_by_token_name: string | null
  claim_expires_at: string | null
  last_error: string | null
  status_reason: string | null
  require_artifact_on_done: boolean
  outcome_schema_json: string | null
  outcome_json: string | null
  completed_at: string | null
  cancelled_at: string | null
  archived_at: string | null
  unread: boolean
  shared: boolean
  created_at: string
  updated_at: string
}

export type SavedView = {
  id: number
  name: string
  filter_key: string
  query: string
  position: number
  created_at: string
  updated_at: string
}

export type TaskEvent = {
  id: number
  task_id: string
  type: string
  actor_user_id: number
  actor_token_id: number | null
  actor_token_name: string | null
  actor_role_name: string | null
  payload_json: string | null
  created_at: string
}

export type Artifact = {
  id: number
  task_id: string
  kind: string
  title: string
  content_text: string | null
  storage_key: string | null
  content_type: string | null
  /** Stored blob bytes for kind=file; 0 for inline kinds. */
  byte_size?: number
  created_by_user_id: number
  created_at: string
  can_modify?: boolean
  task_title?: string | null
  task_number?: number | null
}

export type StorageKindTotal = {
  kind: string
  artifact_count: number
  stored_bytes: number
}

export type StorageUploader = {
  user_id: number
  email: string | null
  display_name: string
  artifact_count: number
  stored_bytes: number
}

export type StorageTask = {
  task_id: string
  task_number: number
  title: string
  artifact_count: number
  stored_bytes: number
}

export type StorageOverview = {
  size_note: string
  artifact_count: number
  stored_bytes: number
  by_kind: StorageKindTotal[]
  by_uploader: StorageUploader[]
  top_tasks: StorageTask[]
}

export type AdminPermission = {
  id: number
  code: string
  description: string
}

export type AdminRole = {
  id: number
  name: string
  description: string
  is_system: boolean
  permission_codes: string[]
  global_assignment_count: number
  task_assignment_count: number
  token_count: number
}

export type AdminUserRole = {
  membership_id: number
  role_id: number
  role_name: string
}

export type AdminUser = {
  id: number
  email: string | null
  display_name: string
  created_at: string
  global_roles: AdminUserRole[]
}

export type AdminAssignment = {
  id: number
  user_id: number
  user_email: string | null
  user_display_name: string
  role_id: number
  role_name: string
  scope_type: string
  scope_task_id: string | null
  task_number: number | null
  task_title: string | null
  created_at: string
}

export type UsageCount = { key: string; count: number }

export type AdminUsage = {
  privacy_note: string
  window_days: number
  generated_at: string
  users_count: number
  roles_count: number
  custom_roles_count: number
  global_memberships_count: number
  task_memberships_count: number
  memberships_by_role: { role_name: string; global_count: number; task_count: number }[]
  tokens_active: number
  tokens_revoked: number
  tasks_total: number
  tasks_archived: number
  tasks_by_status: UsageCount[]
  completions_in_window: number
  comments_in_window: number
  events_in_window: number
  events_by_type: UsageCount[]
  human_events_in_window: number
  agent_events_in_window: number
  claims_active: number
  claims_expired: number
  api_requests_in_window: number
  api_status_mix: UsageCount[]
  api_top_paths: { method: string; path: string; count: number }[]
  requests_by_day: DayCount[]
  mcp_calls_in_window: number
  mcp_status_mix: UsageCount[]
  mcp_top_tools: UsageCount[]
  mcp_calls_by_day: DayCount[]
  completions_by_day: DayCount[]
  artifacts_count: number
  artifact_bytes: number
  artifacts_by_kind: UsageCount[]
  push_subscriptions_count: number
  webhooks_count: number
  invites_open: number
  invites_consumed: number
}

export type DayCount = { day: string; count: number }

export type UserStats = {
  window_days: number
  generated_at: string
  throughput: { completed: number; prior_completed: number; delta: number }
  completion_rate: {
    done: number
    failed: number
    cancelled: number
    rate: number | null
  }
  cycle_time: { sample_size: number; median_hours: number | null }
  wip: { open: number; open_older_than_7d: number; open_older_than_30d: number }
  blocked: { count: number }
  failed: { count: number; in_window: number }
  priority: { p1_p2_open: number; p1_p2_done_in_window: number }
  streak: { current_days: number; active_days_in_window: number }
  actor_mix: { agent_completions: number; human_completions: number }
  claims: { active: number; expired: number }
  outcomes: { with_outcome: number; without_outcome: number }
  shared: { owned_completions: number; shared_with_me_completions: number }
  completions_by_day: DayCount[]
}

export type BackupImportResult = {
  exported_at: string
  artifacts_restored: number
  artifact_bytes: number
  artifacts_missing: number
  message: string
}

export type ArtifactListPage = {
  items: Artifact[]
  total: number
  offset: number
  limit: number
  has_more: boolean
  kind_counts: Record<string, number>
}

export type ArtifactListParams = {
  kind?: string
  q?: string
  sort?: string
  mine?: boolean
  offset?: number
  limit?: number
}

export type TaskLink = {
  id: number
  from_task_id: string
  to_task_id: string
  kind: string
  created_by_user_id: number
  created_by_token_id: number | null
  created_at: string
}

export type TaskDetail = {
  task: Task
  events: TaskEvent[]
  artifacts: Artifact[]
  children: Task[]
  links: TaskLink[]
  watching: boolean
}

export type ExternalShare = {
  id: number
  task_id: string
  name: string
  expires_at: string | null
  revoked_at: string | null
  created_by_user_id: number
  created_at: string
}

export type ExternalShareCreated = ExternalShare & {
  token: string
}

export type Notification = {
  id: number
  user_id: number
  task_id: string | null
  kind: string
  title: string
  body: string | null
  payload_json: string | null
  actor_user_id: number
  read_at: string | null
  created_at: string
}

export type UnreadCount = {
  count: number
}

export type TaskComment = {
  id: number
  event_id: number | null
  task_id: string
  body: string
  refs: CommentRef[]
  mentioned_user_ids: number[]
  author_user_id: number
  author_token_id: number | null
  author_token_name: string | null
  author_display_name: string
  author_email: string | null
  author_label: string
  attachments: Artifact[]
  created_at: string
  updated_at: string
  can_edit: boolean
}

export type ActivityActor = {
  user_id: number
  token_id: number | null
  label: string
  display_name: string | null
  email: string | null
  token_name: string | null
}

export type ActivityItem = {
  id: string
  kind: 'comment' | 'event'
  created_at: string
  actor: ActivityActor
  comment: TaskComment | null
  event: TaskEvent | null
}

export type ActivityFeed = {
  items: ActivityItem[]
  order: 'asc' | 'desc'
}

export type ExternalShareDetail = {
  task: Task
  events: TaskEvent[]
  artifacts: Artifact[]
  children: Task[]
  links: TaskLink[]
  comments: TaskComment[]
}

export type MentionableUser = {
  user_id: number
  email: string | null
  display_name: string
  handle: string
  nickname: string | null
}

export type Collaborator = {
  id: number
  email: string | null
  display_name: string
  nickname: string | null
}

export type CollaboratorRequest = {
  id: number
  direction: 'incoming' | 'outgoing' | string
  status: string
  user_id: number
  email: string | null
  display_name: string
  created_at: string
  responded_at: string | null
}

export type TaskShare = {
  id: number
  user_id: number
  email: string | null
  display_name: string
  role: 'viewer' | 'commentor' | 'editor' | string
  created_at: string
}

export type Role = {
  id: number
  name: string
  description: string
}

export type ApiToken = {
  id: number
  name: string
  role_id: number | null
  role_name: string | null
  created_at: string
  last_used_at: string | null
  revoked_at: string | null
}

export type ApiTokenCreated = ApiToken & {
  token: string
}

export type TokenUsageBucket = {
  bucket: string
  count: number
}

export type TokenUsageStatus = {
  status_class: '2xx' | '3xx' | '4xx' | '5xx' | 'other'
  count: number
}

export type TokenUsagePath = {
  path: string
  count: number
}

export type TokenUsage = {
  window_days: number
  generated_at: string
  granularity: 'hour' | 'day'
  total_requests: number
  requests_by_bucket: TokenUsageBucket[]
  status_mix: TokenUsageStatus[]
  top_paths: TokenUsagePath[]
}

export type TokenRequestLog = {
  id: number
  created_at: string
  method: string
  path: string
  status_code: number
  client_ip: string | null
  user_agent: string | null
}

export type TokenRequestPage = {
  total: number
  offset: number
  limit: number
  has_more: boolean
  items: TokenRequestLog[]
}

export type Webhook = {
  id: number
  name: string
  url: string
  event_types: string[]
  enabled: boolean
  created_at: string
  last_delivered_at: string | null
  last_status_code: number | null
  last_error: string | null
}

export type WebhookCreated = Webhook & {
  secret: string
}

export type VersionStatus = {
  version: string
  latest_version: string | null
  update_available: boolean
  release_url: string | null
}

export type CustomThemePreference = {
  id: string
  name: string
  base: 'light' | 'dark'
  tokens: Record<string, string>
}

export type TaskSortMode = 'custom' | 'date'

export type NotificationSort = 'newest' | 'oldest'

/** All in-app notification kinds the API can emit (claim_renewed is never emitted). */
export const NOTIFICATION_KINDS = [
  'status_changed',
  'commented',
  'mentioned',
  'shared',
  'invite_accepted',
  'collaborator_requested',
  'collaborator_accepted',
  'artifact_added',
  'task_updated',
  'claimed',
  'released',
] as const

export type NotificationKind = (typeof NOTIFICATION_KINDS)[number]

/** Default feed selection: meaningful activity, not claim/release lease noise. */
export const DEFAULT_NOTIFICATION_KINDS: NotificationKind[] = [
  'mentioned',
  'shared',
  'commented',
  'status_changed',
  'invite_accepted',
  'collaborator_requested',
  'collaborator_accepted',
  'artifact_added',
  'task_updated',
]

export type DateFormat = 'DD/MM/YYYY' | 'MM/DD/YYYY' | 'YYYY-MM-DD'
export type TimeFormat = '24h' | '12h'
export type TextBidi = 'default' | 'smart'

export type UserPreferences = {
  theme: string | null
  locale: 'en' | 'he' | null
  text_bidi: TextBidi | null
  custom_themes: CustomThemePreference[] | null
  task_sort_mode: TaskSortMode | null
  notification_kinds: string[] | null
  push_notification_kinds: string[] | null
  notification_sort: NotificationSort | null
  date_format: DateFormat | null
  time_format: TimeFormat | null
}

export type PushSubscriptionRecord = {
  id: number
  endpoint: string
  user_agent: string | null
  created_at: string
  updated_at: string
}

export type PushSubscriptionCreate = {
  endpoint: string
  keys: { p256dh: string; auth: string }
  user_agent?: string | null
}

function formatValidationItem(item: unknown): string {
  if (typeof item === 'string') return item
  if (item && typeof item === 'object' && 'msg' in item) {
    const msg = String((item as { msg: unknown }).msg)
    return msg.replace(/^Value error,\s*/i, '')
  }
  return ''
}

/** Flatten FastAPI `detail` (string or validation error array) for UI. */
function formatApiDetail(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map(formatValidationItem).filter(Boolean).join('; ')
  }
  return ''
}

async function requestError(res: Response): Promise<never> {
  let detail = ''
  try {
    const body = (await res.json()) as { detail?: unknown }
    detail = formatApiDetail(body.detail)
  } catch {
    /* ignore */
  }
  throw new Error(detail || 'Request failed')
}

function noteBuildHeader(res: Response): void {
  void refreshIfStaleBuild(res).catch((err: unknown) => {
    console.warn('waymark: stale-build refresh failed', err)
  })
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  })
  noteBuildHeader(res)
  if (!res.ok) await requestError(res)
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

async function fetchBlob(
  path: string,
  fallbackFilename: string,
): Promise<{ blob: Blob; filename: string }> {
  const res = await fetch(path, { credentials: 'include' })
  noteBuildHeader(res)
  if (!res.ok) await requestError(res)
  const blob = await res.blob()
  const header = res.headers.get('content-disposition')
  const match = header?.match(/filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i)
  const encoded = match?.[1]
  const plain = match?.[2]
  const filename = encoded
    ? decodeURIComponent(encoded)
    : plain || fallbackFilename
  return { blob, filename }
}

async function downloadBlob(path: string, fallbackFilename: string): Promise<void> {
  const { blob, filename } = await fetchBlob(path, fallbackFilename)
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  anchor.click()
  URL.revokeObjectURL(url)
}

export const api = {
  version: () => request<VersionStatus>('/api/version'),
  status: () => request<AuthStatus>('/api/auth/status'),
  getPreferences: () => request<UserPreferences>('/api/me/preferences'),
  patchPreferences: (body: Partial<UserPreferences>) =>
    request<UserPreferences>('/api/me/preferences', {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  getVapidPublicKey: () =>
    request<{ public_key: string }>('/api/me/push/vapid-public-key'),
  listPushSubscriptions: () =>
    request<PushSubscriptionRecord[]>('/api/me/push/subscriptions'),
  upsertPushSubscription: (body: PushSubscriptionCreate) =>
    request<PushSubscriptionRecord>('/api/me/push/subscriptions', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  deletePushSubscription: (id: number) =>
    request<void>(`/api/me/push/subscriptions/${id}`, { method: 'DELETE' }),
  listCalendarFeeds: () => request<CalendarFeed[]>('/api/me/calendar-feeds'),
  createCalendarFeed: (body: {
    name: string
    redacted?: boolean
    expires_at?: string | null
  }) =>
    request<CalendarFeedCreated>('/api/me/calendar-feeds', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  updateCalendarFeed: (feedId: number, body: { name: string }) =>
    request<CalendarFeed>(`/api/me/calendar-feeds/${feedId}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  revokeCalendarFeed: (feedId: number) =>
    request<CalendarFeed>(`/api/me/calendar-feeds/${feedId}/revoke`, {
      method: 'POST',
    }),
  getMyStats: (windowDays = 7) =>
    request<UserStats>(`/api/me/stats?window_days=${windowDays}`),
  listCollaborators: (q?: string) => {
    const params = new URLSearchParams()
    if (q?.trim()) params.set('q', q.trim())
    const qs = params.toString()
    return request<Collaborator[]>(`/api/me/collaborators${qs ? `?${qs}` : ''}`)
  },
  listCollaboratorRequests: () =>
    request<CollaboratorRequest[]>('/api/me/collaborators/requests'),
  requestCollaborator: (email: string) =>
    request<CollaboratorRequest>('/api/me/collaborators/requests', {
      method: 'POST',
      body: JSON.stringify({ email }),
    }),
  acceptCollaboratorRequest: (requestId: number) =>
    request<CollaboratorRequest>(
      `/api/me/collaborators/requests/${requestId}/accept`,
      { method: 'POST' },
    ),
  rejectCollaboratorRequest: (requestId: number) =>
    request<void>(`/api/me/collaborators/requests/${requestId}/reject`, {
      method: 'POST',
    }),
  removeCollaborator: (userId: number) =>
    request<void>(`/api/me/collaborators/${userId}`, { method: 'DELETE' }),
  patchCollaboratorNickname: (userId: number, nickname: string | null) =>
    request<Collaborator>(`/api/me/collaborators/${userId}`, {
      method: 'PATCH',
      body: JSON.stringify({ nickname }),
    }),
  bootstrap: (body: { email: string; display_name: string; password: string }) =>
    request<User>('/api/auth/bootstrap', { method: 'POST', body: JSON.stringify(body) }),
  login: (body: { email: string; password: string }) =>
    request<User>('/api/auth/login', { method: 'POST', body: JSON.stringify(body) }),
  register: (body: {
    token: string
    email: string
    display_name: string
    password: string
  }) =>
    request<User>('/api/auth/register', { method: 'POST', body: JSON.stringify(body) }),
  previewInvite: (token: string) =>
    request<InvitePreview>(`/api/auth/invites/${encodeURIComponent(token)}`),
  previewPasswordReset: (token: string) =>
    request<PasswordResetPreview>(
      `/api/auth/password-reset/${encodeURIComponent(token)}`,
    ),
  completePasswordReset: (body: { token: string; password: string }) =>
    request<User>('/api/auth/password-reset', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  logout: () => request<void>('/api/auth/logout', { method: 'POST' }),
  updateMe: (body: { display_name: string }) =>
    request<User>('/api/auth/me', { method: 'PATCH', body: JSON.stringify(body) }),
  listInvites: () => request<RegistrationInvite[]>('/api/invites'),
  createInvite: (
    body: { email?: string | null; with_collaborator_request?: boolean } = {},
  ) =>
    request<RegistrationInviteCreated>('/api/invites', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  revokeInvite: (id: number) =>
    request<void>(`/api/invites/${id}`, { method: 'DELETE' }),
  getAdminStorage: () => request<StorageOverview>('/api/admin/storage'),
  getAdminUsage: (windowDays = 7) =>
    request<AdminUsage>(`/api/admin/usage?window_days=${windowDays}`),
  listAdminPermissions: () => request<AdminPermission[]>('/api/admin/permissions'),
  listAdminUsers: () => request<AdminUser[]>('/api/admin/users'),
  createAdminUser: (body: {
    email: string
    display_name: string
    password: string
    role_id?: number | null
  }) =>
    request<AdminUser>('/api/admin/users', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  patchAdminUser: (
    userId: number,
    body: { display_name?: string; email?: string },
  ) =>
    request<AdminUser>(`/api/admin/users/${userId}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  createPasswordReset: (userId: number) =>
    request<PasswordResetCreated>(`/api/admin/users/${userId}/password-reset`, {
      method: 'POST',
    }),
  listAdminRoles: () => request<AdminRole[]>('/api/admin/roles'),
  createAdminRole: (body: {
    name: string
    description?: string
    permission_codes: string[]
  }) =>
    request<AdminRole>('/api/admin/roles', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  patchAdminRole: (
    roleId: number,
    body: { description?: string; permission_codes?: string[] },
  ) =>
    request<AdminRole>(`/api/admin/roles/${roleId}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  deleteAdminRole: (roleId: number) =>
    request<void>(`/api/admin/roles/${roleId}`, { method: 'DELETE' }),
  listAdminAssignments: () => request<AdminAssignment[]>('/api/admin/assignments'),
  createAdminAssignment: (body: { user_id: number; role_id: number }) =>
    request<AdminAssignment>('/api/admin/assignments', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  revokeAdminAssignment: (membershipId: number) =>
    request<void>(`/api/admin/assignments/${membershipId}`, { method: 'DELETE' }),
  downloadAdminBackup: async () => {
    await downloadBlob(
      '/api/admin/backup/export',
      'waymark-instance-backup.zip',
    )
  },
  importAdminBackup: async (file: File, confirm: string) => {
    const body = new FormData()
    body.append('file', file)
    body.append('confirm', confirm)
    const res = await fetch('/api/admin/backup/import', {
      method: 'POST',
      credentials: 'include',
      body,
    })
    noteBuildHeader(res)
    if (!res.ok) await requestError(res)
    return res.json() as Promise<BackupImportResult>
  },
  listTasks: (opts?: {
    archived?: boolean
    rootsOnly?: boolean
    parentTaskId?: string
  }) => {
    const params = new URLSearchParams()
    params.set('archived', String(opts?.archived ?? false))
    if (opts?.parentTaskId != null) {
      params.set('parent_task_id', String(opts.parentTaskId))
    } else if (opts?.rootsOnly) {
      params.set('roots_only', 'true')
    }
    return request<Task[]>(`/api/tasks?${params}`)
  },
  getTask: (id: string) => request<TaskDetail>(`/api/tasks/${id}`),
  createTask: (body: {
    title: string
    description?: string
    priority?: number
    parent_task_id?: string | null
    due_at?: string | null
    external_id?: string | null
  }) => request<Task>('/api/tasks', { method: 'POST', body: JSON.stringify(body) }),
  listActivity: (id: string, order: 'asc' | 'desc' = 'desc') =>
    request<ActivityFeed>(`/api/tasks/${id}/activity?order=${order}`),
  updateTask: (id: string, body: Record<string, unknown>) =>
    request<Task>(`/api/tasks/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  reorderTask: (
    id: string,
    body: { before_task_id?: string | null; after_task_id?: string | null } = {},
  ) =>
    request<Task>(`/api/tasks/${id}/reorder`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  bulkUpdateTasks: (body: {
    task_ids: string[]
    status?: string
    priority?: number
    unread?: boolean
  }) =>
    request<Task[]>('/api/tasks/bulk', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  setStatus: (
    id: string,
    status: string,
    options?: {
      outcome?: Record<string, unknown>
      reason?: string
      last_error?: string
    },
  ) =>
    request<Task>(`/api/tasks/${id}/status`, {
      method: 'POST',
      body: JSON.stringify({
        status,
        ...(options?.outcome !== undefined ? { outcome: options.outcome } : {}),
        ...(options?.reason !== undefined ? { reason: options.reason } : {}),
        ...(options?.last_error !== undefined ? { last_error: options.last_error } : {}),
      }),
    }),
  archive: (id: string) => request<Task>(`/api/tasks/${id}/archive`, { method: 'POST' }),
  unarchive: (id: string) =>
    request<Task>(`/api/tasks/${id}/unarchive`, { method: 'POST' }),
  markTaskRead: (id: string) =>
    request<Task>(`/api/tasks/${id}/read`, { method: 'POST' }),
  markTaskUnread: (id: string) =>
    request<Task>(`/api/tasks/${id}/unread`, { method: 'POST' }),
  deleteTask: (id: string) =>
    request<void>(`/api/tasks/${id}`, { method: 'DELETE' }),
  listArtifacts: (opts?: ArtifactListParams) => {
    const params = new URLSearchParams()
    if (opts?.kind && opts.kind !== 'all') params.set('kind', opts.kind)
    if (opts?.q?.trim()) params.set('q', opts.q.trim())
    if (opts?.sort) params.set('sort', opts.sort)
    if (opts?.mine) params.set('mine', 'true')
    if (opts?.offset != null) params.set('offset', String(opts.offset))
    if (opts?.limit != null) params.set('limit', String(opts.limit))
    const qs = params.toString()
    return request<ArtifactListPage>(`/api/artifacts${qs ? `?${qs}` : ''}`)
  },
  addArtifact: (
    id: string,
    body: {
      kind: 'link' | 'text' | 'file' | 'json' | 'location'
      title: string
      content_text?: string
      content_base64?: string
      content_type?: string
    },
  ) =>
    request<Artifact>(`/api/tasks/${id}/artifacts`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  updateArtifact: (
    id: string,
    artifactId: number,
    body: {
      title?: string
      content_text?: string
      content_base64?: string
      content_type?: string
      clear_blob?: boolean
    },
  ) =>
    request<Artifact>(`/api/tasks/${id}/artifacts/${artifactId}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  deleteArtifact: (id: string, artifactId: number) =>
    request<void>(`/api/tasks/${id}/artifacts/${artifactId}`, { method: 'DELETE' }),
  downloadArtifactContent: async (id: string, artifactId: number, filename: string) => {
    await downloadBlob(
      `/api/tasks/${id}/artifacts/${artifactId}/content`,
      filename,
    )
  },
  fetchArtifactContentBlob: async (id: string, artifactId: number, filename: string) => {
    const { blob } = await fetchBlob(
      `/api/tasks/${id}/artifacts/${artifactId}/content`,
      filename,
    )
    return blob
  },
  downloadTaskExport: async (id: string) => {
    await downloadBlob(`/api/tasks/${id}/export`, `waymark-task-${id}-export.zip`)
  },
  createLink: (id: string, body: { to_task_id: string; kind: string }) =>
    request<TaskLink>(`/api/tasks/${id}/links`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  deleteLink: (id: string, linkId: number) =>
    request<void>(`/api/tasks/${id}/links/${linkId}`, { method: 'DELETE' }),
  listShares: (id: string) => request<TaskShare[]>(`/api/tasks/${id}/shares`),
  shareTask: (
    id: string,
    body: {
      user_id?: number
      email?: string
      role: 'viewer' | 'commentor' | 'editor'
    },
  ) =>
    request<TaskShare>(`/api/tasks/${id}/shares`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  unshareTask: (id: string, membershipId: number) =>
    request<void>(`/api/tasks/${id}/shares/${membershipId}`, { method: 'DELETE' }),
  listExternalShares: (id: string) =>
    request<ExternalShare[]>(`/api/tasks/${id}/external-shares`),
  createExternalShare: (
    id: string,
    body: { name: string; expires_at?: string | null },
  ) =>
    request<ExternalShareCreated>(`/api/tasks/${id}/external-shares`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  updateExternalShare: (
    id: string,
    shareId: number,
    body: {
      name?: string
      expires_at?: string | null
      clear_expires_at?: boolean
    },
  ) =>
    request<ExternalShare>(`/api/tasks/${id}/external-shares/${shareId}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  revokeExternalShare: (id: string, shareId: number) =>
    request<ExternalShare>(`/api/tasks/${id}/external-shares/${shareId}/revoke`, {
      method: 'POST',
    }),
  rotateExternalShare: (id: string, shareId: number) =>
    request<ExternalShareCreated>(
      `/api/tasks/${id}/external-shares/${shareId}/rotate`,
      { method: 'POST' },
    ),
  getPublicShare: (token: string) =>
    request<ExternalShareDetail>(`/api/public/shares/${encodeURIComponent(token)}`),
  listPublicShareActivity: (token: string, order: 'asc' | 'desc' = 'desc') =>
    request<ActivityFeed>(
      `/api/public/shares/${encodeURIComponent(token)}/activity?order=${order}`,
    ),
  downloadPublicShareArtifact: (token: string, artifactId: number, filename: string) =>
    downloadBlob(
      `/api/public/shares/${encodeURIComponent(token)}/artifacts/${artifactId}/content`,
      filename,
    ),
  fetchPublicShareArtifactContentBlob: async (
    token: string,
    artifactId: number,
    filename: string,
  ) => {
    const { blob } = await fetchBlob(
      `/api/public/shares/${encodeURIComponent(token)}/artifacts/${artifactId}/content`,
      filename,
    )
    return blob
  },
  watchTask: (id: string) =>
    request<{ watching: boolean }>(`/api/tasks/${id}/watch`, { method: 'PUT' }),
  unwatchTask: (id: string) =>
    request<void>(`/api/tasks/${id}/watch`, { method: 'DELETE' }),
  listComments: (id: string) => request<TaskComment[]>(`/api/tasks/${id}/comments`),
  listMentionables: (id: string) =>
    request<MentionableUser[]>(`/api/tasks/${id}/mentionables`),
  addComment: (
    id: string,
    body: string,
    attachments?: Array<{
      kind: 'link' | 'text' | 'file' | 'json' | 'location'
      title: string
      content_text?: string | null
      content_base64?: string | null
      content_type?: string | null
    }>,
  ) =>
    request<TaskComment>(`/api/tasks/${id}/comments`, {
      method: 'POST',
      body: JSON.stringify({
        body,
        ...(attachments?.length ? { attachments } : {}),
      }),
    }),
  updateComment: (id: string, commentId: number, body: string) =>
    request<TaskComment>(`/api/tasks/${id}/comments/${commentId}`, {
      method: 'PATCH',
      body: JSON.stringify({ body }),
    }),
  attachCommentArtifact: (
    id: string,
    commentId: number,
    body: {
      kind: 'link' | 'text' | 'file' | 'json' | 'location'
      title: string
      content_text?: string | null
      content_base64?: string | null
      content_type?: string | null
    },
  ) =>
    request<Artifact>(`/api/tasks/${id}/comments/${commentId}/artifacts`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  deleteComment: (id: string, commentId: number) =>
    request<void>(`/api/tasks/${id}/comments/${commentId}`, { method: 'DELETE' }),
  listNotifications: (opts?: {
    unreadOnly?: boolean
    limit?: number
    kinds?: string[]
    sort?: NotificationSort
  }) => {
    const params = new URLSearchParams()
    if (opts?.unreadOnly) params.set('unread_only', 'true')
    if (opts?.limit != null) params.set('limit', String(opts.limit))
    if (opts?.sort) params.set('sort', opts.sort)
    for (const kind of opts?.kinds ?? []) params.append('kind', kind)
    const qs = params.toString()
    return request<Notification[]>(`/api/notifications${qs ? `?${qs}` : ''}`)
  },
  unreadNotificationCount: async (opts?: { kinds?: string[] }) => {
    if (opts?.kinds && opts.kinds.length === 0) return { count: 0 }
    const params = new URLSearchParams()
    for (const kind of opts?.kinds ?? []) params.append('kind', kind)
    const qs = params.toString()
    return request<UnreadCount>(`/api/notifications/unread-count${qs ? `?${qs}` : ''}`)
  },
  markNotificationRead: (id: number) =>
    request<Notification>(`/api/notifications/${id}/read`, { method: 'POST' }),
  markAllNotificationsRead: async (opts?: { kinds?: string[] }) => {
    if (opts?.kinds && opts.kinds.length === 0) return { count: 0 }
    const params = new URLSearchParams()
    for (const kind of opts?.kinds ?? []) params.append('kind', kind)
    const qs = params.toString()
    return request<UnreadCount>(`/api/notifications/read-all${qs ? `?${qs}` : ''}`, {
      method: 'POST',
    })
  },
  listTokens: (includeRevoked = false) =>
    request<ApiToken[]>(`/api/tokens?include_revoked=${includeRevoked}`),
  listAssignableRoles: () => request<Role[]>('/api/tokens/roles'),
  createToken: (body: { name: string; role_id?: number | null }) =>
    request<ApiTokenCreated>('/api/tokens', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  revokeToken: (id: number) =>
    request<ApiToken>(`/api/tokens/${id}/revoke`, { method: 'POST' }),
  tokenUsage: (id: number, windowDays = 7) =>
    request<TokenUsage>(`/api/tokens/${id}/usage?window_days=${windowDays}`),
  tokenRequests: (id: number, opts?: { offset?: number; limit?: number; windowDays?: number }) => {
    const params = new URLSearchParams()
    params.set('offset', String(opts?.offset ?? 0))
    params.set('limit', String(opts?.limit ?? 50))
    if (opts?.windowDays != null) params.set('window_days', String(opts.windowDays))
    return request<TokenRequestPage>(`/api/tokens/${id}/requests?${params}`)
  },
  listSavedViews: () => request<SavedView[]>('/api/saved-views'),
  createSavedView: (body: {
    name: string
    filter_key: string
    query?: string
    position?: number
  }) =>
    request<SavedView>('/api/saved-views', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  updateSavedView: (
    id: number,
    body: {
      name?: string
      filter_key?: string
      query?: string
      position?: number
    },
  ) =>
    request<SavedView>(`/api/saved-views/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  deleteSavedView: (id: number) =>
    request<void>(`/api/saved-views/${id}`, { method: 'DELETE' }),
  listWebhooks: () => request<Webhook[]>('/api/webhooks'),
  createWebhook: (body: { name: string; url: string; event_types?: string[] }) =>
    request<WebhookCreated>('/api/webhooks', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  updateWebhook: (
    id: number,
    body: {
      name?: string
      url?: string
      event_types?: string[]
      enabled?: boolean
    },
  ) =>
    request<Webhook>(`/api/webhooks/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  deleteWebhook: (id: number) =>
    request<void>(`/api/webhooks/${id}`, { method: 'DELETE' }),
}
