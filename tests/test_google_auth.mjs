import assert from 'node:assert/strict'
import test from 'node:test'
import { googleAuth } from '../web/auth/google.mjs'

function fixture(path = '/auth/callback?code=fixture') {
  const calls = []
  const browser = {
    location: new URL(path, 'http://localhost:3000'),
    sessionStorage: {},
    history: { replaceState(_, __, next) { browser.location = new URL(next, browser.location) } },
  }
  const session = { data: { session: { access_token: 'fixture' } } }
  const auth = {
    signInWithOAuth: async options => { calls.push(options); return {} },
    exchangeCodeForSession: async code => { calls.push(code); return session },
    getSession: async () => session,
    signOut: async options => calls.push(options),
  }
  const adapter = googleAuth((_, __, options) => {
    assert.equal(options.auth.flowType, 'pkce')
    assert.equal(options.auth.detectSessionInUrl, false)
    assert.equal(options.auth.storage, browser.sessionStorage)
    return { auth }
  }, 'https://demo.supabase.co', 'sb_publishable_fixture', browser)
  return { adapter, auth, browser, calls }
}

test('uses a fixed callback and exchanges only once during concurrent completion', async () => {
  const { adapter, calls, browser } = fixture('/auth/callback?code=fixture&next=https://other.example')
  await adapter.start()
  await Promise.all([adapter.finish(), adapter.finish()])
  assert.equal(browser.location.href, 'http://localhost:3000/auth/callback')
  assert.deepEqual(calls, [
    { provider: 'google', options: { redirectTo: browser.location.href } }, 'fixture',
  ])
  assert.deepEqual(await adapter.authorization(), { Authorization: 'Bearer fixture' })
  await adapter.signOut()
  assert.deepEqual(calls.at(-1), { scope: 'local' })
})

test('rejects wrong paths, ambiguous codes, errors and implicit tokens', () => {
  for (const path of ['/wrong?code=x', '/auth/callback', '/auth/callback?code=a&code=b',
    '/auth/callback?error=denied&code=x', '/auth/callback?code=x#access_token=y']) {
    const { adapter, calls } = fixture(path)
    assert.throws(adapter.finish)
    assert.deepEqual(calls, [])
  }
})

test('clears callback before failed exchange and hides provider details', async () => {
  const { adapter, auth, browser } = fixture()
  auth.exchangeCodeForSession = async () => { throw new Error('sensitive') }
  await assert.rejects(adapter.finish(), { message: 'Google sign-in failed' })
  assert.equal(browser.location.search, '')
  auth.getSession = async () => ({ data: { session: null } })
  await assert.rejects(adapter.authorization(), /Sign-in required/)
})

test('rejects insecure remote origins', () => {
  assert.throws(() => fixture('http://demo.example/'), /secure dashboard/)
})
