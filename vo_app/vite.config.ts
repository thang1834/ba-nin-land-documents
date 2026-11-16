import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import ui from '@nuxt/ui/vite'

// Vỏ app Windows (docs/app-windows.md): cùng kiểu Nuxt UI đen / trắng / xám với ui/web. Biểu tượng đóng gói sẵn (không tải từ mạng —
// CSP của app chặn mọi kết nối ra ngoài): thêm biểu tượng mới thì thêm vào BIEU_TUONG.
const BIEU_TUONG = ['lucide:play', 'lucide:external-link', 'lucide:folder-open', 'lucide:refresh-cw', 'lucide:check', 'lucide:x',
  'lucide:circle-check', 'lucide:circle-alert', 'lucide:loader-circle', 'lucide:log-in', 'lucide:log-out', 'lucide:download',
  // thẻ Quản trị (QuanTri.vue)
  'lucide:house', 'lucide:shield', 'lucide:users', 'lucide:monitor-smartphone', 'lucide:scroll-text', 'lucide:user-plus',
  'lucide:chevron-up', 'lucide:chevron-down', 'lucide:server']

export default defineConfig({
  clearScreen: false,
  plugins: [
    vue(),
    ui({
      colorMode: false,
      icon: { clientBundle: { icons: BIEU_TUONG } },
      ui: { colors: { primary: 'neutral', neutral: 'neutral' }, button: { slots: { base: 'rounded-full' } } },
    }),
  ],
  build: { outDir: 'dist', emptyOutDir: true, sourcemap: false, target: 'chrome110' },
  server: { host: '127.0.0.1', port: 1420, strictPort: true, watch: { ignored: ['**/src-tauri/**'] } },
})
