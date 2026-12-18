import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, type AdminUsage, type UsageCount } from '../api'
import { Alert, EmptyState } from '../components/Feedback'
import { HBars } from '../components/progress/HBars'
import { SegmentedBar } from '../components/progress/SegmentedBar'
import { Sparkline } from '../components/progress/Sparkline'
import { StatsSkeleton } from '../components/Skeleton'
import { ListRow } from '../components/ListRow'
import { PageHeader } from '../components/PageHeader'
import { Section } from '../components/Section'
import { SectionHeading } from '../components/SectionHeading'
import { StatCard, StatGrid } from '../components/StatCard'
import { formatBytes, formatDateTime, statusLabel } from '../lib/format'
import './UsagePage.css'

type Props = {
  canAdmin?: boolean
}

type WindowDays = 7 | 30

const STATUS_COLORS = [
  'var(--accent)',
  'var(--success)',
  'var(--warning)',
  'var(--danger)',
  'var(--muted)',
]

function bars(rows: UsageCount[], label: (key: string) => string) {
  return rows.map((row, index) => ({
    key: row.key,
    label: label(row.key),
    value: row.count,
    color: STATUS_COLORS[index % STATUS_COLORS.length],
  }))
}

export function UsagePage({ canAdmin = false }: Props) {
  const { t } = useTranslation(['integrations', 'common'])
  const [windowDays, setWindowDays] = useState<WindowDays>(7)
  const [usage, setUsage] = useState<AdminUsage | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (days: WindowDays) => {
    if (!canAdmin) {
      setUsage(null)
      return
    }
    setUsage(await api.getAdminUsage(days))
  }, [canAdmin])

  useEffect(() => {
    setError(null)
    load(windowDays).catch((err: Error) => setError(err.message || t('usage.loadFailed')))
  }, [load, windowDays, t])

  const windowToggle = (
    <div className="segmented" role="radiogroup" aria-label={t('usage.windowLabel')}>
      {([7, 30] as const).map((days) => (
        <button
          key={days}
          type="button"
          role="radio"
          aria-checked={windowDays === days}
          className={windowDays === days ? 'active' : undefined}
          onClick={() => setWindowDays(days)}
        >
          {days === 7 ? t('usage.window7') : t('usage.window30')}
        </button>
      ))}
    </div>
  )

  return (
    <main className="page narrow">
      <PageHeader
        title={t('usage.title')}
        subtitle={t('usage.subtitle')}
        actions={canAdmin ? windowToggle : undefined}
      />
      {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}
      {!canAdmin && <Alert tone="info">{t('usage.ownerOnlyHint')}</Alert>}
      {canAdmin && <Alert tone="info">{t('usage.privacyNote')}</Alert>}

      {!canAdmin ? null : usage == null ? (
        <StatsSkeleton groups={2} perGroup={3} />
      ) : (
        <>
          <SectionHeading title={t('usage.overviewTitle')} />
          <StatGrid>
            <StatCard label={t('usage.users')} value={usage.users_count} />
            <StatCard label={t('usage.tasks')} value={usage.tasks_total} />
            <StatCard label={t('usage.activeTokens')} value={usage.tokens_active} />
            <StatCard
              label={t('usage.apiRequests')}
              value={usage.api_requests_in_window}
            />
            <StatCard
              label={t('usage.mcpCalls')}
              value={usage.mcp_calls_in_window}
            />
            <StatCard
              label={t('usage.completions')}
              value={usage.completions_in_window}
            />
            <StatCard label={t('usage.comments')} value={usage.comments_in_window} />
          </StatGrid>
          <p className="muted small">
            {t('usage.generatedAt', { when: formatDateTime(usage.generated_at) })}
          </p>

          <Section icon="activity" title={t('usage.activityTitle')}>
            <p className="muted small">{t('usage.completionsByDay')}</p>
            <Sparkline
              points={usage.completions_by_day}
              emptyLabel={t('usage.chartEmpty')}
            />
            <p className="muted small">{t('usage.requestsByDay')}</p>
            <Sparkline
              points={usage.requests_by_day}
              emptyLabel={t('usage.chartEmpty')}
            />
            <p className="muted small">{t('usage.mcpCallsByDay')}</p>
            <Sparkline
              points={usage.mcp_calls_by_day}
              emptyLabel={t('usage.chartEmpty')}
            />
            <p className="muted small">{t('usage.actorMix')}</p>
            <SegmentedBar
              segments={[
                {
                  key: 'human',
                  label: t('usage.humanEvents'),
                  value: usage.human_events_in_window,
                  color: 'var(--accent)',
                },
                {
                  key: 'agent',
                  label: t('usage.agentEvents'),
                  value: usage.agent_events_in_window,
                  color: 'var(--success)',
                },
              ]}
              emptyLabel={t('usage.chartEmpty')}
            />
            <p className="muted small">{t('usage.eventsByType')}</p>
            <HBars
              segments={bars(usage.events_by_type, (key) => key)}
              emptyLabel={t('usage.chartEmpty')}
            />
          </Section>

          <Section icon="tasks" title={t('usage.tasksTitle')}>
            <HBars
              segments={bars(usage.tasks_by_status, statusLabel)}
              emptyLabel={t('usage.chartEmpty')}
            />
            <StatGrid>
              <StatCard label={t('usage.archived')} value={usage.tasks_archived} />
              <StatCard label={t('usage.claimsActive')} value={usage.claims_active} />
              <StatCard label={t('usage.claimsExpired')} value={usage.claims_expired} />
            </StatGrid>
          </Section>

          <Section icon="key" title={t('usage.apiTitle')}>
            <SegmentedBar
              segments={bars(usage.api_status_mix, (key) => t(`usage.status.${key}`))}
              emptyLabel={t('usage.chartEmpty')}
            />
            {usage.api_top_paths.length === 0 ? (
              <EmptyState icon="key" title={t('usage.noApiTraffic')}>
                {t('usage.noApiTrafficHint')}
              </EmptyState>
            ) : (
              <ul className="card list">
                {usage.api_top_paths.map((row) => (
                  <ListRow
                    key={`${row.method}:${row.path}`}
                    icon="activity"
                    title={`${row.method} ${row.path}`}
                    meta={[t('usage.requestCount', { count: row.count })]}
                  />
                ))}
              </ul>
            )}
          </Section>

          <Section icon="webhook" title={t('usage.mcpTitle')}>
            <SegmentedBar
              segments={bars(usage.mcp_status_mix, (key) => t(`usage.status.${key}`))}
              emptyLabel={t('usage.chartEmpty')}
            />
            {usage.mcp_top_tools.length === 0 ? (
              <EmptyState icon="webhook" title={t('usage.noMcpTraffic')}>
                {t('usage.noMcpTrafficHint')}
              </EmptyState>
            ) : (
              <ul className="card list">
                {usage.mcp_top_tools.map((row) => (
                  <ListRow
                    key={row.key}
                    icon="activity"
                    title={row.key}
                    meta={[t('usage.callCount', { count: row.count })]}
                  />
                ))}
              </ul>
            )}
          </Section>

          <Section icon="sliders" title={t('usage.accessTitle')}>
            <StatGrid>
              <StatCard label={t('usage.roles')} value={usage.roles_count} />
              <StatCard label={t('usage.customRoles')} value={usage.custom_roles_count} />
              <StatCard
                label={t('usage.globalMemberships')}
                value={usage.global_memberships_count}
              />
              <StatCard
                label={t('usage.taskMemberships')}
                value={usage.task_memberships_count}
              />
              <StatCard label={t('usage.invitesOpen')} value={usage.invites_open} />
              <StatCard
                label={t('usage.invitesConsumed')}
                value={usage.invites_consumed}
              />
            </StatGrid>
            <ul className="card list">
              {usage.memberships_by_role.map((row) => (
                <ListRow
                  key={row.role_name}
                  icon="users"
                  title={row.role_name}
                  meta={[
                    t('usage.globalCount', { count: row.global_count }),
                    t('usage.taskCount', { count: row.task_count }),
                  ]}
                />
              ))}
            </ul>
          </Section>

          <Section icon="database" title={t('usage.storageTitle')}>
            <StatGrid>
              <StatCard label={t('usage.artifacts')} value={usage.artifacts_count} />
              <StatCard
                label={t('usage.storedBytes')}
                value={formatBytes(usage.artifact_bytes)}
              />
              <StatCard
                label={t('usage.pushSubscriptions')}
                value={usage.push_subscriptions_count}
              />
              <StatCard label={t('usage.webhooks')} value={usage.webhooks_count} />
              <StatCard label={t('usage.revokedTokens')} value={usage.tokens_revoked} />
              <StatCard label={t('usage.events')} value={usage.events_in_window} />
            </StatGrid>
            <HBars
              segments={bars(usage.artifacts_by_kind, (key) => key)}
              emptyLabel={t('usage.chartEmpty')}
            />
          </Section>
        </>
      )}
    </main>
  )
}
