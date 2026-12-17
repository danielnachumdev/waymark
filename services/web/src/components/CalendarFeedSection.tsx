import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { api, type CalendarFeed, type CalendarFeedCreated } from '../api'
import { useConfirm } from '../lib/dialogs'
import { formatDateTime } from '../lib/format'
import { useToast } from '../lib/toast'
import { useAction } from '../lib/useAction'
import { Alert } from './Feedback'
import { Icon } from './Icon'
import { SecretReveal } from './SecretReveal'
import { Section } from './Section'
import { Skeleton } from './Skeleton'
import './CalendarFeedSection.css'

export function calendarFeedUrl(token: string): string {
  return `${window.location.origin}/api/public/calendar/${token}.ics`
}

function fromLocalInput(value: string): string | null {
  const trimmed = value.trim()
  if (!trimmed) return null
  const d = new Date(trimmed)
  if (Number.isNaN(d.getTime())) return null
  return d.toISOString()
}

type Props = {
  id?: string
  collapsible?: boolean
  defaultCollapsed?: boolean
  collapsed?: boolean
  onCollapsedChange?: (collapsed: boolean) => void
}

export function CalendarFeedSection({
  id,
  collapsible = false,
  defaultCollapsed = false,
  collapsed,
  onCollapsedChange,
}: Props = {}) {
  const { t } = useTranslation(['auth', 'common'])
  const toast = useToast()
  const confirm = useConfirm()
  const { busy, error, setError, run } = useAction()
  const [rows, setRows] = useState<CalendarFeed[] | null>(null)
  const [name, setName] = useState('calendar')
  const [redacted, setRedacted] = useState(false)
  const [expires, setExpires] = useState('')
  const [revealed, setRevealed] = useState<CalendarFeedCreated | null>(null)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editName, setEditName] = useState('')

  async function reload() {
    setRows(await api.listCalendarFeeds())
  }

  useEffect(() => {
    void run(async () => {
      await reload()
    }, t('auth:calendarFeedLoadFailed'))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- load once
  }, [])

  function onCreate(e: FormEvent) {
    e.preventDefault()
    const trimmed = name.trim()
    if (!trimmed) return
    void run(async () => {
      const created = await api.createCalendarFeed({
        name: trimmed,
        redacted,
        expires_at: fromLocalInput(expires),
      })
      setName('calendar')
      setRedacted(false)
      setExpires('')
      setRevealed(created)
      toast(t('auth:calendarFeedCreated'))
      await reload()
    }, t('auth:calendarFeedCreateFailed'))
  }

  function startEdit(row: CalendarFeed) {
    setEditingId(row.id)
    setEditName(row.name)
  }

  function onSaveEdit(e: FormEvent) {
    e.preventDefault()
    if (editingId == null) return
    const trimmed = editName.trim()
    if (!trimmed) return
    void run(async () => {
      await api.updateCalendarFeed(editingId, { name: trimmed })
      setEditingId(null)
      toast(t('auth:calendarFeedUpdated'))
      await reload()
    }, t('auth:calendarFeedUpdateFailed'))
  }

  function onRevoke(row: CalendarFeed) {
    void run(async () => {
      const ok = await confirm({
        title: t('auth:calendarFeedRevokeTitle'),
        description: t('auth:calendarFeedRevokeBody', { name: row.name }),
        confirmLabel: t('common:revoke'),
        danger: true,
      })
      if (!ok) return
      await api.revokeCalendarFeed(row.id)
      if (revealed?.id === row.id) setRevealed(null)
      toast(t('auth:calendarFeedRevoked'))
      await reload()
    }, t('auth:calendarFeedRevokeFailed'))
  }

  const feedMeta =
    rows == null
      ? t('common:loadingEllipsis')
      : rows.length === 0
        ? t('auth:calendarFeedEmptyShort')
        : t('auth:calendarFeedStatus', { count: rows.length })

  return (
    <Section
      id={id}
      icon="calendar"
      title={t('auth:calendarFeed')}
      meta={collapsible ? feedMeta : undefined}
      collapsible={collapsible}
      defaultCollapsed={defaultCollapsed}
      collapsed={collapsed}
      onCollapsedChange={onCollapsedChange}
    >
      <div className="stack calendar-feed-section">
        <p className="muted small">{t('auth:calendarFeedLead')}</p>
        {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}

        {revealed && (
          <div className="calendar-feed-reveal">
            <SecretReveal
              icon="calendar"
              title={t('auth:calendarFeedUrlTitle')}
              secret={calendarFeedUrl(revealed.token)}
              onDismiss={() => setRevealed(null)}
            >
              {revealed.redacted
                ? t('auth:calendarFeedRedactedUrlHint')
                : t('auth:calendarFeedUrlHint')}
            </SecretReveal>
          </div>
        )}

        <form className="calendar-feed-create" onSubmit={onCreate}>
          <div className="calendar-feed-create-row">
            <label className="field">
              <span>{t('auth:calendarFeedName')}</span>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={t('auth:calendarFeedNamePlaceholder')}
                maxLength={120}
                required
              />
            </label>
            <label className="field">
              <span>{t('auth:calendarFeedExpires')}</span>
              <input
                type="datetime-local"
                value={expires}
                onChange={(e) => setExpires(e.target.value)}
              />
            </label>
            <label className="calendar-feed-checkbox">
              <input
                type="checkbox"
                checked={redacted}
                onChange={(e) => setRedacted(e.target.checked)}
              />
              {t('auth:calendarFeedRedacted')}
            </label>
            <button
              type="submit"
              className="btn primary"
              disabled={busy || !name.trim()}
            >
              <Icon name="calendar" />
              {t('auth:calendarFeedCreate')}
            </button>
          </div>
        </form>

        {rows == null ? (
          <Skeleton rows={2} />
        ) : rows.length === 0 ? (
          <p className="muted small">{t('auth:calendarFeedEmpty')}</p>
        ) : (
          <ul className="calendar-feed-list">
            {rows.map((row) => {
              const editing = editingId === row.id
              return (
                <li key={row.id}>
                  {editing ? (
                    <form className="calendar-feed-edit" onSubmit={onSaveEdit}>
                      <input
                        value={editName}
                        onChange={(e) => setEditName(e.target.value)}
                        maxLength={120}
                        required
                      />
                      <div className="row-actions">
                        <button
                          type="submit"
                          className="btn small primary"
                          disabled={busy}
                        >
                          {t('common:save')}
                        </button>
                        <button
                          type="button"
                          className="btn small ghost"
                          onClick={() => setEditingId(null)}
                        >
                          {t('common:cancel')}
                        </button>
                      </div>
                    </form>
                  ) : (
                    <>
                      <div className="calendar-feed-row-main">
                        <strong>{row.name}</strong>
                        <span className="tag">
                          {row.redacted
                            ? t('auth:calendarFeedModeRedacted')
                            : t('auth:calendarFeedModeFull')}
                        </span>
                      </div>
                      <p className="muted small">
                        {row.expires_at
                          ? t('auth:calendarFeedExpiresAt', {
                              when: formatDateTime(row.expires_at),
                            })
                          : t('auth:calendarFeedNeverExpires')}
                        {row.last_accessed_at
                          ? ` · ${t('auth:calendarFeedLastAccessed', {
                              when: formatDateTime(row.last_accessed_at),
                            })}`
                          : null}
                      </p>
                      <div className="row-actions">
                        <button
                          type="button"
                          className="btn ghost small"
                          disabled={busy}
                          onClick={() => startEdit(row)}
                        >
                          {t('common:edit')}
                        </button>
                        <button
                          type="button"
                          className="btn ghost small danger"
                          disabled={busy}
                          onClick={() => onRevoke(row)}
                        >
                          {t('common:revoke')}
                        </button>
                      </div>
                    </>
                  )}
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </Section>
  )
}
