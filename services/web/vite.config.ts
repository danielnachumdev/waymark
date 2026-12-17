import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

const SAFE_BUILD_ID = /^[0-9A-Za-z._-]{1,64}$/

/**
 * One id per production build: baked into the bundle and written to
 * ``build.json``. Prefer CD ``WAYMARK_BUILD_ID`` (same SHA stamped into the
 * API image → ``X-Waymark-Build``); otherwise a local build-time id.
 * Dev builds define nothing so refresh stays inert.
 *
 * Pattern adapted from tummytime / raft ``raftBuildId``.
 */
function waymarkBuildId(): Plugin {
  const fromEnv = (process.env.WAYMARK_BUILD_ID || '').trim()
  const buildId = SAFE_BUILD_ID.test(fromEnv) ? fromEnv : Date.now().toString(36)
  return {
    name: 'waymark-build-id',
    config(_config, { command }) {
      if (command !== 'build') return
      return { define: { __WAYMARK_BUILD_ID__: JSON.stringify(buildId) } }
    },
    generateBundle() {
      this.emitFile({
        type: 'asset',
        fileName: 'build.json',
        source: `${JSON.stringify({ buildId })}\n`,
      })
    },
  }
}

export default defineConfig({
  plugins: [
    waymarkBuildId(),
    react(),
    VitePWA({
      strategies: 'injectManifest',
      srcDir: 'src',
      filename: 'sw.ts',
      registerType: 'autoUpdate',
      injectRegister: 'auto',
      includeAssets: [
        'favicon.svg',
        'apple-touch-icon.png',
        'pwa-512-maskable.png',
        'notification-badge.png',
      ],
      manifest: {
        id: '/',
        name: 'Waymark',
        short_name: 'Waymark',
        description: 'Task system of record for people and agents.',
        theme_color: '#6366f1',
        background_color: '#f6f7f9',
        display: 'standalone',
        orientation: 'any',
        start_url: '/',
        scope: '/',
        lang: 'en',
        categories: ['productivity', 'utilities'],
        icons: [
          {
            src: 'pwa-192.png',
            sizes: '192x192',
            type: 'image/png',
            purpose: 'any',
          },
          {
            src: 'pwa-512.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'any',
          },
          {
            src: 'pwa-512-maskable.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'maskable',
          },
        ],
      },
      injectManifest: {
        // Do not precache build.json — clients must see the live deploy id.
        globPatterns: ['**/*.{js,css,html,ico,svg,png,webmanifest}'],
      },
    }),
  ],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: process.env.VITE_API_PROXY || 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
