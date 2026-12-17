import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  api,
  NOTIFICATION_KINDS,
  type NotificationKind,
} from '../api'
import {
  disableWebPush,
  enableWebPush,
  notificationPermission,
  pushSupported,
  syncPushSubscriptionIfGranted,
} from '../lib/webPush'
import { useToast } from '../lib/toast'
import { useAction } from '../lib/useAction'
import { usePreferences } from '../preferences'
import { Alert } from './Feedback'
import { Icon } from './Icon'
import { Section } from './Section'
import './NotificationDeliverySection.css'

function humanize(kind: string): string {
  return kind.replace(/_/g, ' ')
}

function toggleKind(
  kinds: NotificationKind[],
  kind: NotificationKind,
): NotificationKind[] {
  return kinds.includes(kind)
    ? kinds.filter((item) => item !== kind)
    : [...kinds, kind]
}

type Props = {
  id?: string
  collapsible?: boolean
  defaultCollapsed?: boolean
  collapsed?: boolean
  onCollapsedChange?: (collapsed: boolean) => void
}

export function NotificationDeliverySection({
  id,
  collapsible = false,
  defaultCollapsed = false,
  collapsed,
  onCollapsedChange,
}: Props = {}) {
  const { t } = useTranslation(['auth', 'inbox', 'common'])
  const toast = useToast()
  const {
    notificationKinds,
    setNotificationKinds,
    pushNotificationKinds,
    setPushNotificationKinds,
  } = usePreferences()
  const { busy, error, run } = useAction()
  const [supported, setSupported] = useState(false)
  const [permission, setPermission] = useState<
    NotificationPermission | 'unsupported'
  >('unsupported')
  const [enabled, setEnabled] = useState(false)

  const refreshDevice = useCallback(async () => {
    const ok = pushSupported()
    setSupported(ok)
    setPermission(notificationPermission())
    if (!ok) {
      setEnabled(false)
      return
    }
    try {
      await syncPushSubscriptionIfGranted()
      const rows = await api.listPushSubscriptions()
      setEnabled(rows.length > 0 && Notification.permission === 'granted')
    } catch {
      setEnabled(false)
    }
  }, [])

  useEffect(() => {
    void refreshDevice()
  }, [refreshDevice])

  function onEnable() {
    void run(async () => {
      await enableWebPush()
      setEnabled(true)
      setPermission('granted')
      toast(t('auth:pushEnabled'))
    })
  }

  function onDisable() {
    void run(async () => {
      await disableWebPush()
      setEnabled(false)
      toast(t('auth:pushDisabled'))
    })
  }

  const pushMeta = !supported
    ? t('auth:pushStatusUnsupported')
    : permission === 'denied'
      ? t('auth:pushStatusDenied')
      : enabled
        ? t('auth:pushStatusOn')
        : t('auth:pushStatusOff')

  return (
    <Section
      id={id}
      icon="bell"
      title={t('auth:notificationDelivery')}
      meta={collapsible ? pushMeta : undefined}
      collapsible={collapsible}
      defaultCollapsed={defaultCollapsed}
      collapsed={collapsed}
      onCollapsedChange={onCollapsedChange}
    >
      <p className="muted small notification-delivery-lead">
        {t('auth:notificationDeliveryLead')}
      </p>

      <div className="push-device-row">
        <div className="push-device-copy">
          <strong>{t('auth:pushDevice')}</strong>
          <p className="muted small">
            {!supported
              ? t('auth:pushUnsupported')
              : permission === 'denied'
                ? t('auth:pushPermissionDenied')
                : enabled
                  ? t('auth:pushDeviceOn')
                  : t('auth:pushDeviceOff')}
          </p>
        </div>
        {supported && permission !== 'denied' ? (
          <button
            type="button"
            className={enabled ? 'btn' : 'btn primary'}
            disabled={busy}
            onClick={() => (enabled ? onDisable() : onEnable())}
          >
            {enabled ? t('auth:pushDisable') : t('auth:pushEnable')}
          </button>
        ) : null}
      </div>

      {error ? <Alert>{error}</Alert> : null}

      <div className="notification-matrix" role="table" aria-label={t('auth:notificationMatrix')}>
        <div className="notification-matrix-head" role="row">
          <span role="columnheader">{t('auth:notificationType')}</span>
          <span role="columnheader">{t('auth:channelInApp')}</span>
          <span role="columnheader">{t('auth:channelPush')}</span>
        </div>
        {NOTIFICATION_KINDS.map((kind) => {
          const inAppOn = notificationKinds.includes(kind)
          const pushOn = pushNotificationKinds.includes(kind)
          const label = t(`inbox:kind.${kind}`, { defaultValue: humanize(kind) })
          return (
            <div key={kind} className="notification-matrix-row" role="row">
              <span className="notification-matrix-kind" role="rowheader">
                {label}
              </span>
              <label className="notification-matrix-cell">
                <span className="sr-only">
                  {t('auth:toggleInApp', { kind: label })}
                </span>
                <input
                  type="checkbox"
                  checked={inAppOn}
                  onChange={() =>
                    setNotificationKinds(toggleKind(notificationKinds, kind))
                  }
                />
              </label>
              <label className="notification-matrix-cell">
                <span className="sr-only">
                  {t('auth:togglePush', { kind: label })}
                </span>
                <input
                  type="checkbox"
                  checked={pushOn}
                  onChange={() =>
                    setPushNotificationKinds(
                      toggleKind(pushNotificationKinds, kind),
                    )
                  }
                />
              </label>
            </div>
          )
        })}
      </div>

      {!supported ? (
        <p className="muted small notification-delivery-hint">
          <Icon name="bell" /> {t('auth:pushIosHint')}
        </p>
      ) : null}
    </Section>
  )
}
