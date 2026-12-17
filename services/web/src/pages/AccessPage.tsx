import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import {
  api,
  type AdminAssignment,
  type AdminPermission,
  type AdminRole,
  type AdminUser,
} from '../api'
import { Alert, EmptyState } from '../components/Feedback'
import { Skeleton } from '../components/Skeleton'
import { Icon } from '../components/Icon'
import { ListRow } from '../components/ListRow'
import { PageHeader } from '../components/PageHeader'
import { Section } from '../components/Section'
import { SecretReveal } from '../components/SecretReveal'
import { useConfirm } from '../lib/dialogs'
import { formatDateTime } from '../lib/format'
import { useToast } from '../lib/toast'
import { useAction } from '../lib/useAction'
import './AccessPage.css'

type Props = {
  canAdmin?: boolean
}

export function AccessPage({ canAdmin = false }: Props) {
  const { t } = useTranslation(['integrations', 'common'])
  const confirm = useConfirm()
  const toast = useToast()
  const { busy, error, setError, run } = useAction()
  const [users, setUsers] = useState<AdminUser[] | null>(null)
  const [roles, setRoles] = useState<AdminRole[] | null>(null)
  const [permissions, setPermissions] = useState<AdminPermission[]>([])
  const [assignments, setAssignments] = useState<AdminAssignment[] | null>(null)

  const [email, setEmail] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [password, setPassword] = useState('')
  const [createRoleId, setCreateRoleId] = useState('')

  const [roleName, setRoleName] = useState('')
  const [roleDescription, setRoleDescription] = useState('')
  const [roleCodes, setRoleCodes] = useState<string[]>(['tasks:read'])
  const [editingRoleId, setEditingRoleId] = useState<number | null>(null)
  const [editCodes, setEditCodes] = useState<string[]>([])

  const [assignUserId, setAssignUserId] = useState('')
  const [assignRoleId, setAssignRoleId] = useState('')
  const [resetPath, setResetPath] = useState<string | null>(null)

  const load = useCallback(async () => {
    if (!canAdmin) {
      setUsers([])
      setRoles([])
      setAssignments([])
      return
    }
    const [userRows, roleRows, permRows, assignmentRows] = await Promise.all([
      api.listAdminUsers(),
      api.listAdminRoles(),
      api.listAdminPermissions(),
      api.listAdminAssignments(),
    ])
    setUsers(userRows)
    setRoles(roleRows)
    setPermissions(permRows)
    setAssignments(assignmentRows)
  }, [canAdmin])

  useEffect(() => {
    load().catch((err: Error) => setError(err.message || t('access.loadFailed')))
  }, [load, setError, t])

  function onCreateUser(event: FormEvent) {
    event.preventDefault()
    void run(async () => {
      await api.createAdminUser({
        email: email.trim(),
        display_name: displayName.trim(),
        password,
        role_id: createRoleId === '' ? null : Number(createRoleId),
      })
      setEmail('')
      setDisplayName('')
      setPassword('')
      setCreateRoleId('')
      toast(t('access.userCreated'))
      await load()
    }, t('access.userCreateFailed'))
  }

  function onCreateRole(event: FormEvent) {
    event.preventDefault()
    void run(async () => {
      await api.createAdminRole({
        name: roleName.trim(),
        description: roleDescription.trim(),
        permission_codes: roleCodes,
      })
      setRoleName('')
      setRoleDescription('')
      setRoleCodes(['tasks:read'])
      toast(t('access.roleCreated'))
      await load()
    }, t('access.roleCreateFailed'))
  }

  function onAssign(event: FormEvent) {
    event.preventDefault()
    if (!assignUserId || !assignRoleId) return
    void run(async () => {
      await api.createAdminAssignment({
        user_id: Number(assignUserId),
        role_id: Number(assignRoleId),
      })
      setAssignUserId('')
      setAssignRoleId('')
      toast(t('access.assignmentCreated'))
      await load()
    }, t('access.assignmentCreateFailed'))
  }

  async function onSaveUser(user: AdminUser, nextName: string) {
    const trimmed = nextName.trim()
    if (!trimmed || trimmed === user.display_name) return
    void run(async () => {
      await api.patchAdminUser(user.id, { display_name: trimmed })
      toast(t('access.userUpdated'))
      await load()
    }, t('access.userUpdateFailed'))
  }

  function onResetPassword(user: AdminUser) {
    setResetPath(null)
    void run(async () => {
      const created = await api.createPasswordReset(user.id)
      setResetPath(created.reset_path)
    }, t('access.resetCreateFailed'))
  }

  async function onSaveRole() {
    if (editingRoleId == null) return
    void run(async () => {
      await api.patchAdminRole(editingRoleId, { permission_codes: editCodes })
      setEditingRoleId(null)
      toast(t('access.roleUpdated'))
      await load()
    }, t('access.roleUpdateFailed'))
  }

  async function onDeleteRole(role: AdminRole) {
    const ok = await confirm({
      title: t('access.deleteRoleTitle'),
      description: t('access.deleteRoleBody', { name: role.name }),
      confirmLabel: t('common:delete'),
      danger: true,
    })
    if (!ok) return
    void run(async () => {
      await api.deleteAdminRole(role.id)
      toast(t('access.roleDeleted', { name: role.name }))
      await load()
    }, t('access.roleDeleteFailed'))
  }

  async function onRevoke(row: AdminAssignment) {
    const ok = await confirm({
      title: t('access.revokeAssignmentTitle'),
      description: t('access.revokeAssignmentBody', {
        name: row.user_display_name,
        role: row.role_name,
      }),
      confirmLabel: t('common:remove'),
      danger: true,
    })
    if (!ok) return
    void run(async () => {
      await api.revokeAdminAssignment(row.id)
      toast(t('access.assignmentRevoked'))
      await load()
    }, t('access.assignmentRevokeFailed'))
  }

  const ready = users != null && roles != null && assignments != null

  return (
    <main className="page narrow">
      <PageHeader title={t('access.title')} subtitle={t('access.subtitle')} />
      {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}
      {!canAdmin && <Alert tone="info">{t('access.ownerOnlyHint')}</Alert>}

      {!canAdmin ? null : !ready ? (
        <Skeleton rows={6} />
      ) : (
        <>
          <Section icon="users" title={t('access.usersTitle')} count={users.length}>
            {resetPath && (
              <SecretReveal
                icon="key"
                title={t('access.resetRevealTitle')}
                secret={`${window.location.origin}${resetPath}`}
                onDismiss={() => setResetPath(null)}
              >
                {t('access.resetRevealHint')}
              </SecretReveal>
            )}
            <form className="stack access-form" onSubmit={onCreateUser}>
              <label className="field">
                <span>{t('access.email')}</span>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </label>
              <label className="field">
                <span>{t('access.displayName')}</span>
                <input
                  type="text"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  required
                />
              </label>
              <label className="field">
                <span>{t('access.password')}</span>
                <input
                  type="password"
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  minLength={12}
                  required
                />
              </label>
              <label className="field">
                <span>{t('access.initialRole')}</span>
                <select
                  value={createRoleId}
                  onChange={(e) => setCreateRoleId(e.target.value)}
                >
                  <option value="">{t('access.defaultMemberRole')}</option>
                  {roles.map((role) => (
                    <option key={role.id} value={role.id}>
                      {role.name}
                    </option>
                  ))}
                </select>
              </label>
              <div className="actions end">
                <button type="submit" className="btn primary" disabled={busy}>
                  <Icon name="userPlus" />
                  {t('access.createUser')}
                </button>
              </div>
            </form>
            <ul className="card list">
              {users.map((user) => (
                <UserRow
                  key={user.id}
                  user={user}
                  busy={busy}
                  onSave={onSaveUser}
                  onResetPassword={onResetPassword}
                />
              ))}
            </ul>
          </Section>

          <Section icon="sliders" title={t('access.rolesTitle')} count={roles.length}>
            <form className="stack access-form" onSubmit={onCreateRole}>
              <label className="field">
                <span>{t('access.roleName')}</span>
                <input
                  type="text"
                  value={roleName}
                  onChange={(e) => setRoleName(e.target.value)}
                  placeholder={t('access.roleNamePlaceholder')}
                  required
                />
              </label>
              <label className="field">
                <span>{t('access.roleDescription')}</span>
                <input
                  type="text"
                  value={roleDescription}
                  onChange={(e) => setRoleDescription(e.target.value)}
                />
              </label>
              <fieldset className="field">
                <legend>{t('access.permissions')}</legend>
                <PermissionChecks
                  permissions={permissions}
                  selected={roleCodes}
                  onChange={setRoleCodes}
                />
              </fieldset>
              <div className="actions end">
                <button type="submit" className="btn primary" disabled={busy}>
                  {t('access.createRole')}
                </button>
              </div>
            </form>
            <ul className="card list">
              {roles.map((role) => (
                <ListRow
                  key={role.id}
                  icon="sliders"
                  title={role.name}
                  subtitle={role.description || t('common:emDash')}
                  meta={[
                    role.is_system ? t('access.systemRole') : t('access.customRole'),
                    t('access.permissionCount', { count: role.permission_codes.length }),
                    t('access.assignmentCount', {
                      count: role.global_assignment_count + role.task_assignment_count,
                    }),
                  ]}
                  trailing={
                    role.is_system ? null : (
                      <>
                        <button
                          type="button"
                          className="btn ghost"
                          disabled={busy}
                          onClick={() => {
                            setEditingRoleId(role.id)
                            setEditCodes(role.permission_codes)
                          }}
                        >
                          {t('common:edit')}
                        </button>
                        <button
                          type="button"
                          className="btn ghost"
                          disabled={busy}
                          onClick={() => void onDeleteRole(role)}
                        >
                          {t('common:delete')}
                        </button>
                      </>
                    )
                  }
                  detail={
                    editingRoleId === role.id ? (
                      <div className="stack">
                        <PermissionChecks
                          permissions={permissions}
                          selected={editCodes}
                          onChange={setEditCodes}
                        />
                        <div className="actions end">
                          <button
                            type="button"
                            className="btn ghost"
                            onClick={() => setEditingRoleId(null)}
                          >
                            {t('common:cancel')}
                          </button>
                          <button
                            type="button"
                            className="btn primary"
                            disabled={busy}
                            onClick={() => void onSaveRole()}
                          >
                            {t('common:save')}
                          </button>
                        </div>
                      </div>
                    ) : (
                      <p className="muted small">{role.permission_codes.join(', ')}</p>
                    )
                  }
                />
              ))}
            </ul>
          </Section>

          <Section
            icon="key"
            title={t('access.assignmentsTitle')}
            count={assignments.length}
          >
            <p className="muted small">{t('access.assignmentsHint')}</p>
            <form className="stack access-form" onSubmit={onAssign}>
              <label className="field">
                <span>{t('access.user')}</span>
                <select
                  value={assignUserId}
                  onChange={(e) => setAssignUserId(e.target.value)}
                  required
                >
                  <option value="">{t('access.pickUser')}</option>
                  {users.map((user) => (
                    <option key={user.id} value={user.id}>
                      {user.display_name}
                      {user.email ? ` (${user.email})` : ''}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>{t('access.role')}</span>
                <select
                  value={assignRoleId}
                  onChange={(e) => setAssignRoleId(e.target.value)}
                  required
                >
                  <option value="">{t('access.pickRole')}</option>
                  {roles.map((role) => (
                    <option key={role.id} value={role.id}>
                      {role.name}
                    </option>
                  ))}
                </select>
              </label>
              <div className="actions end">
                <button type="submit" className="btn primary" disabled={busy}>
                  {t('access.assignRole')}
                </button>
              </div>
            </form>
            {assignments.length === 0 ? (
              <EmptyState icon="users" title={t('access.emptyAssignments')} />
            ) : (
              <ul className="card list">
                {assignments.map((row) => (
                  <ListRow
                    key={row.id}
                    icon={row.scope_type === 'task' ? 'tasks' : 'users'}
                    title={`${row.user_display_name} · ${row.role_name}`}
                    subtitle={
                      row.scope_type === 'task'
                        ? t('access.taskScope', {
                            number: row.task_number ?? '—',
                            title: row.task_title ?? row.scope_task_id ?? '',
                          })
                        : t('access.globalScope')
                    }
                    meta={[formatDateTime(row.created_at)]}
                    trailing={
                      row.scope_type === 'global' ? (
                        <button
                          type="button"
                          className="btn ghost"
                          disabled={busy}
                          onClick={() => void onRevoke(row)}
                        >
                          {t('common:remove')}
                        </button>
                      ) : null
                    }
                  />
                ))}
              </ul>
            )}
          </Section>
        </>
      )}
    </main>
  )
}

function PermissionChecks({
  permissions,
  selected,
  onChange,
}: {
  permissions: AdminPermission[]
  selected: string[]
  onChange: (codes: string[]) => void
}) {
  function toggle(code: string) {
    if (selected.includes(code)) onChange(selected.filter((item) => item !== code))
    else onChange([...selected, code])
  }
  return (
    <div className="permission-grid">
      {permissions.map((permission) => (
        <label key={permission.code} className="check-field">
          <input
            type="checkbox"
            checked={selected.includes(permission.code)}
            onChange={() => toggle(permission.code)}
          />
          <span>
            <strong>{permission.code}</strong>
            <span className="muted small block">{permission.description}</span>
          </span>
        </label>
      ))}
    </div>
  )
}

function UserRow({
  user,
  busy,
  onSave,
  onResetPassword,
}: {
  user: AdminUser
  busy: boolean
  onSave: (user: AdminUser, name: string) => void
  onResetPassword: (user: AdminUser) => void
}) {
  const { t } = useTranslation(['integrations', 'common'])
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(user.display_name)
  return (
    <ListRow
      icon="user"
      title={user.display_name}
      subtitle={user.email ?? t('common:emDash')}
      meta={[
        user.global_roles.map((role) => role.role_name).join(', ') || t('access.noGlobalRole'),
        formatDateTime(user.created_at),
      ]}
      trailing={
        <div className="actions">
          <button
            type="button"
            className="btn ghost"
            disabled={busy}
            onClick={() => onResetPassword(user)}
          >
            <Icon name="key" />
            {t('access.resetPassword')}
          </button>
          <button
            type="button"
            className="btn ghost"
            disabled={busy}
            onClick={() => {
              setDraft(user.display_name)
              setEditing((value) => !value)
            }}
          >
            {t('common:edit')}
          </button>
        </div>
      }
      detail={
        editing ? (
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault()
              onSave(user, draft)
              setEditing(false)
            }}
          >
            <label className="field">
              <span>{t('access.displayName')}</span>
              <input
                type="text"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
              />
            </label>
            <div className="actions end">
              <button type="button" className="btn ghost" onClick={() => setEditing(false)}>
                {t('common:cancel')}
              </button>
              <button type="submit" className="btn primary" disabled={busy}>
                {t('common:save')}
              </button>
            </div>
          </form>
        ) : null
      }
    />
  )
}
