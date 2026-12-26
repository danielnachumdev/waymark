import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type MouseEvent,
  type ReactNode,
} from 'react'
import type { TFunction } from 'i18next'
import { Trans, useTranslation } from 'react-i18next'
import {
  api,
  type ActivityActor,
  type ActivityFeed,
  type ActivityItem,
  type Artifact,
  type CommentRef,
  type Task,
  type TaskComment,
  type TaskEvent,
} from '../../api'
import { useAuth } from '../../auth'
import { Alert } from '../../components/Feedback'
import { Icon } from '../../components/Icon'
import { Menu } from '../../components/Menu'
import { MarkdownView, MarkdownWithRefs } from '../../components/MarkdownView'
import { ActivitySkeleton } from '../../components/Skeleton'
import { linkEventTaskIds } from '../../lib/activityTaskRef'
import { formatDateTime, formatRelative, humanize, statusLabel } from '../../lib/format'
import { mapPool } from '../../lib/mapPool'
import { useAction } from '../../lib/useAction'
import { userBidiAttrs } from '../../lib/bidi'
import { useConfirm } from '../../lib/dialogs'
import { CommentAttachmentList } from './CommentAttachmentList'
import { CommentRefChip } from './CommentRefChip'
import { InaccessibleRefChip } from './InaccessibleRefChip'
import {
  commentAnchorId,
  highlightComment,
  highlightShare,
  shareUserAnchorId,
} from './commentAnchors'
import { useHashHighlight } from './useHashHighlight'
import './ActivitySection.css'
import './CommentsSection.css'
import './CommentRefChip.css'

const EMPTY_ARTIFACTS: Artifact[] = []
const EMPTY_COMMENTS = new Map<number, TaskComment>()

type TaskSummary = Pick<Task, 'id' | 'number' | 'title'>
type TaskRefLookup =
  | { status: 'ok'; summary: TaskSummary }
  | { status: 'private' }

function taskRefFromSummary(publicId: string, summary: TaskSummary | undefined): CommentRef {
  return {
    kind: 'task',
    raw: `#${publicId}`,
    start: 0,
    end: 0,
    task_id: publicId,
    number: summary?.number,
    title: summary?.title,
    label: summary ? `#${summary.number}` : undefined,
    accessible: true,
  }
}

function ActivityTaskChip({
  pageTaskId,
  publicId,
  lookup,
}: {
  pageTaskId: string
  publicId: string
  lookup: TaskRefLookup | undefined
}) {
  if (lookup?.status === 'private') {
    return <InaccessibleRefChip />
  }
  return (
    <CommentRefChip
      taskId={pageTaskId}
      commentRef={taskRefFromSummary(publicId, lookup?.summary)}
      artifacts={EMPTY_ARTIFACTS}
      commentsById={EMPTY_COMMENTS}
      showTitle
    />
  )
}

/** Traceability noise: claims/leases, artifact churn (also on comments / Artifacts), comment edits. */
const SECONDARY_EVENT_TYPES = new Set([
  'claimed',
  'claim_renewed',
  'released',
  'claim_failed',
  'release_failed',
  'heartbeat_failed',
  'artifact_added',
  'artifact_deleted',
  'artifact_updated',
  'comment_updated',
])

function isPrimaryActivityItem(item: ActivityItem): boolean {
  if (item.kind === 'comment') return true
  const type = item.event?.type
  if (!type) return true
  return !SECONDARY_EVENT_TYPES.has(type)
}

type Payload = Record<string, unknown>

function parsePayload(raw: string | null): Payload | null {
  if (!raw) return null
  try {
    const value: unknown = JSON.parse(raw)
    return value && typeof value === 'object' ? (value as Payload) : null
  } catch {
    return null
  }
}

function text(value: unknown) {
  return typeof value === 'string' && value ? value : null
}

function intId(value: unknown) {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function leaseSeconds(payload: Payload | null) {
  const seconds = payload?.lease_seconds
  return typeof seconds === 'number' ? seconds : null
}

function shareRoleLabel(t: TFunction, role: string | null) {
  if (role === 'viewer') return t('tasks:shareRoleViewer')
  if (role === 'commentor') return t('tasks:shareRoleCommentor')
  if (role === 'editor') return t('tasks:shareRoleEditor')
  return role
}

function personDisplayLabel(
  t: TFunction,
  opts: {
    userId: number | null
    meId: number | undefined
    displayName?: string | null
    nickname?: string | null
    fallbackLabel?: string | null
  },
) {
  if (opts.userId != null && opts.meId != null && opts.userId === opts.meId) {
    return t('actor.you')
  }
  const nick = opts.nickname?.trim()
  if (nick) return nick
  const name = opts.displayName?.trim()
  if (name) return name
  const fallback = opts.fallbackLabel?.trim()
  if (fallback && !fallback.includes('@')) return fallback
  if (opts.userId != null) return t('actor.user', { id: opts.userId })
  return t('actor.user', { id: '?' })
}

function ActivityUserLink({
  userId,
  label,
  chip = false,
}: {
  userId: number
  label: string
  chip?: boolean
}) {
  const href = `#${shareUserAnchorId(userId)}`

  function onActivate(e: MouseEvent<HTMLAnchorElement>) {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
    e.preventDefault()
    window.history.replaceState(null, '', href)
    highlightShare(userId)
  }

  return (
    <a
      href={href}
      className={chip ? 'comment-chip kind-user' : 'activity-user-link'}
      onClick={onActivate}
    >
      {chip ? `@${label}` : label}
    </a>
  )
}

function ActorLink({
  actor,
  meId,
  fallbackLabel,
}: {
  actor: ActivityActor
  meId: number | undefined
  fallbackLabel?: string | null
}) {
  const { t } = useTranslation('detail')
  const isSelf = meId != null && actor.user_id === meId
  let label: string
  if (isSelf) {
    const agent = actor.token_name?.trim()
    label = agent ? `${t('actor.you')} · ${agent} (agent)` : t('actor.you')
  } else {
    label =
      actor.label ||
      personDisplayLabel(t, {
        userId: actor.user_id,
        meId,
        displayName: actor.display_name,
        fallbackLabel,
      })
  }
  return (
    <strong>
      <ActivityUserLink userId={actor.user_id} label={label} />
    </strong>
  )
}

function describe(t: TFunction, event: TaskEvent, payload: Payload | null) {
  const e = (key: string, values: Record<string, string | number> = {}) =>
    t(`activity.event.${key}`, values)
  switch (event.type) {
    case 'created':
      return e('created')
    case 'status_changed': {
      if (!payload?.to) return e('statusChanged')
      const to = statusLabel(String(payload.to))
      const reason = text(payload.reason)
      if (payload.from) {
        return reason
          ? e('statusChangedFromToReason', {
              from: statusLabel(String(payload.from)),
              to,
              reason,
            })
          : e('statusChangedFromTo', { from: statusLabel(String(payload.from)), to })
      }
      return reason ? e('statusChangedToReason', { to, reason }) : e('statusChangedTo', { to })
    }
    case 'updated': {
      const fields = Object.keys(payload ?? {}).map((k) =>
        t(`activity.field.${k}`, { defaultValue: humanize(k).toLowerCase() }),
      )
      return fields.length ? e('updatedFields', { fields: fields.join(', ') }) : e('updated')
    }
    case 'artifact_added': {
      const title = text(payload?.title)
      return title ? e('artifactAdded', { title }) : e('artifactAddedPlain')
    }
    case 'artifact_deleted': {
      const title = text(payload?.title)
      return title ? e('artifactDeleted', { title }) : e('artifactDeletedPlain')
    }
    case 'artifact_updated': {
      const title = text(payload?.title)
      return title ? e('artifactUpdated', { title }) : e('artifactUpdatedPlain')
    }
    case 'linked':
    case 'unlinked':
      // Rendered as chips in EventTimelineItem (per-viewer #N + title).
      return e(`${event.type}Plain`)
    case 'shared':
    case 'unshared':
      // Rendered with user chips + role in EventTimelineItem.
      return e(`${event.type}Plain`)
    case 'claimed': {
      const seconds = leaseSeconds(payload)
      return seconds != null ? e('claimedLease', { seconds }) : e('claimed')
    }
    case 'claim_renewed': {
      const seconds = leaseSeconds(payload)
      return seconds != null ? e('claimRenewedLease', { seconds }) : e('claimRenewed')
    }
    case 'released':
      return e('released')
    case 'claim_failed':
    case 'release_failed':
    case 'heartbeat_failed':
      return payload?.error
        ? e('failed', {
            operation: String(payload.operation ?? humanize(event.type.replace(/_failed$/, ''))),
            error: String(payload.error),
          })
        : humanize(event.type).toLowerCase()
    case 'comment_updated':
      return e('commentUpdated')
    case 'comment_deleted':
      return e('commentDeleted')
    case 'commented': {
      const body = text(payload?.body)
      return body ? e('commented', { body }) : e('commentedPlain')
    }
    default:
      return humanize(event.type).toLowerCase()
  }
}

function CommentTimelineItem({
  comment,
  actor,
  meId,
  taskId,
  contentTaskId,
  artifacts,
  commentsById,
  onChanged,
  readOnly = false,
}: {
  comment: TaskComment
  actor: ActivityActor
  meId: number | undefined
  taskId: string
  contentTaskId?: string
  artifacts: Artifact[]
  commentsById: Map<number, TaskComment>
  onChanged: () => Promise<void>
  readOnly?: boolean
}) {
  const blobTaskId = contentTaskId ?? taskId
  const { t } = useTranslation(['tasks', 'common'])
  const confirm = useConfirm()
  const { busy, error, setError, run } = useAction()
  const [draft, setDraft] = useState<string | null>(null)
  const hasBody = Boolean(comment.body?.trim())
  const permalink = `${window.location.pathname}#${commentAnchorId(comment.id)}`

  function save() {
    if (draft == null || !draft.trim()) return
    void run(async () => {
      await api.updateComment(taskId, comment.id, draft.trim())
      setDraft(null)
      await onChanged()
    }, t('commentUpdateFailed'))
  }

  async function remove() {
    const ok = await confirm({
      title: t('commentDeleteTitle'),
      description: t('commentDeleteConfirm'),
      confirmLabel: t('common:delete'),
      danger: true,
    })
    if (!ok) return
    void run(async () => {
      await api.deleteComment(taskId, comment.id)
      await onChanged()
    }, t('commentDeleteFailed'))
  }

  return (
    <li id={commentAnchorId(comment.id)} className="event event-comment">
      <span className="event-dot" aria-hidden="true" />
      <article className="timeline-comment">
        <header className="comment-meta">
          <ActorLink
            actor={actor}
            meId={meId}
            fallbackLabel={comment.author_label || comment.author_display_name}
          />
          <span className="muted small" title={formatDateTime(comment.created_at)}>
            {formatRelative(comment.created_at)}
            {comment.updated_at !== comment.created_at ? ` · ${t('commentEdited')}` : ''}
          </span>
          <span className="comment-meta-actions">
            <a
              className="icon-btn comment-permalink"
              href={permalink}
              title={t('commentPermalink')}
              aria-label={t('commentPermalink')}
              onClick={(e) => {
                e.preventDefault()
                window.history.replaceState(null, '', permalink)
                highlightComment(comment.id)
              }}
            >
              <Icon name="link" size={14} />
            </a>
            {!readOnly && comment.can_edit && draft == null && (
              <Menu
                label={t('commentActions')}
                className="comment-menu"
                items={[
                  { label: t('commentEdit'), onSelect: () => setDraft(comment.body), disabled: busy },
                  {
                    label: t('commentDelete'),
                    icon: 'trash',
                    danger: true,
                    disabled: busy,
                    onSelect: () => void remove(),
                  },
                ]}
              />
            )}
          </span>
        </header>
        {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}
        {draft != null ? (
          <form
            className="comment-edit"
            onSubmit={(e) => {
              e.preventDefault()
              save()
            }}
          >
            <textarea
              {...userBidiAttrs(draft)}
              aria-label={t('commentEdit')}
              rows={Math.min(12, Math.max(3, draft.split('\n').length + 1))}
              value={draft}
              disabled={busy}
              autoFocus
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') setDraft(null)
                if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) save()
              }}
            />
            <div className="comment-edit-actions">
              <button type="button" className="btn ghost small" disabled={busy} onClick={() => setDraft(null)}>
                {t('commentCancel')}
              </button>
              <button type="submit" className="btn primary small" disabled={busy || !draft.trim()}>
                {t('commentSave')}
              </button>
            </div>
          </form>
        ) : (
          hasBody &&
          ((comment.refs ?? []).length > 0 ? (
            <MarkdownWithRefs
              source={comment.body}
              refs={comment.refs}
              className="comment-body"
              renderRef={(ref, key) => (
                <CommentRefChip
                  key={key}
                  taskId={blobTaskId}
                  commentRef={ref}
                  artifacts={artifacts}
                  commentsById={commentsById}
                />
              )}
            />
          ) : (
            <MarkdownView source={comment.body} className="comment-body" />
          ))
        )}
        {(comment.attachments?.length ?? 0) > 0 && (
          <CommentAttachmentList
            taskId={blobTaskId}
            attachments={comment.attachments ?? []}
          />
        )}
      </article>
    </li>
  )
}

function describeLinkEvent(
  t: TFunction,
  event: TaskEvent,
  payload: Payload | null,
  pageTaskId: string,
  lookups: Map<string, TaskRefLookup>,
): ReactNode {
  const { from, to, kind: rawKind } = linkEventTaskIds(payload)
  if (!from || !to) return t(`activity.event.${event.type}Plain`)
  const raw = rawKind ?? 'related'
  const kind = t(`activity.event.linkKind.${raw}`, {
    defaultValue: humanize(raw).toLowerCase(),
  })
  return (
    <Trans
      t={t}
      i18nKey={`activity.event.${event.type}`}
      values={{ kind }}
      components={{
        from: <ActivityTaskChip pageTaskId={pageTaskId} publicId={from} lookup={lookups.get(from)} />,
        to: <ActivityTaskChip pageTaskId={pageTaskId} publicId={to} lookup={lookups.get(to)} />,
      }}
    />
  )
}

function describeShareEvent(
  t: TFunction,
  event: TaskEvent,
  payload: Payload | null,
  meId: number | undefined,
): ReactNode {
  const userId = intId(payload?.user_id)
  if (userId == null) return t(`activity.event.${event.type}Plain`)
  const label = personDisplayLabel(t, {
    userId,
    meId,
    displayName: text(payload?.display_name),
    nickname: text(payload?.nickname),
  })
  const role = shareRoleLabel(t, text(payload?.role))
  const i18nKey =
    event.type === 'shared'
      ? role
        ? 'activity.event.shared'
        : 'activity.event.sharedNoRole'
      : 'activity.event.unshared'
  return (
    <Trans
      t={t}
      i18nKey={i18nKey}
      values={role ? { role } : undefined}
      components={{
        user: <ActivityUserLink userId={userId} label={label} chip />,
      }}
    />
  )
}

function EventTimelineItem({
  item,
  taskId,
  taskLookups,
  meId,
}: {
  item: ActivityItem
  taskId: string
  taskLookups: Map<string, TaskRefLookup>
  meId: number | undefined
}) {
  const { t } = useTranslation(['detail', 'tasks'])
  const event = item.event
  if (!event) return null
  const payload = parsePayload(event.payload_json)
  const body =
    event.type === 'linked' || event.type === 'unlinked'
      ? describeLinkEvent(t, event, payload, taskId, taskLookups)
      : event.type === 'shared' || event.type === 'unshared'
        ? describeShareEvent(t, event, payload, meId)
        : describe(t, event, payload)
  return (
    <li className={`event event-${event.type}`}>
      <span className="event-dot" aria-hidden="true" />
      <div className="event-body">
        <p>
          <ActorLink actor={item.actor} meId={meId} /> {body}
          <span className="muted small" title={formatDateTime(event.created_at)}>
            {' · '}
            {formatRelative(event.created_at)}
          </span>
        </p>
      </div>
    </li>
  )
}

type Props = {
  taskId: string
  artifacts?: Artifact[]
  /** Known tasks (from list) so link events can show viewer #N + title without extra fetches. */
  tasksById?: Map<string, Task>
  refreshKey?: number
  onCommentsChanged: () => Promise<void>
  /** Guest / external share: no comment edits; optional alternate feed loader. */
  readOnly?: boolean
  loadFeed?: (order: 'asc' | 'desc') => Promise<ActivityFeed>
  /** Scope for artifact blob previews (e.g. `public:<token>`). */
  contentTaskId?: string
  /** Element id for in-page jumps / hash targets. */
  id?: string
}

const ORDER_KEY = 'waymark.activityOrder'

function readOrder(): 'asc' | 'desc' {
  try {
    return sessionStorage.getItem(ORDER_KEY) === 'asc' ? 'asc' : 'desc'
  } catch {
    return 'desc'
  }
}

function writeOrder(order: 'asc' | 'desc') {
  try {
    sessionStorage.setItem(ORDER_KEY, order)
  } catch {
    /* ignore */
  }
}

/** Page-flow timeline: each activity is a row; comments render as comment cards. */
export function ActivitySection({
  taskId,
  artifacts = [],
  tasksById,
  refreshKey = 0,
  onCommentsChanged,
  readOnly = false,
  loadFeed,
  contentTaskId,
  id,
}: Props) {
  const { t } = useTranslation('detail')
  const { status } = useAuth()
  const meId = status?.user?.id
  const [order, setOrder] = useState<'asc' | 'desc'>(readOrder)
  const [showAll, setShowAll] = useState(false)
  /** null = not yet loaded for this task (show skeleton; avoid empty flash). */
  const [items, setItems] = useState<ActivityItem[] | null>(null)
  const [fetchedLookups, setFetchedLookups] = useState<Map<string, TaskRefLookup>>(
    () => new Map(),
  )
  const { busy, error, setError, run } = useAction()
  const loadGen = useRef(0)
  const blobScope = contentTaskId ?? taskId

  const reload = useCallback(() => {
    const gen = ++loadGen.current
    void run(async () => {
      const feed = loadFeed
        ? await loadFeed(order)
        : await api.listActivity(taskId, order)
      if (gen !== loadGen.current) return
      setItems(feed.items)
    }, t('activity.loadFailed'))
  }, [loadFeed, order, run, t, taskId])

  useEffect(() => {
    loadGen.current += 1
    setShowAll(false)
    setItems(null)
    setFetchedLookups(new Map())
  }, [taskId])

  useEffect(() => {
    reload()
  }, [reload, refreshKey])

  const commentsById = useMemo(() => {
    const map = new Map<number, TaskComment>()
    for (const item of items ?? []) {
      if (item.kind === 'comment' && item.comment) map.set(item.comment.id, item.comment)
    }
    return map
  }, [items])

  const artifactsForRefs = useMemo(() => {
    const byId = new Map<number, Artifact>()
    for (const row of artifacts) byId.set(row.id, row)
    for (const comment of commentsById.values()) {
      for (const att of comment.attachments ?? []) byId.set(att.id, att)
    }
    return [...byId.values()]
  }, [artifacts, commentsById])

  const linkTaskIds = useMemo(() => {
    const ids = new Set<string>()
    for (const item of items ?? []) {
      if (!item.event || (item.event.type !== 'linked' && item.event.type !== 'unlinked')) continue
      const { from, to } = linkEventTaskIds(parsePayload(item.event.payload_json))
      if (from) ids.add(from)
      if (to) ids.add(to)
    }
    return [...ids].sort()
  }, [items])

  const linkTaskIdsKey = linkTaskIds.join(',')

  useEffect(() => {
    const missing = linkTaskIds.filter((id) => !tasksById?.has(id) && !fetchedLookups.has(id))
    if (missing.length === 0) return
    if (readOnly) {
      setFetchedLookups((prev) => {
        const next = new Map(prev)
        for (const id of missing) {
          if (!next.has(id)) next.set(id, { status: 'private' })
        }
        return next
      })
      return
    }
    let cancelled = false
    void (async () => {
      const rows = await mapPool(missing, 4, async (id) => {
        try {
          const detail = await api.getTask(id)
          const summary: TaskSummary = {
            id: detail.task.id,
            number: detail.task.number,
            title: detail.task.title,
          }
          return [id, { status: 'ok', summary } as TaskRefLookup] as const
        } catch {
          // Authz returns 404 for unshared tasks; treat as Slack-style private.
          return [id, { status: 'private' } as TaskRefLookup] as const
        }
      })
      if (cancelled) return
      setFetchedLookups((prev) => {
        const next = new Map(prev)
        for (const [id, lookup] of rows) {
          if (!next.has(id)) next.set(id, lookup)
        }
        return next
      })
    })()
    return () => {
      cancelled = true
    }
    // fetchedLookups intentionally omitted: we only kick off for newly missing ids.
    // eslint-disable-next-line react-hooks/exhaustive-deps -- linkTaskIdsKey + tasksById drive refetch
  }, [linkTaskIdsKey, tasksById, readOnly])

  const taskLookups = useMemo(() => {
    const map = new Map<string, TaskRefLookup>()
    for (const id of linkTaskIds) {
      const known = tasksById?.get(id)
      if (known) {
        map.set(id, {
          status: 'ok',
          summary: { id: known.id, number: known.number, title: known.title },
        })
        continue
      }
      const fetched = fetchedLookups.get(id)
      if (fetched) map.set(id, fetched)
    }
    return map
  }, [fetchedLookups, linkTaskIds, tasksById])

  const visibleItems = useMemo(() => {
    if (items == null) return []
    return showAll ? items : items.filter(isPrimaryActivityItem)
  }, [items, showAll])
  const hiddenCount = items == null ? 0 : items.length - visibleItems.length

  useHashHighlight(`${taskId}:${visibleItems.length}:${items?.length ?? 0}`)

  function toggleOrder() {
    setOrder((prev) => {
      const next = prev === 'desc' ? 'asc' : 'desc'
      writeOrder(next)
      return next
    })
  }

  function toggleShowAll() {
    setShowAll((prev) => !prev)
  }

  return (
    <section
      id={id}
      className="activity-timeline-block"
      aria-labelledby="activity-heading"
    >
      <header className="activity-timeline-header">
        <h2 id="activity-heading">
          <Icon name="activity" />
          {t('activity.title')}
          {visibleItems.length > 0 && <span className="count">{visibleItems.length}</span>}
        </h2>
        <div className="activity-timeline-actions">
          {(hiddenCount > 0 || showAll) && (
            <button
              type="button"
              className={showAll ? 'btn ghost small active' : 'btn ghost small'}
              aria-pressed={showAll}
              title={showAll ? t('activity.showImportant') : t('activity.showAll')}
              disabled={busy}
              onClick={toggleShowAll}
            >
              {showAll
                ? t('activity.showImportant')
                : t('activity.showAllHidden', { count: hiddenCount })}
            </button>
          )}
          <button
            type="button"
            className="btn ghost small"
            aria-label={
              order === 'desc' ? t('activity.sortOldest') : t('activity.sortNewest')
            }
            title={order === 'desc' ? t('activity.sortOldest') : t('activity.sortNewest')}
            disabled={busy}
            onClick={toggleOrder}
          >
            <Icon name="activity" size={14} />
            {order === 'desc' ? t('activity.newestFirst') : t('activity.oldestFirst')}
          </button>
        </div>
      </header>

      {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}
      {items == null ? (
        !error && <ActivitySkeleton rows={4} />
      ) : items.length === 0 ? (
        <p className="muted small activity-empty">{t('activity.empty')}</p>
      ) : visibleItems.length === 0 ? (
        <p className="muted small activity-empty">
          {t('activity.emptyFiltered')}{' '}
          <button type="button" className="btn ghost small" onClick={toggleShowAll}>
            {t('activity.showAll')}
          </button>
        </p>
      ) : (
        <ol className="timeline activity-timeline">
          {visibleItems.map((item) =>
            item.kind === 'comment' && item.comment ? (
              <CommentTimelineItem
                key={item.id}
                taskId={taskId}
                contentTaskId={blobScope}
                comment={item.comment}
                actor={item.actor}
                meId={meId}
                artifacts={artifactsForRefs}
                commentsById={commentsById}
                onChanged={onCommentsChanged}
                readOnly={readOnly}
              />
            ) : (
              <EventTimelineItem
                key={item.id}
                item={item}
                taskId={taskId}
                taskLookups={taskLookups}
                meId={meId}
              />
            ),
          )}
        </ol>
      )}
    </section>
  )
}
