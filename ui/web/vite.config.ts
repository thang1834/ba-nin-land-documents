import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import vueRouter from 'vue-router/vite'
import ui from '@nuxt/ui/vite'
import { writeFileSync } from 'node:fs'
import { BIEU_TUONG, BIEU_TUONG_NUXT_UI } from './src/bieu-tuong.ts'
import { dauNguon } from './dau-nguon.mjs'

// Máy chủ API khi chạy `npm run dev` (Vite proxy /api sang đó): máy chủ trung tâm thử trên máy (`python -m trung_tam`, cổng 8600 mặc
// định); đặt GTDD_API để trỏ chỗ khác.
const API = process.env.GTDD_API ?? 'http://127.0.0.1:8600'

export default defineConfig({
  // './': đường dẫn tài nguyên tương đối theo <base href> của index.html — máy chủ trung tâm thay thành '/lam-viec/'
  // (trung_tam/routers/web.py); '/' khi chạy npm run dev
  base: './',
  plugins: [
    // dist/dau_nguon.txt = dấu nguồn lúc dựng (dau-nguon.mjs): máy chủ trung tâm lấy làm mã bản dựng (trung_tam/routers/web.py)
    { name: 'gtdd-dau-nguon', apply: 'build', closeBundle() { writeFileSync('dist/dau_nguon.txt', dauNguon('.') + '\n') } },
    vueRouter({ dts: 'src/route-map.d.ts', routesFolder: 'src/pages' }),
    vue(),
    ui({
      colorMode: false,                                  // chỉ giao diện sáng (01 mục 9); không gọi useColorMode() ở đâu cả
      icon: { clientBundle: { icons: [...Object.values(BIEU_TUONG), ...BIEU_TUONG_NUXT_UI] } },
      ui: {
        colors: { primary: 'neutral', neutral: 'neutral' },
        button: { slots: { base: 'rounded-full' } },
        // thông báo nổi kiểu sonner (port #131 — ui/app.py 10/11/2026 thay kiểu tối 03/11): thẻ trắng rộng 356 px, viền 1 px #ececec,
        // bo 12 px, bóng 0 4px 12px 10 %, chữ đen 13,5 px đậm vừa, biểu tượng đen 18 px, nút × xám; biểu tượng, chữ, nút thẳng tâm
        toast: { slots: { root: 'bg-white ring-1 ring-[#ececec] rounded-xl shadow-[0_4px_12px_rgba(0,0,0,.1)] w-[356px] max-w-[92vw] items-center',
          title: 'text-[#0d0d0d] text-[13.5px] font-medium leading-normal', description: 'text-[#5d5d5d]', icon: 'text-[#0d0d0d] size-[18px]',
          close: 'text-[#b4b4b4] hover:text-[#0d0d0d] self-center' } },
        tooltip: { slots: { content: 'bg-[#1f2937] text-white ring-0 rounded-md' } },
      },
    }),
  ],
  build: { outDir: 'dist', emptyOutDir: true, sourcemap: false },
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy: { '/api': { target: API, changeOrigin: false } } },
})
