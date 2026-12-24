export default {
  reactStrictMode: true,
  async rewrites() {
    return [{ source: '/api/workspaces/:path*', destination: 'http://127.0.0.1:8000/workspaces/:path*' }]
  }
}
