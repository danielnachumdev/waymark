/**
 * Reload a tab that runs a stale SPA bundle once a newer deploy is served.
 *
 * Vite bakes one id into the bundle (CD ``WAYMARK_BUILD_ID`` or a local
 * build-time id). The API echoes the deploy id as ``X-Waymark-Build`` on
 * every response. A mismatch means this tab runs an old bundle (cached shell /
 * stale service worker): drop workers and caches, then reload. At most one
 * reload per served id per tab, so a broken deploy cannot loop; after that
 * the user only gets a notice.
 *
 * Pattern adapted from tummytime / raft ``buildRefresh.ts``.
 */

export const BUILD_HEADER = 'X-Waymark-Build'
const ATTEMPT_KEY = 'waymark-build-refresh-for'
const NOTICE_MS = 20_000

export type BuildRefreshStep = 'none' | 'defer' | 'reload' | 'notify'

export type BuildRefreshInput = {
  bundle: string | null
  served: string | null
  /** Served id this tab already reloaded for; ``undefined`` = cannot record. */
  attempted: string | null | undefined
  editing: boolean
}

export function buildRefreshStep(input: BuildRefreshInput): BuildRefreshStep {
  const { bundle, served, attempted } = input
  if (!bundle || !served || bundle === served) return 'none'
  if (attempted === undefined || attempted === served) return 'notify'
  return input.editing ? 'defer' : 'reload'
}

type Effects = {
  bundleId: () => string | null
  attempted: () => string | null | undefined
  /** ``false`` when the attempt could not be stored (reload would loop). */
  record: (served: string) => boolean
  editing: () => boolean
  reload: () => Promise<void>
  notify: () => void
}

let effects: Effects = browserEffects()
let settled = false

/** Test seam: replace browser side effects; resets the per-page guard. */
export function setBuildRefreshEffectsForTests(next: Partial<Effects>): void {
  effects = { ...browserEffects(), ...next }
  settled = false
}

/** Compare the served build with this bundle and act on a mismatch. */
export async function refreshIfStaleBuild(res: Response): Promise<void> {
  if (settled || res.status === 401) return
  const served = res.headers.get(BUILD_HEADER)
  const step = buildRefreshStep({
    bundle: effects.bundleId(),
    served,
    attempted: effects.attempted(),
    editing: effects.editing(),
  })
  if (step === 'none' || step === 'defer') return
  settled = true
  if (step === 'reload' && effects.record(served as string)) {
    await effects.reload()
    return
  }
  effects.notify()
}

function browserEffects(): Effects {
  return {
    bundleId: () =>
      typeof __WAYMARK_BUILD_ID__ === 'string' ? __WAYMARK_BUILD_ID__ : null,
    attempted: readAttempt,
    record: recordAttempt,
    editing: isEditing,
    reload: reloadFresh,
    notify: showStaleNotice,
  }
}

function readAttempt(): string | null | undefined {
  try {
    return globalThis.sessionStorage.getItem(ATTEMPT_KEY)
  } catch {
    return undefined
  }
}

function recordAttempt(served: string): boolean {
  try {
    globalThis.sessionStorage.setItem(ATTEMPT_KEY, served)
    return true
  } catch {
    return false
  }
}

/** Don't yank an open form or a focused field; the next API call retries. */
function isEditing(): boolean {
  const doc = globalThis.document
  if (!doc) return false
  if (doc.querySelector('[role="dialog"], dialog[open]')) return true
  const el = doc.activeElement as HTMLElement | null
  if (!el) return false
  return el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName)
}

async function dropServiceWorkers(
  container: Pick<ServiceWorkerContainer, 'getRegistrations'> | undefined,
): Promise<void> {
  if (!container) return
  try {
    const regs = await container.getRegistrations()
    await Promise.all(regs.map((reg) => reg.unregister()))
  } catch {
    /* unsupported / insecure context — reload anyway */
  }
}

async function reloadFresh(): Promise<void> {
  await dropServiceWorkers(globalThis.navigator?.serviceWorker)
  try {
    const keys = await caches.keys()
    await Promise.all(keys.map((key) => caches.delete(key)))
  } catch {
    /* Cache Storage unavailable — reload anyway */
  }
  window.location.reload()
}

function showStaleNotice(): void {
  const doc = globalThis.document
  if (!doc?.body) {
    console.warn('waymark: newer build is live — reload to update')
    return
  }
  const existing = doc.getElementById('waymark-stale-build-notice')
  if (existing) return
  const el = doc.createElement('div')
  el.id = 'waymark-stale-build-notice'
  el.setAttribute('role', 'status')
  el.textContent = 'A newer Waymark build is live — reload the page to update.'
  el.style.cssText =
    'position:fixed;z-index:9999;left:1rem;right:1rem;bottom:1rem;padding:0.75rem 1rem;' +
    'border-radius:0.75rem;background:#312e81;color:#eef2ff;font:500 0.9rem/1.4 system-ui,sans-serif;' +
    'box-shadow:0 8px 24px rgba(0,0,0,.2)'
  doc.body.appendChild(el)
  window.setTimeout(() => el.remove(), NOTICE_MS)
}
