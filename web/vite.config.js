import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Khi dev (npm run dev, cong 5173) chuyen API va video sang Flask o cong 8000.
// Ban build (npm run build -> dist/) duoc Flask phuc vu truc tiep o cong 8000.
const flask = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': flask,
      '/stream.mjpg': flask,
      '/reports': flask,
    },
  },
})
