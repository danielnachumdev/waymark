/// <reference lib="webworker" />
import { cleanupOutdatedCaches, createHandlerBoundToURL, precacheAndRoute } from 'workbox-precaching'
import { NavigationRoute, registerRoute } from 'workbox-routing'
import { NetworkOnly } from 'workbox-strategies'

declare let self: ServiceWorkerGlobalScope

precacheAndRoute(self.__WB_MANIFEST)
cleanupOutdatedCaches()

registerRoute(({ url }) => url.pathname.startsWith('/api/'), new NetworkOnly())
registerRoute(new NavigationRoute(createHandlerBoundToURL('/index.html')))

type PushPayload = {
  title?: string
  body?: string
  url?: string
  kind?: string
  notification_id?: number
}

self.addEventListener('push', (event) => {
  const data = parsePushData(event)
  const title = data.title?.trim() || 'Waymark'
  const options: NotificationOptions = {
    body: data.body || '',
    icon: '/pwa-192.png',
    badge: '/notification-badge.png',
    data: { url: data.url || '/notifications' },
    tag: data.notification_id != null ? `waymark-${data.notification_id}` : undefined,
  }
  event.waitUntil(self.registration.showNotification(title, options))
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const target = resolveUrl(event.notification.data?.url)
  event.waitUntil(focusOrOpen(target))
})

function parsePushData(event: PushEvent): PushPayload {
  if (!event.data) return {}
  try {
    return event.data.json() as PushPayload
  } catch {
    try {
      return { body: event.data.text() }
    } catch {
      return {}
    }
  }
}

function resolveUrl(path: unknown): string {
  const raw = typeof path === 'string' && path.trim() ? path.trim() : '/notifications'
  try {
    return new URL(raw, self.location.origin).href
  } catch {
    return self.location.origin + '/notifications'
  }
}

async function focusOrOpen(url: string): Promise<WindowClient | null> {
  const clientsList = await self.clients.matchAll({
    type: 'window',
    includeUncontrolled: true,
  })
  for (const client of clientsList) {
    if ('focus' in client) {
      await client.focus()
      if ('navigate' in client) {
        try {
          await client.navigate(url)
        } catch {
          /* some browsers disallow navigate */
        }
      }
      return client
    }
  }
  if (self.clients.openWindow) {
    return self.clients.openWindow(url)
  }
  return null
}
