import { test } from 'node:test'
import assert from 'node:assert/strict'

test('hosted demo never proxies workspace requests and forces demo mode', async () => {
  const previous = process.env.VERCEL
  try {
    process.env.VERCEL = '1'
    const hosted = (await import('../web/next.config.mjs?hosted')).default
    assert.equal(hosted.env.NEXT_PUBLIC_SENTINEL_HOSTED_DEMO, '1')
    assert.deepEqual(await hosted.rewrites(), [])
    delete process.env.VERCEL
    const local = (await import('../web/next.config.mjs?local')).default
    assert.equal(local.env.NEXT_PUBLIC_SENTINEL_HOSTED_DEMO, '0')
    assert.deepEqual(await local.rewrites(), [{source:'/api/workspaces/:path*',destination:'http://127.0.0.1:8000/workspaces/:path*'}])
  } finally {
    if (previous === undefined) delete process.env.VERCEL
    else process.env.VERCEL = previous
  }
})
