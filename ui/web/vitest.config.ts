import { defineConfig, mergeConfig } from 'vitest/config'
import viteConfig from './vite.config.ts'

// Địa chỉ trang giả = địa chỉ máy chủ trung tâm giả của các test (PHIEN.may_chu): giao diện gọi chính máy chủ đang phục vụ trang
// (location.origin — api/trung-tam.ts), giao diện cục bộ 8501 đã gỡ 24/11/2026.
export default mergeConfig(viteConfig, defineConfig({
  test: { environment: 'happy-dom', environmentOptions: { happyDOM: { url: 'https://may-chu.example/' } }, setupFiles: ['./tests/setup.ts'],
    globals: true, include: ['tests/**/*.test.ts'] },
}))
