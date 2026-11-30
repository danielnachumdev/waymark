import { api, type PushSubscriptionRecord } from '../api'

function urlBase64ToUint8Array(base64String: string): Uint8Array {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4)
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/')
  const raw = atob(base64)
  const output = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i += 1) {
    output[i] = raw.charCodeAt(i)
  }
  return output
}

function bufferToBase64Url(buffer: ArrayBuffer | null): string {
  if (!buffer) return ''
  const bytes = new Uint8Array(buffer)
  let binary = ''
  for (const byte of bytes) binary += String.fromCharCode(byte)
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

export function pushSupported(): boolean {
  return (
    typeof window !== 'undefined' &&
    'serviceWorker' in navigator &&
    'PushManager' in window &&
    'Notification' in window
  )
}

export function notificationPermission(): NotificationPermission | 'unsupported' {
  if (!pushSupported()) return 'unsupported'
  return Notification.permission
}

export async function getRegistration(): Promise<ServiceWorkerRegistration | null> {
  if (!('serviceWorker' in navigator)) return null
  return navigator.serviceWorker.ready
}

export async function currentPushSubscription(): Promise<PushSubscription | null> {
  const registration = await getRegistration()
  if (!registration) return null
  return registration.pushManager.getSubscription()
}

export async function enableWebPush(): Promise<PushSubscriptionRecord> {
  if (!pushSupported()) {
    throw new Error('Web Push is not supported in this browser')
  }
  const permission = await Notification.requestPermission()
  if (permission !== 'granted') {
    throw new Error('Notification permission was not granted')
  }
  const registration = await getRegistration()
  if (!registration) {
    throw new Error('Service worker is not ready')
  }
  const { public_key: publicKey } = await api.getVapidPublicKey()
  const existing = await registration.pushManager.getSubscription()
  const subscription =
    existing ??
    (await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(publicKey) as BufferSource,
    }))
  const json = subscription.toJSON()
  if (!json.endpoint || !json.keys?.p256dh || !json.keys?.auth) {
    throw new Error('Push subscription was incomplete')
  }
  return api.upsertPushSubscription({
    endpoint: json.endpoint,
    keys: { p256dh: json.keys.p256dh, auth: json.keys.auth },
    user_agent: navigator.userAgent.slice(0, 512),
  })
}

export async function disableWebPush(): Promise<void> {
  const registration = await getRegistration()
  const browserSub = registration
    ? await registration.pushManager.getSubscription()
    : null
  const remote = await api.listPushSubscriptions()
  if (browserSub) {
    const endpoint = browserSub.endpoint
    const match = remote.find((row) => row.endpoint === endpoint)
    await browserSub.unsubscribe()
    if (match) await api.deletePushSubscription(match.id)
    return
  }
  await Promise.all(remote.map((row) => api.deletePushSubscription(row.id)))
}

export async function syncPushSubscriptionIfGranted(): Promise<void> {
  if (!pushSupported() || Notification.permission !== 'granted') return
  const browserSub = await currentPushSubscription()
  if (!browserSub) return
  const json = browserSub.toJSON()
  if (!json.endpoint || !json.keys?.p256dh || !json.keys?.auth) return
  await api.upsertPushSubscription({
    endpoint: json.endpoint,
    keys: {
      p256dh: json.keys.p256dh || bufferToBase64Url(null),
      auth: json.keys.auth || bufferToBase64Url(null),
    },
    user_agent: navigator.userAgent.slice(0, 512),
  })
}
