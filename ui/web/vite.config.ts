import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import vueRouter from 'vue-router/vite'
import ui from '@nuxt/ui/vite'
import { BIEU_TUONG, BIEU_TUONG_NUXT_UI } from './src/bieu-tuong.ts'

// Máy chủ API khi chạy `npm run dev` (Vite proxy /api sang đó). Mặc định máy chủ thử ở cổng 8502 (docs/chuyen-giao-dien/quy-uoc.md).
const API = process.env.GTDD_API ?? 'http://127.0.0.1:8502'

export default defineConfig({
  base: '/',
  plugins: [
    vueRouter({ dts: 'src/route-map.d.ts', routesFolder: 'src/pages' }),
    vue(),
    ui({
      colorMode: false,                                  // chỉ giao diện sáng (01 mục 9); không gọi useColorMode() ở đâu cả
      icon: { clientBundle: { icons: [...Object.values(BIEU_TUONG), ...BIEU_TUONG_NUXT_UI] } },
      ui: {
        colors: { primary: 'neutral', neutral: 'neutral' },
        button: { slots: { base: 'rounded-full' } },
      },
    }),
  ],
  build: { outDir: 'dist', emptyOutDir: true, sourcemap: false },
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy: { '/api': { target: API, changeOrigin: false } } },
})
