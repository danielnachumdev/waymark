import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { api, type Collaborator, type CollaboratorRequest } from '../api'
import { Alert, EmptyState } from '../components/Feedback'
import { Skeleton } from '../components/Skeleton'
import { Icon } from '../components/Icon'
import { ListRow } from '../components/ListRow'
import { PageHeader } from '../components/PageHeader'
import { SectionHeading } from '../components/SectionHeading'
import { initials } from '../lib/format'
import { useConfirm } from '../lib/dialogs'
import { useToast } from '../lib/toast'
import { InvitesSection } from './InvitesSection'
import './CollaboratorsPage.css'

type Props = {
  canMint?: boolean
}

export function CollaboratorsPage({ canMint = false }: Props) {
  const { t } = useTranslation(['integrations', 'common'])
  const confirm = useConfirm()
  const toast = useToast()
  const [collaborators, setCollaborators] = useState<Collaborator[] | null>(null)
  const [requests, setRequests] = useState<CollaboratorRequest[] | null>(null)
  const [query, setQuery] = useState('')
  const [requestEmail, setRequestEmail] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [draft, setDraft] = useState('')
  const [savingId, setSavingId] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)

  const loadCollaborators = useCallback(async (q: string) => {
    setCollaborators(await api.listCollaborators(q))
  }, [])

  const loadRequests = useCallback(async () => {
    setRequests(await api.listCollaboratorRequests())
  }, [])

  useEffect(() => {
    const handle = window.setTimeout(() => {
      loadCollaborators(query).catch((err: Error) => setError(err.message))
    }, 200)
    return () => window.clearTimeout(handle)
  }, [loadCollaborators, query])

  useEffect(() => {
    loadRequests().catch((err: Error) => setError(err.message))
  }, [loadRequests])

  useEffect(() => {
    if (window.location.hash !== '#invites') return
    const node = document.getElementById('invites')
    if (node) node.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [])

  function startEdit(contact: Collaborator) {
    setEditingId(contact.id)
    setDraft(contact.nickname ?? '')
    setError(null)
  }

  function cancelEdit() {
    setEditingId(null)
    setDraft('')
  }

  async function saveNickname(contact: Collaborator, nickname: string | null) {
    setSavingId(contact.id)
    setError(null)
    try {
      const updated = await api.patchCollaboratorNickname(contact.id, nickname)
      setCollaborators(
        (rows) => rows?.map((row) => (row.id === updated.id ? updated : row)) ?? null,
      )
      setEditingId(null)
      setDraft('')
    } catch (err) {
      const raw = err instanceof Error ? err.message.trim() : ''
      const looksRaw =
        !raw ||
        /^HTTP\s*\d+/i.test(raw) ||
        /^request failed$/i.test(raw) ||
        /unprocessable entity/i.test(raw)
      setError(looksRaw ? t('contacts.nicknameSaveFailed') : raw)
    } finally {
      setSavingId(null)
    }
  }

  function onSubmit(event: FormEvent, contact: Collaborator) {
    event.preventDefault()
    const trimmed = draft.trim().replace(/^@+/, '').replace(/\s+/g, ' ')
    void saveNickname(contact, trimmed.length ? trimmed : null)
  }

  async function onRequest(event: FormEvent) {
    event.preventDefault()
    const email = requestEmail.trim()
    if (!email) return
    setBusy(true)
    setError(null)
    try {
      await api.requestCollaborator(email)
      setRequestEmail('')
      await loadRequests()
      toast(t('contacts.requestSentToast'))
    } catch (err) {
      setError(err instanceof Error ? err.message : t('contacts.requestFailed'))
    } finally {
      setBusy(false)
    }
  }

  async function onAccept(req: CollaboratorRequest) {
    setBusy(true)
    setError(null)
    try {
      await api.acceptCollaboratorRequest(req.id)
      await Promise.all([loadRequests(), loadCollaborators(query)])
      toast(t('contacts.acceptedToast'))
    } catch (err) {
      setError(err instanceof Error ? err.message : t('contacts.acceptFailed'))
    } finally {
      setBusy(false)
    }
  }

  async function onReject(req: CollaboratorRequest) {
    setBusy(true)
    setError(null)
    try {
      await api.rejectCollaboratorRequest(req.id)
      await loadRequests()
      toast(t('contacts.rejectedToast'))
    } catch (err) {
      setError(err instanceof Error ? err.message : t('contacts.rejectFailed'))
    } finally {
      setBusy(false)
    }
  }

  async function onRemove(contact: Collaborator) {
    const ok = await confirm({
      title: t('contacts.removeTitle'),
      description: t('contacts.removeBody', { name: contact.display_name }),
      confirmLabel: t('contacts.removeConfirm'),
      danger: true,
    })
    if (!ok) return
    setBusy(true)
    setError(null)
    try {
      await api.removeCollaborator(contact.id)
      await loadCollaborators(query)
      toast(t('contacts.removedToast'))
    } catch (err) {
      setError(err instanceof Error ? err.message : t('contacts.removeFailed'))
    } finally {
      setBusy(false)
    }
  }

  const incoming = requests?.filter((r) => r.direction === 'incoming') ?? []
  const outgoing = requests?.filter((r) => r.direction === 'outgoing') ?? []

  return (
    <main className="page narrow">
      <PageHeader title={t('contacts.title')} subtitle={t('contacts.subtitle')} />

      {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}

      <section className="collaborators-directory">
        <SectionHeading title={t('contacts.requestsTitle')} count={requests?.length} />

        <form className="card create-form" onSubmit={onRequest}>
          <label className="field grow">
            <span>{t('contacts.requestEmail')}</span>
            <input
              type="email"
              value={requestEmail}
              onChange={(e) => setRequestEmail(e.target.value)}
              placeholder={t('contacts.requestEmailPlaceholder')}
              maxLength={320}
              required
              disabled={busy}
            />
          </label>
          <button type="submit" className="btn primary" disabled={busy || !requestEmail.trim()}>
            <Icon name="userPlus" />
            {t('contacts.sendRequest')}
          </button>
        </form>

        {requests == null ? (
          <Skeleton rows={2} leading="avatar" />
        ) : incoming.length === 0 && outgoing.length === 0 ? (
          <EmptyState icon="users" title={t('contacts.requestsEmptyTitle')}>
            {t('contacts.requestsEmptyHint')}
          </EmptyState>
        ) : (
          <ul className="card list">
            {incoming.map((req) => (
              <ListRow
                key={`in-${req.id}`}
                leading={
                  <span className="avatar small" aria-hidden="true">
                    {initials(req.display_name)}
                  </span>
                }
                title={req.display_name}
                subtitle={req.email ?? t('contacts.incomingRequest')}
                trailing={
                  <span className="row-actions">
                    <button
                      type="button"
                      className="btn small primary"
                      disabled={busy}
                      onClick={() => void onAccept(req)}
                    >
                      {t('contacts.accept')}
                    </button>
                    <button
                      type="button"
                      className="btn ghost small"
                      disabled={busy}
                      onClick={() => void onReject(req)}
                    >
                      {t('contacts.reject')}
                    </button>
                  </span>
                }
              />
            ))}
            {outgoing.map((req) => (
              <ListRow
                key={`out-${req.id}`}
                leading={
                  <span className="avatar small" aria-hidden="true">
                    {initials(req.display_name)}
                  </span>
                }
                title={req.display_name}
                subtitle={req.email ?? t('contacts.outgoingRequest')}
                trailing={<span className="tag">{t('contacts.pendingTag')}</span>}
              />
            ))}
          </ul>
        )}
      </section>

      <section className="collaborators-directory">
        <SectionHeading title={t('contacts.directoryTitle')} count={collaborators?.length} />

        <label className="search wide">
          <Icon name="search" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t('contacts.searchPlaceholder')}
            aria-label={t('contacts.searchLabel')}
            maxLength={200}
          />
        </label>

        {collaborators == null ? (
          <Skeleton rows={3} leading="avatar" />
        ) : collaborators.length === 0 ? (
          <EmptyState
            icon={query.trim() ? 'search' : 'users'}
            title={t('contacts.emptyTitle')}
          >
            {query.trim() ? t('contacts.emptySearchHint') : t('contacts.emptyHint')}
          </EmptyState>
        ) : (
          <ul className="card list">
            {collaborators.map((contact) => (
              <ListRow
                key={contact.id}
                className="contact-row"
                leading={
                  <span className="avatar small" aria-hidden="true">
                    {initials(contact.display_name)}
                  </span>
                }
                title={contact.display_name}
                subtitle={contact.email}
                trailing={
                  <span className="row-actions">
                    {editingId === contact.id ? (
                      contact.nickname ? (
                        <button
                          type="button"
                          className="btn ghost small"
                          onClick={() => void saveNickname(contact, null)}
                          disabled={savingId === contact.id}
                        >
                          {t('contacts.clearNickname')}
                        </button>
                      ) : null
                    ) : (
                      <button
                        type="button"
                        className="btn ghost small"
                        onClick={() => startEdit(contact)}
                      >
                        {contact.nickname
                          ? t('contacts.editNickname')
                          : t('contacts.setNickname')}
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn ghost small danger"
                      disabled={busy}
                      onClick={() => void onRemove(contact)}
                    >
                      {t('contacts.remove')}
                    </button>
                  </span>
                }
              >
                {editingId === contact.id ? (
                  <form
                    className="contact-nick-form"
                    onSubmit={(event) => onSubmit(event, contact)}
                  >
                    <div className="inline-form contact-nick-form-row">
                      <label className="sr-only" htmlFor={`nick-${contact.id}`}>
                        {t('contacts.nicknameLabel')}
                      </label>
                      <input
                        id={`nick-${contact.id}`}
                        value={draft}
                        onChange={(e) => setDraft(e.target.value)}
                        placeholder={t('contacts.nicknamePlaceholder')}
                        maxLength={32}
                        autoComplete="off"
                        autoFocus
                        disabled={savingId === contact.id}
                        aria-describedby={`nick-hint-${contact.id}`}
                      />
                      <button type="submit" className="btn small" disabled={savingId === contact.id}>
                        {t('common:save')}
                      </button>
                      <button
                        type="button"
                        className="btn ghost small"
                        onClick={cancelEdit}
                        disabled={savingId === contact.id}
                      >
                        {t('common:cancel')}
                      </button>
                    </div>
                    <p id={`nick-hint-${contact.id}`} className="muted small contact-nick-hint">
                      {t('contacts.nicknameHint')}
                    </p>
                  </form>
                ) : contact.nickname ? (
                  <span className="tag nick-tag">
                    {t('contacts.nicknameValue', { nickname: contact.nickname })}
                  </span>
                ) : (
                  <span className="muted small block">{t('contacts.nicknameUnset')}</span>
                )}
              </ListRow>
            ))}
          </ul>
        )}
      </section>

      <InvitesSection canMint={canMint} />
    </main>
  )
}
