// ESLint của giao diện (người dùng chốt 28/11/2026 — câu hỏi 5 của docs/chuyen-giao-dien/nang-nuxt-ui-4-13.md (đã xoá 17/12/2026)). Chỉ bắt lỗi thật và
// lớp Tailwind lệch chủ đề (cấu hình @nuxt/ui/eslint: `text-gray-500` thay vì `text-muted`…); không có quy tắc kiểu dáng / định dạng.
// Chạy: `npm run lint` (nằm trong `npm run check`). Quy tắc tắt có chủ đích ghi lý do ngay cạnh.
import { fileURLToPath } from 'node:url'
import js from '@eslint/js'
import nuxtUI from '@nuxt/ui/eslint'
import pluginVue from 'eslint-plugin-vue'
import { defineConfig } from 'eslint/config'
import tseslint from 'typescript-eslint'

export default defineConfig([
  // dist do CI dựng; *.d.ts ở gốc do plugin Nuxt UI sinh; public/sw.js chạy trong service worker (ngoài dựng)
  { ignores: ['dist/**', 'node_modules/**', 'auto-imports.d.ts', 'components.d.ts', 'public/**'] },

  js.configs.recommended,
  tseslint.configs.recommended,
  pluginVue.configs['flat/essential'],
  { files: ['**/*.vue'], languageOptions: { parserOptions: { parser: tseslint.parser } } },

  // Màu chủ đề: vite.config.ts đặt primary và neutral là bảng neutral (đen / trắng / xám)
  nuxtUI({
    entryPoint: fileURLToPath(new URL('./src/assets/main.css', import.meta.url)),
    colors: { primary: 'neutral', neutral: 'neutral' },
  }),

  {
    rules: {
      // biến / hàm chưa khai do vue-tsc bắt (hàm tự nhập của Nuxt UI, kiểu DOM) — no-undef của ESLint không biết chúng
      'no-undef': 'off',
      // quy ước của dự án (cùng noUnusedLocals / noUnusedParameters của tsconfig): tên mở đầu bằng _ là cố ý không dùng
      '@typescript-eslint/no-unused-vars': ['error', {
        argsIgnorePattern: '^_', varsIgnorePattern: '^_', caughtErrorsIgnorePattern: '^_', destructuredArrayIgnorePattern: '^_', ignoreRestSiblings: true,
      }],
      // quy tắc đặt tên: tên tệp trang = url cũ (index, ...), thành phần một chữ (Metric, Paginator, Uploader) đã dùng khắp nơi
      'vue/multi-word-component-names': 'off',
    },
  },
  {
    // Để dành UX-5 (tách tệp lớn): giá trị đầu của biến bị ghi đè trước khi đọc — vô hại, sửa khi tách tệp
    files: ['src/pages/nhap_don.vue'],
    rules: { 'no-useless-assignment': 'off' },
  },
  {
    // Chỗ khai chủ đề của Nuxt UI (thông báo nổi kiểu sonner, gợi ý nền tối): mã màu ở đây là định nghĩa chủ đề, không phải lệch chủ đề
    files: ['vite.config.ts'],
    rules: { 'better-tailwindcss/no-restricted-classes': 'off' },
  },
])
