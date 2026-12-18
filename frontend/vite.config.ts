import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'
const target = process.env.API_TARGET || 'http://127.0.0.1:8000'
export default defineConfig({
  plugins: [react(), tailwind()],
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: { groups: [{ name: 'chart-renderer', test: /node_modules\/zrender\// }] },
      },
    },
  },
  server: { proxy: { '/api': target, '/readyz': target } },
})
