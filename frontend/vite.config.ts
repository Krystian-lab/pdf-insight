import react from '@vitejs/plugin-react';
import { loadEnv, type Plugin } from 'vite';
import { defineConfig } from 'vitest/config';

// GitHub Pages serwuje aplikację pod /<repo>/ — workflow ustawia BASE_PATH na nazwę repozytorium.
const base = process.env.BASE_PATH ?? '/';

/**
 * Content-Security-Policy jako <meta>, bo GitHub Pages nie pozwala ustawiać nagłówków.
 * Tylko w buildzie: serwer deweloperski Vite wstrzykuje skrypty inline (HMR).
 * frame-ancestors nie działa w <meta> — patrz docs/SECURITY.md (clickjacking).
 */
function contentSecurityPolicy(mode: string): Plugin {
  const api = loadEnv(mode, process.cwd(), 'VITE_').VITE_API_URL ?? '';
  const apiOrigin = api ? new URL(api).origin : '';
  const policy = [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data:",
    `connect-src 'self' ${apiOrigin}`.trim(),
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'none'",
  ].join('; ');
  return {
    name: 'content-security-policy',
    apply: 'build',
    transformIndexHtml: () => [
      {
        tag: 'meta',
        attrs: { 'http-equiv': 'Content-Security-Policy', content: policy },
        injectTo: 'head-prepend',
      },
    ],
  };
}

export default defineConfig(({ mode }) => ({
  base,
  plugins: [react(), contentSecurityPolicy(mode)],
  build: { sourcemap: false },
  test: {
    environment: 'jsdom',
    setupFiles: ['./tests/setup.ts'],
    include: ['tests/**/*.test.{ts,tsx}'],
  },
}));
