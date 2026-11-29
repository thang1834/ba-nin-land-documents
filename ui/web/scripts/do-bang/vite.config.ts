// Dựng trang đo bảng lớn (do-bang.ts) thành bản sản xuất tĩnh — xem README.md cùng thư mục. Gốc Vite là ui/web để dùng node_modules của nó.
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import ui from '@nuxt/ui/vite'
import { resolve } from 'node:path'
import { BIEU_TUONG, BIEU_TUONG_NUXT_UI } from '../../src/bieu-tuong.ts'

const GOC = resolve(import.meta.dirname, '../..')
export default defineConfig({
  root: GOC,
  base: './',
  plugins: [
    vue(),
    ui({ colorMode: false, icon: { clientBundle: { icons: [...Object.values(BIEU_TUONG), ...BIEU_TUONG_NUXT_UI] } },
      ui: { colors: { primary: 'neutral', neutral: 'neutral' }, button: { slots: { base: 'rounded-full' } } } }),
  ],
  build: { outDir: process.env.DO_BANG_RA ?? resolve(GOC, '.do-bang'), emptyOutDir: true, sourcemap: false,
    rollupOptions: { input: resolve(import.meta.dirname, 'index.html') } },
})
