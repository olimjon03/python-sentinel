// Pass createClient from @supabase/supabase-js v2. Instantiate once per browser tab.
export function googleAuth(createClient, project, publishableKey, browser = window) {
  if (!/^https:\/\/[a-z0-9-]+\.supabase\.co$/.test(project) ||
      !/^sb_publishable_[a-zA-Z0-9_-]+$/.test(publishableKey)) {
    throw new Error('Invalid Supabase browser configuration')
  }
  const origin = new URL(browser.location.origin)
  if (origin.protocol !== 'https:' &&
      !(origin.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(origin.hostname))) {
    throw new Error('A secure dashboard origin is required')
  }
  const callback = new URL('/auth/callback', origin)
  const { auth } = createClient(project, publishableKey, {
    auth: {
      flowType: 'pkce', detectSessionInUrl: false,
      storage: browser.sessionStorage, persistSession: true,
    },
  })

  async function start() {
    try {
      const { error } = await auth.signInWithOAuth({
        provider: 'google', options: { redirectTo: callback.href },
      })
      if (!error) return
    } catch {
      // Provider details may contain sensitive values.
    }
    throw new Error('Google sign-in could not start')
  }

  let pending
  function finish() {
    if (pending) return pending
    const url = new URL(browser.location.href)
    if (url.origin !== callback.origin || url.pathname !== callback.pathname) {
      throw new Error('Unexpected callback location')
    }
    browser.history.replaceState(null, '', callback.pathname)
    const codes = url.searchParams.getAll('code')
    if (url.hash || url.searchParams.has('error') || url.searchParams.has('error_code') ||
        codes.length !== 1 || !codes[0].trim()) {
      throw new Error('Invalid sign-in callback')
    }
    pending = (async () => {
      try {
        const { data, error } = await auth.exchangeCodeForSession(codes[0])
        if (!error && data?.session?.access_token) return
      } catch {
        // Never forward raw SDK errors to the dashboard.
      }
      throw new Error('Google sign-in failed')
    })().finally(() => { pending = undefined })
    return pending
  }

  async function authorization() {
    const { data, error } = await auth.getSession()
    if (error || !data?.session?.access_token) throw new Error('Sign-in required')
    return { Authorization: 'Bearer ' + data.session.access_token }
  }

  return { start, finish, authorization, signOut: () => auth.signOut({ scope: 'local' }) }
}
