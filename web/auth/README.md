# Google sign-in adapter

This is a browser module for the upcoming dashboard. It does not serve a page.
Use a Supabase project with Google enabled and allowlist the exact dashboard
callback URL (for local development, http://localhost:3000/auth/callback).
Use the same project as the Sentinel API. Only the publishable key goes in the browser.

```js
import { createClient } from '@supabase/supabase-js'
import { googleAuth } from './google.mjs'

// Run once on the client after hydration with the v2 SDK.
const login = googleAuth(createClient, projectUrl, publishableKey)
```

Call `await login.start()` from the sign-in button. On the callback page, call
`await login.finish()` in the same tab before navigating to the dashboard.
The SDK keeps the PKCE verifier and session in session storage. Exclude the
callback URL from analytics and request logs. Show a retry button on failure.

Pass `await login.authorization()` as request headers only to the configured
Sentinel API. The API verifies identity and workspace membership independently.
Call `await login.signOut()` to end the local session and check its error field.
No team membership is created automatically.

Run `node --test tests/test_google_auth.mjs` from the repository root for offline tests.
