import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Plugin to remove crossorigin attributes (breaks file:// loading in some setups)
function removeCrossOrigin() {
  return {
    name: 'remove-crossorigin',
    transformIndexHtml(html) {
      return html.replace(/ crossorigin/g, '');
    },
  };
}

export default defineConfig({
  plugins: [react(), removeCrossOrigin()],
  // Relative paths so built files work when served from FastAPI static mount
  base: './',
  server: { port: 3000 },
  build: {
    outDir: 'dist',
    assetsDir: 'assets',
  },
});
