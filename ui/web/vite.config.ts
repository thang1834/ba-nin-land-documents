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
        // thông báo nổi kiểu tối (01 mục 9: nền #2f2f2f, chữ trắng, nút đóng #b4b4b4) — phải đè cả tiêu đề, mô tả, biểu tượng, nút đóng
        toast: { slots: { root: 'bg-[#2f2f2f] ring-0 rounded-xl shadow-[0_6px_24px_rgba(0,0,0,.22)]', title: 'text-white text-sm',
          description: 'text-white/80', icon: 'text-white', close: 'text-[#b4b4b4] hover:text-white' } },
        tooltip: { slots: { content: 'bg-[#1f2937] text-white ring-0 rounded-md' } },
      },
    }),
  ],
  build: { outDir: 'dist', emptyOutDir: true, sourcemap: false },
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy: { '/api': { target: API, changeOrigin: false } } },
})
