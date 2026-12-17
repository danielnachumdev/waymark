/**
 * Unit checks for stale-bundle refresh (raft/tummytime-style). No test-runner dep.
 * Run via: npm run test:build-refresh
 */
import {
  BUILD_HEADER,
  buildRefreshStep,
  refreshIfStaleBuild,
  setBuildRefreshEffectsForTests,
} from '../src/lib/buildRefresh.ts'

function assert(cond, msg) {
  if (!cond) throw new Error(msg)
}

function assertEqual(a, b, msg) {
  assert(a === b, `${msg}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`)
}

function assertDeepEqual(a, b, msg) {
  assert(JSON.stringify(a) === JSON.stringify(b), `${msg}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`)
}

const base = { bundle: 'b1', served: 'b2', attempted: null, editing: false }

assertEqual(buildRefreshStep({ ...base, served: 'b1' }), 'none', 'match → none')
assertEqual(buildRefreshStep({ ...base, bundle: null }), 'none', 'no bundle → none')
assertEqual(buildRefreshStep({ ...base, served: null }), 'none', 'no served → none')
assertEqual(buildRefreshStep(base), 'reload', 'mismatch → reload')
assertEqual(buildRefreshStep({ ...base, attempted: 'b0' }), 'reload', 'prior other attempt → reload')
assertEqual(buildRefreshStep({ ...base, attempted: 'b2' }), 'notify', 'already attempted → notify')
assertEqual(buildRefreshStep({ ...base, attempted: undefined }), 'notify', 'cannot record → notify')
assertEqual(buildRefreshStep({ ...base, editing: true }), 'defer', 'editing → defer')

function served(id, status = 200) {
  const headers = id ? { [BUILD_HEADER]: id } : undefined
  return new Response('{}', { status, headers })
}

{
  let calls = []
  let editing = false
  let stored = true
  setBuildRefreshEffectsForTests({
    bundleId: () => 'b1',
    attempted: () => null,
    record: (id) => {
      calls.push(`record:${id}`)
      return stored
    },
    editing: () => editing,
    reload: async () => {
      calls.push('reload')
    },
    notify: () => calls.push('notify'),
  })

  await refreshIfStaleBuild(served('b2'))
  await refreshIfStaleBuild(served('b2'))
  assertDeepEqual(calls, ['record:b2', 'reload'], 'reload once per page')

  calls = []
  setBuildRefreshEffectsForTests({
    bundleId: () => 'b1',
    attempted: () => null,
    record: (id) => {
      calls.push(`record:${id}`)
      return true
    },
    editing: () => false,
    reload: async () => {
      calls.push('reload')
    },
    notify: () => calls.push('notify'),
  })
  await refreshIfStaleBuild(served('b1'))
  await refreshIfStaleBuild(served(null))
  assertDeepEqual(calls, [], 'match / missing header inert')

  calls = []
  setBuildRefreshEffectsForTests({
    bundleId: () => 'b1',
    attempted: () => null,
    record: () => true,
    editing: () => false,
    reload: async () => {
      calls.push('reload')
    },
    notify: () => calls.push('notify'),
  })
  await refreshIfStaleBuild(served('b2', 401))
  assertDeepEqual(calls, [], '401 inert')

  calls = []
  editing = true
  setBuildRefreshEffectsForTests({
    bundleId: () => 'b1',
    attempted: () => null,
    record: (id) => {
      calls.push(`record:${id}`)
      return true
    },
    editing: () => editing,
    reload: async () => {
      calls.push('reload')
    },
    notify: () => calls.push('notify'),
  })
  await refreshIfStaleBuild(served('b2'))
  assertDeepEqual(calls, [], 'defer while editing')
  editing = false
  await refreshIfStaleBuild(served('b2'))
  assertDeepEqual(calls, ['record:b2', 'reload'], 'retries after defer')

  calls = []
  stored = false
  setBuildRefreshEffectsForTests({
    bundleId: () => 'b1',
    attempted: () => null,
    record: (id) => {
      calls.push(`record:${id}`)
      return stored
    },
    editing: () => false,
    reload: async () => {
      calls.push('reload')
    },
    notify: () => calls.push('notify'),
  })
  await refreshIfStaleBuild(served('b2'))
  assertDeepEqual(calls, ['record:b2', 'notify'], 'notify when cannot store')

  calls = []
  setBuildRefreshEffectsForTests({
    bundleId: () => 'b1',
    attempted: () => 'b2',
    notify: () => calls.push('notify'),
  })
  await refreshIfStaleBuild(served('b2'))
  await refreshIfStaleBuild(served('b2'))
  assertDeepEqual(calls, ['notify'], 'notify once after prior reload')

  calls = []
  setBuildRefreshEffectsForTests({
    bundleId: () => null,
    notify: () => calls.push('notify'),
  })
  await refreshIfStaleBuild(served('b2'))
  assertDeepEqual(calls, [], 'inert without baked bundle id')
}

console.log('test-build-refresh: ok')
