// Vercel serves only the synthetic portfolio demo; no loopback API proxy.
const hostedDemo = process.env.VERCEL === '1'
export default {
  reactStrictMode: true,
  env: { NEXT_PUBLIC_SENTINEL_HOSTED_DEMO: hostedDemo ? '1' : '0' },
  async rewrites() {
    if (hostedDemo) return []
    return [{ source: '/api/workspaces/:path*', destination: 'http://127.0.0.1:8000/workspaces/:path*' }]
  }
}
