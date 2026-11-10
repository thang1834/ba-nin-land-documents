import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import { routes } from 'vue-router/auto-routes'
import ui from '@nuxt/ui/vue-plugin'
import { addAPIProvider } from '@iconify/vue'
import App from './App.vue'
import './assets/main.css'

// Không tải biểu tượng từ mạng (bản chỉ Rà soát / chỉ Đổi tên chạy không mạng — 02 D.90): mọi biểu tượng đóng gói sẵn (bieu-tuong.ts);
// tên lọt danh sách thì Iconify hỏi địa chỉ cùng máy này (404) thay cho api.iconify.design — hiện trống, không gọi ra ngoài.
addAPIProvider('', { resources: ['/api/he-thong/khong-co-bieu-tuong'] })

const router = createRouter({ history: createWebHistory(), routes })
createApp(App).use(router).use(ui).mount('#app')
