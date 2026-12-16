import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', 'VITE_');
  return {
    plugins: [react(), tailwindcss()],
    resolve: { alias: { '@': '/src' } },
    server: {
      // In development the API is served from the same origin through this proxy,
      // so the HttpOnly auth cookies added in Step 2 work without cross-site settings.
      proxy: {
        '/api': { target: env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000' },
        // Uploaded product photos, served by Django in development (a CDN or web server in production).
        '/media': { target: env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000' },
      },
    },
    build: {
      rolldownOptions: {
        output: {
          codeSplitting: {
            groups: [
              { name: 'motion', test: /node_modules[\\/](framer-motion|motion-dom|motion-utils)/ },
              { name: 'react', test: /node_modules[\\/](react|react-dom|react-router|react-router-dom|scheduler)[\\/]/ },
            ],
          },
        },
      },
    },
  };
});
