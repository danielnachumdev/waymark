import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router-dom'
import { api, type DateFormat, type TextBidi, type TimeFormat } from '../api'
import { useAuth } from '../auth'
import { AppVersion, useAppVersion } from '../components/AppVersion'
import { CalendarFeedSection } from '../components/CalendarFeedSection'
import { Alert } from '../components/Feedback'
import { Icon, type IconName } from '../components/Icon'
import { LanguageSwitcher } from '../components/LanguageSwitcher'
import { NotificationDeliverySection } from '../components/NotificationDeliverySection'
import { PageHeader } from '../components/PageHeader'
import { Section } from '../components/Section'
import { ThemeStudio } from '../components/ThemeStudio'
import {
  DATE_FORMATS,
  TIME_FORMATS,
  formatDateTime,
  initials,
} from '../lib/format'
import { useToast } from '../lib/toast'
import { useAction } from '../lib/useAction'
import { usePreferences } from '../preferences'
import './AccountPage.css'

const DATETIME_PREVIEW_ISO = '2026-11-19T14:30:00'

type PanelId = 'profile' | 'notifications' | 'calendar'

const PANEL_IDS: PanelId[] = ['profile', 'notifications', 'calendar']

type Destination = {
  to: string
  label: string
  icon: IconName
}

function panelFromHash(hash: string): PanelId | null {
  const id = decodeURIComponent(hash.replace(/^#/, ''))
  // Legacy aliases → closest panel.
  if (id === 'push' || id === 'delivery') return 'notifications'
  if (id === 'ics' || id === 'feeds') return 'calendar'
  return PANEL_IDS.includes(id as PanelId) ? (id as PanelId) : null
}

function scrollToHashTarget(hash: string) {
  const id = decodeURIComponent(hash.replace(/^#/, ''))
  if (!id) return
  // Appearance / theme stay always open; still honor deep-link scroll.
  const el = document.getElementById(id)
  el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

export function AccountPage() {
  const { t } = useTranslation(['auth', 'common', 'nav'])
  const { status, setUser, logout } = useAuth()
  const { hash } = useLocation()
  const appVersion = useAppVersion()
  const {
    dateFormat,
    setDateFormat,
    timeFormat,
    setTimeFormat,
    textBidi,
    setTextBidi,
  } = usePreferences()
  const toast = useToast()
  const user = status?.user
  const canAdmin = Boolean(status?.permissions?.includes('users:admin'))
  const [displayName, setDisplayName] = useState(user?.display_name ?? '')
  const { busy, error, setError, run } = useAction()
  const [openPanel, setOpenPanel] = useState<PanelId | null>(() =>
    panelFromHash(hash),
  )
  const [loggingOut, setLoggingOut] = useState(false)
  const datetimePreview = formatDateTime(DATETIME_PREVIEW_ISO, {
    dateFormat,
    timeFormat,
  })

  useEffect(() => {
    if (user) setDisplayName(user.display_name)
  }, [user])

  useEffect(() => {
    const panel = panelFromHash(hash)
    if (panel) setOpenPanel(panel)
    if (hash) {
      // Wait a tick so collapsed panels can expand before scrolling.
      const timer = window.setTimeout(() => scrollToHashTarget(hash), 0)
      return () => window.clearTimeout(timer)
    }
  }, [hash])

  if (!user) return null
  const current = user
  const unchanged =
    !displayName.trim() || displayName.trim() === current.display_name

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    const next = displayName.trim()
    if (!next || next === current.display_name) return
    void run(async () => {
      const updated = await api.updateMe({ display_name: next })
      setUser(updated)
      setDisplayName(updated.display_name)
      toast(t('auth:profileSaved'))
    }, t('auth:saveProfileFailed'))
  }

  function togglePanel(id: PanelId, nextOpen: boolean) {
    setOpenPanel(nextOpen ? id : openPanel === id ? null : openPanel)
  }

  function onLogout() {
    setLoggingOut(true)
    void logout().finally(() => setLoggingOut(false))
  }

  const destinations: Destination[] = [
    { to: '/tokens', label: t('nav:apiTokens'), icon: 'key' },
    { to: '/webhooks', label: t('nav:webhooks'), icon: 'webhook' },
    { to: '/collaborators', label: t('nav:collaborators'), icon: 'users' },
    ...(canAdmin
      ? ([
          { to: '/access', label: t('nav:access'), icon: 'users' },
          { to: '/storage', label: t('nav:storage'), icon: 'database' },
          { to: '/usage', label: t('nav:usage'), icon: 'activity' },
        ] satisfies Destination[])
      : []),
  ]

  const headerSubtitle = [current.display_name, current.email]
    .filter(Boolean)
    .join(' · ')

  return (
    <main className="page narrow account-hub">
      <PageHeader
        title={t('common:account')}
        subtitle={headerSubtitle || t('auth:accountSubtitle')}
        actions={
          <button
            type="button"
            className="btn ghost danger"
            disabled={loggingOut}
            onClick={onLogout}
          >
            <Icon name="logout" />
            {t('common:logOut')}
          </button>
        }
      />

      {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}

      <nav
        className="account-destinations"
        aria-label={t('auth:accountDestinationsLabel')}
      >
        {destinations.map((dest) => (
          <Link key={dest.to} to={dest.to} className="btn account-dest-chip">
            <Icon name={dest.icon} size={14} />
            {dest.label}
          </Link>
        ))}
      </nav>

      <Section
        id="appearance"
        icon="sliders"
        title={t('auth:preferences')}
      >
        <div className="pref-row">
          <span className="pref-label">
            <Icon name="globe" />
            {t('common:language')}
          </span>
          <LanguageSwitcher />
        </div>
        <div className="pref-row">
          <span className="pref-label">
            <Icon name="text" />
            {t('auth:textBidi')}
          </span>
          <label className="lang-switcher">
            <span className="sr-only">{t('auth:textBidi')}</span>
            <select
              className="compact-select lang-select"
              value={textBidi}
              aria-label={t('auth:textBidi')}
              title={t('auth:textBidiHint')}
              onChange={(e) => setTextBidi(e.target.value as TextBidi)}
            >
              <option value="default">{t('auth:textBidi_default')}</option>
              <option value="smart">{t('auth:textBidi_smart')}</option>
            </select>
          </label>
        </div>
        <p className="muted small pref-hint">{t('auth:textBidiHint')}</p>
        <div className="pref-row">
          <span className="pref-label">
            <Icon name="calendar" />
            {t('auth:dateFormat')}
          </span>
          <label className="lang-switcher">
            <span className="sr-only">{t('auth:dateFormat')}</span>
            <select
              className="compact-select lang-select"
              value={dateFormat}
              aria-label={t('auth:dateFormat')}
              onChange={(e) => setDateFormat(e.target.value as DateFormat)}
            >
              {DATE_FORMATS.map((format) => (
                <option key={format} value={format}>
                  {format}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="pref-row">
          <span className="pref-label">
            <Icon name="clock" />
            {t('auth:timeFormat')}
          </span>
          <label className="lang-switcher">
            <span className="sr-only">{t('auth:timeFormat')}</span>
            <select
              className="compact-select lang-select"
              value={timeFormat}
              aria-label={t('auth:timeFormat')}
              onChange={(e) => setTimeFormat(e.target.value as TimeFormat)}
            >
              {TIME_FORMATS.map((format) => (
                <option key={format} value={format}>
                  {t(`auth:timeFormat_${format}`)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="pref-preview muted small">
          {t('auth:datetimePreview', { sample: datetimePreview })}
        </p>
      </Section>

      <Section id="theme" icon="palette" title={t('auth:themeStudio')}>
        <ThemeStudio />
      </Section>

      <div className="account-panels">
        <Section
          id="profile"
          icon="user"
          title={t('auth:profile')}
          meta={current.email ?? undefined}
          collapsible
          collapsed={openPanel !== 'profile'}
          onCollapsedChange={(collapsed) =>
            togglePanel('profile', !collapsed)
          }
        >
          <form className="stack" onSubmit={onSubmit}>
            <div className="account-identity">
              <span className="avatar large" aria-hidden="true">
                {initials(displayName.trim() || current.display_name)}
              </span>
              <span className="user-meta">
                <strong>{displayName.trim() || current.display_name}</strong>
                {current.email && <span>{current.email}</span>}
              </span>
            </div>
            <label className="field">
              <span>{t('auth:displayName')}</span>
              <input
                type="text"
                autoComplete="name"
                required
                maxLength={200}
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder={t('auth:displayNamePlaceholder')}
              />
            </label>
            <label className="field">
              <span>{t('auth:email')}</span>
              <input type="email" value={current.email ?? ''} readOnly disabled />
              <span className="field-hint muted">{t('auth:emailReadOnly')}</span>
            </label>
            <div className="actions end">
              {!unchanged && (
                <button
                  type="button"
                  className="btn ghost"
                  disabled={busy}
                  onClick={() => setDisplayName(current.display_name)}
                >
                  {t('common:cancel')}
                </button>
              )}
              <button
                type="submit"
                className="btn primary"
                disabled={busy || unchanged}
              >
                {busy ? t('common:saving') : t('common:save')}
              </button>
            </div>
          </form>
        </Section>

        <NotificationDeliverySection
          id="notifications"
          collapsible
          collapsed={openPanel !== 'notifications'}
          onCollapsedChange={(collapsed) =>
            togglePanel('notifications', !collapsed)
          }
        />

        <CalendarFeedSection
          id="calendar"
          collapsible
          collapsed={openPanel !== 'calendar'}
          onCollapsedChange={(collapsed) =>
            togglePanel('calendar', !collapsed)
          }
        />
      </div>

      <AppVersion info={appVersion} />
    </main>
  )
}

